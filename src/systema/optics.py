"""Standalone low-poly perspective RGB sensor. RGB only to System C.
Pinhole ray casting against world spheres and a ground plane; Lambert lighting.
Also provides Snell/Fresnel primitives for dedicated optics experiments.
"""
from __future__ import annotations
import numpy as np
from PIL import Image
from .vec import normalized,v3
from .materials import get_material


def refract(incident,normal,n1,n2):
    i=normalized(incident); n=normalized(normal)
    cosi=-float(i@n)
    if cosi<0:n=-n;cosi=-cosi
    eta=n1/n2
    k=1-eta**2*(1-cosi**2)
    return None if k<0 else normalized(eta*i+(eta*cosi-np.sqrt(k))*n)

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
    def render(self,bodies,ground_z=0.,sun_dir=(.5,-.6,1)):
        rays=self.rays()
        shape=(self.height,self.width)
        d=np.full(shape,np.inf)
        rgb=np.zeros((*shape,3),dtype=np.uint8)
        rgb[:]=[146,187,219] # sky
        normal=np.zeros((*shape,3))
        origin=self.position
        # infinite ground-plane geometry
        dz=rays[...,2]
        tg=np.where(np.abs(dz)>1e-10,(ground_z-origin[2])/np.where(abs_grid(dz)>1e-10,dz,1.),np.inf)
        ground=(tg>1e-6)&np.isfinite(tg)
        d[ground]=tg[ground];rgb[ground]=[94,116,73];normal[ground]=[0,0,1]
        for b in bodies:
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
        light=normalized(np.asarray(sun_dir,dtype=float))
        shade=np.clip(.35+.65*np.maximum(0.,np.sum(normal*light,axis=-1)),.1,1.)
        rgb[normal.any(axis=-1)]=np.clip(rgb[normal.any(axis=-1)]*shade[normal.any(axis=-1),None],0,255).astype('uint8')
        return rgb
    def save(self,bodies,path,ground_z=0.):
        Image.fromarray(self.render(bodies,ground_z)).save(path)
        return path

def abs_grid(a):return np.abs(a)
def normalized_grid(v):return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-12)
