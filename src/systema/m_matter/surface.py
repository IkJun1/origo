"""Local high-resolution surface wear field for inscription/abrasion.

Physical state: depth of removed material on a planar patch (m). Only a
localized 2.5D surface is discretized; base object can remain coarse. Material
removal determined by tool hardness and contact work, not crafting commands.
This does NOT solve evolving 3D stress, undercuts, or full machining.
"""
from __future__ import annotations
from dataclasses import dataclass,field
import numpy as np
from systema.m_matter.materials import get_material

@dataclass
class SurfaceWearField:
    material:str
    width_m:float=.20
    height_m:float=.20
    pitch_m:float=.001
    max_depth_m:float=.03
    removed_depth:np.ndarray|None=None
    revision:int=0
    def __post_init__(self):
        if min(self.width_m,self.height_m,self.pitch_m,self.max_depth_m)<=0:raise ValueError('invalid surface')
        get_material(self.material)
        if self.removed_depth is None:
            nx=max(1,int(np.ceil(self.width_m/self.pitch_m)))
            ny=max(1,int(np.ceil(self.height_m/self.pitch_m)))
            self.removed_depth=np.zeros((nx,ny),dtype=np.float64)
        else:self.removed_depth=np.asarray(self.removed_depth,dtype=float)
        if self.removed_depth.size>4_000_000:raise ValueError('excessive surface resolution')
    @property
    def removed_volume_m3(self):return float(self.removed_depth.sum()*self.pitch_m**2)
    @property
    def removed_mass_kg(self):return self.removed_volume_m3*get_material(self.material).density
    def scratch(self,x_m,y_m,radius_m,contact_work_j,tool_material):
        """Perform a single energetic material removal increment. Distribute
        wear over local Gaussian contact footprint; cap at available material.
        Tool harder than target gives max wear effectiveness; softer tool less.
        """
        if radius_m<=0 or contact_work_j<=0:return 0.
        mat=get_material(self.material)
        hard=get_material(tool_material).hardness
        efficiency=min(1.,hard/max(mat.hardness,1.))
        volume=max(0.,contact_work_j)*mat.specific_wear*efficiency
        if volume<=0:return 0.
        nx,ny=self.removed_depth.shape
        i0=max(0,int(np.floor((x_m-radius_m+self.width_m/2)/self.pitch_m)))
        i1=min(nx,int(np.ceil((x_m+radius_m+self.width_m/2)/self.pitch_m)))
        j0=max(0,int(np.floor((y_m-radius_m+self.height_m/2)/self.pitch_m)))
        j1=min(ny,int(np.ceil((y_m+radius_m+self.height_m/2)/self.pitch_m)))
        if i1<=i0 or j1<=j0:return 0.
        xx=(np.arange(i0,i1)+.5)*self.pitch_m-self.width_m/2
        yy=(np.arange(j0,j1)+.5)*self.pitch_m-self.height_m/2
        dist2=(xx[:,None]-x_m)**2+(yy[None,:]-y_m)**2
        weights=np.exp(-3.*dist2/(radius_m*radius_m))*(dist2<=radius_m**2)
        norm=weights.sum()
        if norm<=1e-16:return 0.
        old=self.removed_volume_m3
        incr=volume*weights/(norm*self.pitch_m**2)
        self.removed_depth[i0:i1,j0:j1]=np.minimum(self.max_depth_m,self.removed_depth[i0:i1,j0:j1]+incr)
        difference=self.removed_volume_m3-old
        if difference>0:self.revision+=1
        return difference*mat.density
    def sample_depth(self,x,y):
        i=int(np.floor((x+self.width_m/2)/self.pitch_m))
        j=int(np.floor((y+self.height_m/2)/self.pitch_m))
        if not 0<=i<self.removed_depth.shape[0] or not 0<=j<self.removed_depth.shape[1]:return 0.
        return float(self.removed_depth[i,j])
    def to_mesh(self,base_height_m=0.):
        """Sample local surface into triangulated relief in local coordinates."""
        nx,ny=self.removed_depth.shape
        x=(np.arange(nx+1)*self.pitch_m-self.width_m/2.)
        y=(np.arange(ny+1)*self.pitch_m-self.height_m/2.)
        verts=[]
        for i in range(nx+1):
            for j in range(ny+1):
                d=self.removed_depth[min(i,nx-1),min(j,ny-1)]
                verts.append((x[i],y[j],base_height_m-d))
        faces=[]
        for i in range(nx):
            for j in range(ny):
                a=i*(ny+1)+j;b=a+ny+1
                faces.extend([(a,b,a+1),(b,b+1,a+1)])
        return np.array(verts,float),np.array(faces,np.int32)
    def to_dict(self):
        return dict(material=self.material,width_m=self.width_m,height_m=self.height_m,pitch_m=self.pitch_m,
                    max_depth_m=self.max_depth_m,removed_depth=self.removed_depth.tolist(),revision=self.revision)
    @classmethod
    def from_dict(cls,d):return cls(**d)
