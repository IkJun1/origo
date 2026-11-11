"""Standalone low-poly perspective RGB sensor. RGB only to System C.
Pinhole ray casting against world spheres and a ground plane; Lambert lighting.
Also provides Snell/Fresnel primitives for dedicated optics experiments.
"""
from __future__ import annotations
import numpy as np
from PIL import Image
from systema.vec import normalized,v3
from systema.m_matter.materials import get_material
from systema.o_optics.voxel_vision import cast_voxel_rays


def refract(incident,normal,n1,n2):
    i=normalized(incident); n=normalized(normal)
    cosi=-float(i@n)
    if cosi<0:n=-n;cosi=-cosi
    eta=n1/n2
    k=1-eta**2*(1-cosi**2)
    return None if k<0 else normalized(eta*i+(eta*cosi-np.sqrt(k))*n)

# shortcut: deformable surfaces carry no material yet, so they render one neutral
# colour; link to materials when M01/M02 give deformables a material owner.
DEFORMABLE_RGB=(150,150,150)

def cast_triangle_rays(origin,rays,vertices,triangles):
    """Nearest Moller-Trumbore hit of unit rays (N,3) with triangles.

    Returns distances (inf on miss) and unit normals facing the incoming ray.
    """
    origin=np.asarray(origin,dtype=float)
    best=np.full(len(rays),np.inf)
    normals=np.zeros((len(rays),3))
    for tri in np.asarray(vertices,dtype=float)[np.asarray(triangles)]:
        e1,e2=tri[1]-tri[0],tri[2]-tri[0]
        n=np.cross(e1,e2)
        area2=np.linalg.norm(n)
        if area2<=1e-15:
            continue
        p=np.cross(rays,e2)
        det=p@e1
        ok=np.abs(det)>1e-12*area2
        inv=np.where(ok,1./np.where(ok,det,1.),0.)
        s=origin-tri[0]
        u=(p@s)*inv
        q=np.cross(s,e1)
        v=(rays@q)*inv
        t=(q@e2)*inv
        hit=ok&(u>=0)&(v>=0)&(u+v<=1)&(t>1e-6)&(t<best)
        best[hit]=t[hit]
        normals[hit]=n/area2
    facing=np.sum(normals*rays,axis=1)>0
    normals[facing]*=-1
    return best,normals

def fresnel_schlick(cosine,n1,n2):
    r0=((n1-n2)/(n1+n2))**2
    return float(r0+(1-r0)*(1-np.clip(cosine,0,1))**5)

