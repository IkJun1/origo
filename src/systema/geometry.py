"""Sparse-ish bounded voxel solid. Cells are material-presence, not atoms.
Voxel changes represent *geometric* change; failure/wear energies are computed
by material model first. Resolution local to object (not full world).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy import ndimage
from .vec import v3
from .materials import get_material

@dataclass
class VoxelSolid:
    cells: np.ndarray # 3D boolean cells, fixed local grid
    pitch: float
    origin: np.ndarray # local left-bottom-back cell corner
    material: str
    revision: int=0
    effective_mass_kg:float|None=None  # evolving effective bulk mass; excludes exported gas
    def __post_init__(self):
        self.cells=np.asarray(self.cells,dtype=bool)
        self.origin=np.asarray(self.origin,dtype=float)
        if self.cells.ndim!=3 or self.pitch<=0 or self.cells.size>10_000_000:raise ValueError('invalid voxel volume')
        get_material(self.material)
        if self.effective_mass_kg is not None:
            if not np.isfinite(self.effective_mass_kg) or self.effective_mass_kg<0:
                raise ValueError('invalid effective bulk mass')
            if not self.cells.any() and self.effective_mass_kg>0:
                raise ValueError('empty geometry cannot carry bulk mass')
    @classmethod
    def block(cls, size, pitch, material):
        size=np.asarray(size,dtype=float)
        shape=np.maximum(1,np.ceil(size/pitch).astype(int))
        return cls(np.ones(tuple(shape),dtype=bool),float(pitch),-shape*pitch/2.,material)
    @property
    def cell_volume(self):return self.pitch**3
    @property
    def occupied(self):return int(self.cells.sum())
    @property
    def mass(self):
        if self.effective_mass_kg is not None:return self.effective_mass_kg
        return self.occupied*self.cell_volume*get_material(self.material).density
    def mass_properties(self):
        pts=self.positions()
        if len(pts)==0:return 0.,v3(),np.zeros((3,3))
        center=pts.mean(axis=0)
        r=pts-center
        cell_m=self.mass/len(pts)
        inert=cell_m*(np.eye(3)*(r*r).sum()+np.eye(3)*len(pts)*self.pitch**2/6 - r.T@r)
        return len(pts)*cell_m,center,inert
    def positions(self):return self.origin+(np.argwhere(self.cells)+.5)*self.pitch
    def connected_components(self):
        labels,num=ndimage.label(self.cells,structure=ndimage.generate_binary_structure(3,1))
        return [VoxelSolid(labels==i,self.pitch,self.origin.copy(),self.material,self.revision,
                           None if self.effective_mass_kg is None else self.mass*(labels==i).sum()/max(self.occupied,1))
                for i in range(1,num+1)]
    def removed_volume_ball(self,center,radius,energy_j,tool_hardness):
        """Localized wear: work budget, tool hardness, target hardness, contact geometry.
        Pseudo-Archard *energy* model, not calibrated constitutive fracture.
        Returns removed mass; energy controls the upper bound on removed volume.
        """
        if energy_j<=0 or radius<=0:return 0.
        material=get_material(self.material)
        hardness_ratio=min(1.,tool_hardness/max(material.hardness,1.))
        if hardness_ratio<=0:return 0.
        voxel_budget=int(np.floor(energy_j*material.specific_wear*hardness_ratio/self.cell_volume+1e-12))
        if voxel_budget<=0:return 0.
        ijk=np.argwhere(self.cells)
        p=self.origin+(ijk+.5)*self.pitch
        d=np.linalg.norm(p-np.asarray(center),axis=1)
        cand=np.where(d<=radius)[0]
        if cand.size==0:return 0.
        order=cand[np.argsort(d[cand],kind='stable')[:voxel_budget]]
        previous_mass=self.mass
        previous_count=self.occupied
        self.cells[tuple(ijk[order].T)]=False
        if len(order):
            self.revision+=1
            if self.effective_mass_kg is not None:
                self.effective_mass_kg=previous_mass*self.occupied/previous_count
        return previous_mass-self.mass
    def slice_plane(self,point,normal,fracture_work_j):
        """Plane-cut failure only when supplied work exceeds effective fracture surface energy.
        Used as an explicitly reduced-order fracture approximation.
        Separates voxel solid in two along actual plane; no new matter created.
        """
        n=np.asarray(normal,dtype=float); n=n/max(np.linalg.norm(n),1e-12)
        pts=self.positions()
        side=(pts-np.asarray(point))@n
        pos=int((side>0).sum());neg=int((side<=0).sum())
        if not pos or not neg:return []
        cut_area=(min(self.cells.shape)*self.pitch)**2 # coarse upper bound
        work_required=get_material(self.material).toughness*cut_area
        if fracture_work_j<work_required:return []
        left=self.cells.copy(); right=self.cells.copy()
        idx=np.argwhere(self.cells)
        left[tuple(idx[side>0].T)]=False
        right[tuple(idx[side<=0].T)]=False
        previous_mass=self.mass;previous_count=self.occupied
        self.cells[:]=False;self.revision+=1
        if self.effective_mass_kg is not None:self.effective_mass_kg=0.
        return [VoxelSolid(x,self.pitch,self.origin.copy(),self.material,0,
                           None if self.effective_mass_kg is None else previous_mass*x.sum()/previous_count)
                for x in (left,right) if x.any()]
    def to_surface_mesh(self):
        """Boundary quad triangulation. Output vertices+faces; no external deps."""
        dirs=[((1,0,0),[(1,0,0),(1,1,0),(1,1,1),(1,0,1)]),((-1,0,0),[(0,0,0),(0,0,1),(0,1,1),(0,1,0)]),((0,1,0),[(0,1,0),(0,1,1),(1,1,1),(1,1,0)]),((0,-1,0),[(0,0,0),(1,0,0),(1,0,1),(0,0,1)]),((0,0,1),[(0,0,1),(1,0,1),(1,1,1),(0,1,1)]),((0,0,-1),[(0,0,0),(0,1,0),(1,1,0),(1,0,0)])]
        vertices=[];faces=[];lookup={};shape=np.array(self.cells.shape)
        for ijk in np.argwhere(self.cells):
            for delta,corners in dirs:
                q=ijk+delta
                if np.all((q>=0)&(q<shape)) and self.cells[tuple(q)]:continue
                base=[]
                for corner in corners:
                    key=tuple(ijk+corner)
                    if key not in lookup:
                        lookup[key]=len(vertices);vertices.append((self.origin+np.array(key)*self.pitch).tolist())
                    base.append(lookup[key])
                faces.extend([(base[0],base[1],base[2]),(base[0],base[2],base[3])])
        return np.array(vertices,dtype=float).reshape((-1,3)),np.array(faces,dtype=np.int64).reshape((-1,3))
    def to_dict(self):
        return dict(shape=self.cells.shape, indices=np.argwhere(self.cells).tolist(),pitch=self.pitch,origin=self.origin.tolist(),material=self.material,revision=self.revision,effective_mass_kg=self.effective_mass_kg)
    @classmethod
    def from_dict(cls,data):
        cells=np.zeros(tuple(data['shape']),dtype=bool)
        ii=np.asarray(data['indices'],dtype=int).reshape((-1,3))
        if len(ii):cells[tuple(ii.T)]=True
        return cls(cells,data['pitch'],np.array(data['origin']),data['material'],data.get('revision',0),data.get('effective_mass_kg'))