class Camera:
    def __init__(self,position=(0,-5,2),target=(0,0,1),fov=65,width=120,height=90):
        self.position=np.asarray(position,dtype=float)
        self.target=np.asarray(target,dtype=float)
        self.fov=float(fov)
        self.width=int(width);self.height=int(height)
        if not 0<self.fov<170 or min(self.width,self.height)<1:raise ValueError('invalid camera')
    def rays(self):
        f=normalized(self.target-self.position)
        right=normalized(np.cross(f,v3(0,0,1)))
        if np.linalg.norm(right)<1e-10:right=v3(1,0,0)
        up=normalized(np.cross(right,f))
        aspect=self.width/self.height
        y,x=np.mgrid[0:self.height,0:self.width]
        scale=np.tan(np.deg2rad(self.fov)/2)
        u=(2*(x+.5)/self.width-1)*scale*aspect
        v=(1-2*(y+.5)/self.height)*scale
        return normalized_grid(f+u[...,None]*right+v[...,None]*up)
    def render(self,bodies,ground_z=0.,sun_dir=(.5,-.6,1),*,terrain=None,geometry=None,surfaces=()):
        # A zero-relief world is an exact infinite plane: do not introduce
        # an artificial visibility horizon or ray-march error in this case.
        if (terrain is not None and terrain.amplitude_m==0. and
            terrain.sediment_layer is None and terrain.snowpack is None and
            self.position[2]>=terrain.base_height_m):
            ground_z=terrain.base_height_m
            terrain=None
        rays=self.rays()
        shape=(self.height,self.width)
        d=np.full(shape,np.inf)
        rgb=np.zeros((*shape,3),dtype=np.uint8)
        rgb[:]=[146,187,219] # sky
        normal=np.zeros((*shape,3))
        origin=self.position
        if terrain is None:
            # Historical flat ground-plane behavior remains exact by default.
            dz=rays[...,2]
            tg=np.where(np.abs(dz)>1e-10,(ground_z-origin[2])/np.where(abs_grid(dz)>1e-10,dz,1.),np.inf)
            ground=(tg>1e-6)&np.isfinite(tg)
            d[ground]=tg[ground];rgb[ground]=[94,116,73];normal[ground]=[0,0,1]
        for b in bodies:
            solid=(geometry.get(b.id) if geometry is not None else None)
            if solid is not None:
                distances,normals,colors=cast_voxel_rays(origin,rays.reshape(-1,3),b,solid)
                hit=distances.reshape(shape)<d
                if hit.any():
                    distance_map=distances.reshape(shape)
                    d[hit]=distance_map[hit]
                    normal[hit]=normals.reshape((*shape,3))[hit]
                    rgb[hit]=colors.reshape((*shape,3))[hit]
                continue
            center=np.asarray(b.position,dtype=float)
            oc=origin-center
            bc=np.sum(rays*oc,axis=-1)
            disc=bc*bc-(np.dot(oc,oc)-b.radius*b.radius)
            valid=disc>=0
            t=-bc-np.sqrt(np.maximum(0.,disc))
            t2=-bc+np.sqrt(np.maximum(0.,disc))
            t=np.where(t>1e-6,t,t2)
            update=valid&(t>1e-6)&(t<d)
            if not update.any():continue
            hit=origin+rays*t[...,None]
            norm=(hit-center)/b.radius
            normal[update]=norm[update]
            rgb[update]=get_material(b.material).rgb
            d[update]=t[update]
        for surface in surfaces:
            distances,normals=cast_triangle_rays(origin,rays.reshape(-1,3),
                                                 surface.vertices_m,surface.triangles)
            distance_map=distances.reshape(shape)
            hit=distance_map<d
            if hit.any():
                d[hit]=distance_map[hit]
                normal[hit]=normals.reshape((*shape,3))[hit]
                rgb[hit]=DEFORMABLE_RGB
        if terrain is not None:
            self._render_terrain(rays,terrain,d,rgb,normal)
        light=normalized(np.asarray(sun_dir,dtype=float))
        shade=np.clip(.35+.65*np.maximum(0.,np.sum(normal*light,axis=-1)),.1,1.)
        rgb[normal.any(axis=-1)]=np.clip(rgb[normal.any(axis=-1)]*shade[normal.any(axis=-1),None],0,255).astype('uint8')
        return rgb
    def _render_terrain(self,rays,terrain,depth,rgb,normal,
                        *,max_distance_m=80.,march_steps=128):
        """Ray march the actual World ground, refining the FIRST crossing.

        This bounded CPU reference uses signed height differences and a
        bracketed bisection, not an exact analytic ray-surface intersection.
        The sphere depth buffer already masks occluded terrain.
        """
        origin=self.position
        if origin[2]<terrain.height(float(origin[0]),float(origin[1]))-1e-9:
            raise ValueError('optical camera is below procedural terrain')
        flat_rays=rays.reshape(-1,3)
        dep=depth.ravel()
        image=rgb.reshape(-1,3)
        normals=normal.reshape(-1,3)
        active=np.ones(len(flat_rays),dtype=bool)
        prev_gap=np.full(len(flat_rays),
                         origin[2]-terrain.height(float(origin[0]),float(origin[1])))
        prev_t=np.zeros(len(flat_rays))
        t_step=max_distance_m/march_steps
        for step in range(1,march_steps+1):
            t=step*t_step
            active &= t<=dep
            # Upward rays from above the global terrain maximum cannot hit it.
            active &= ~((flat_rays[:,2]>=0) &
                        (origin[2]>=terrain.base_height_m+terrain.amplitude_m))
            if not active.any():
                break
            ids=np.flatnonzero(active)
            coords=origin[:2]+flat_rays[ids,:2]*t
            gap=origin[2]+flat_rays[ids,2]*t-terrain.height_many(coords[:,0],coords[:,1])
            crossing=gap<=0
            if crossing.any():
                hits=ids[crossing]
                lo=prev_t[hits].copy()
                hi=np.full(len(hits),t)
                for _ in range(9):
                    mid=(lo+hi)*.5
                    x=origin[0]+flat_rays[hits,0]*mid
                    y=origin[1]+flat_rays[hits,1]*mid
                    signed=origin[2]+flat_rays[hits,2]*mid-terrain.height_many(x,y)
                    lo=np.where(signed>0,mid,lo)
                    hi=np.where(signed>0,hi,mid)
                hit_t=(lo+hi)*.5
                # Newton on the analytic surface: the hit point, normal and material are the
                # ones collision reads from terrain.sample at the same place.
                for _ in range(3):
                    hx=origin[0]+flat_rays[hits,0]*hit_t
                    hy=origin[1]+flat_rays[hits,1]*hit_t
                    height,grad_x,grad_y,material=terrain.sample_many(hx,hy)
                    slope=flat_rays[hits,2]-grad_x*flat_rays[hits,0]-grad_y*flat_rays[hits,1]
                    above=origin[2]+flat_rays[hits,2]*hit_t-height
                    step=np.where(slope<-1e-9,above/np.where(slope<-1e-9,slope,1.),0.)
                    hit_t=np.clip(hit_t-step,lo,hi)
                hx=origin[0]+flat_rays[hits,0]*hit_t
                hy=origin[1]+flat_rays[hits,1]*hit_t
                _,grad_x,grad_y,material=terrain.sample_many(hx,hy)
                norm=np.stack((-grad_x,-grad_y,np.ones_like(grad_x)),axis=1)
                norm/=np.linalg.norm(norm,axis=1,keepdims=True)
                # Nearer sphere hits are already excluded by active mask.
                dep[hits]=hit_t
                normals[hits]=norm
                for name in np.unique(material):
                    image[hits[material==name]]=get_material(str(name)).rgb
                active[hits]=False
            others=ids[~crossing]
            prev_t[others]=t
            prev_gap[others]=gap[~crossing]

    def save(self,bodies,path,ground_z=0.,*,terrain=None,geometry=None,surfaces=()):
        Image.fromarray(self.render(bodies,ground_z,terrain=terrain,geometry=geometry,
                                    surfaces=surfaces)).save(path)
        return path

def abs_grid(a):return np.abs(a)
def normalized_grid(v):return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-12)
