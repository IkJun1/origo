"""Quasi-static, damage-degrading tetrahedral elasticity and fragment extraction.

Implements an irreversible local continuum-damage approximation atop the
existing small-strain TetModel, with graph-connected components of remaining
elements.  The damage is driven by maximum principal tension and regularized
through face-adjacent neighbors.  This is NOT a calibrated phase-field crack,
plastic constitutive law, arbitrary mesh remesher, or dynamic impact solver.

Mass is accounted as intact fragment mass + deactivated/debris mass.  Recreating
new surfaces and collision objects requires a bridge to a geometry subsystem.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import spsolve
from systema.s_solids.fem import TetModel,FEMResult


def _adjacent_faces(tets):
    face_owner={};adj=[set() for _ in range(len(tets))]
    for i,t in enumerate(tets):
        a,b,c,d=map(int,t)
        for face in ((a,b,c),(a,b,d),(a,c,d),(b,c,d)):
            key=tuple(sorted(face))
            if key in face_owner:
                j=face_owner[key];adj[j].add(i);adj[i].add(j)
            else:face_owner[key]=i
    return adj

@dataclass
class DamageEvolution:
    displaced:np.ndarray
    stress_pa:np.ndarray
    damage:np.ndarray
    newly_failed:np.ndarray
    strain_energy_j:float

class DamageableTetMesh:
    def __init__(self,mesh:TetModel,young_pa,poisson,tensile_pa,density_kg_m3,
                 damage_rate_per_s=1.,regularization=0.08):
        if min(young_pa,tensile_pa,density_kg_m3,damage_rate_per_s)<=0 or not 0<=regularization<=.5:
            raise ValueError('invalid damage material model')
        TetModel.elasticity(young_pa,poisson)
        self.mesh=mesh
        self.young=float(young_pa);self.poisson=float(poisson)
        self.tensile=float(tensile_pa);self.density=float(density_kg_m3)
        self.rate=float(damage_rate_per_s);self.regularization=float(regularization)
        self.damage=np.zeros(len(mesh.tets))
        self._vol=np.array([mesh.element_geometry(i)[0] for i in range(len(mesh.tets))])
        self._neighbors=_adjacent_faces(mesh.tets)
        self.initial_mass_kg=float(self._vol.sum()*self.density)
    @property
    def intact_mass_kg(self):return float(self._vol[self.mesh.active].sum()*self.density)
    @property
    def debris_mass_kg(self):return self.initial_mass_kg-self.intact_mass_kg
    def _elastic_solve(self,fixed_nodes,forces):
        n=len(self.mesh.xyz);forces=np.asarray(forces,dtype=float)
        if forces.shape!=(n,3) or not np.isfinite(forces).all():raise ValueError('forces must be finite Nx3')
        k=lil_matrix((3*n,3*n))
        D=TetModel.elasticity(self.young,self.poisson)
        participating=np.zeros(n,dtype=bool)
        for i,tet in enumerate(self.mesh.tets):
            if not self.mesh.active[i]:continue
            participating[tet]=True
            V,B=self.mesh.element_geometry(i)
            scale=max(1e-8,(1.-self.damage[i])**2)
            ke=scale*V*(B.T@D@B)
            ids=np.array([[j*3,j*3+1,j*3+2] for j in tet]).ravel()
            for a,ia in enumerate(ids):
                for b,ib in enumerate(ids):k[ia,ib]+=ke[a,b]
        unused=np.where(~participating)[0]
        if any(np.linalg.norm(forces[j])>1e-12 for j in unused):
            raise ValueError('force applied to detached node')
        fixed=np.unique(np.r_[np.array([[3*j,3*j+1,3*j+2] for j in fixed_nodes],dtype=int).ravel(),
                                 np.array([[3*j,3*j+1,3*j+2] for j in unused],dtype=int).ravel()])
        if not len(fixed):raise ValueError('some constraints required')
        free=np.setdiff1d(np.arange(3*n),fixed)
        u=np.zeros(3*n)
        if len(free):
            u[free]=spsolve(k.tocsc()[free,:][:,free],forces.ravel()[free])
        if not np.isfinite(u).all():
            raise ValueError('underconstrained or disconnected FEM island')
        stress=np.zeros((len(self.mesh.tets),6));energy=0.
        for i,tet in enumerate(self.mesh.tets):
            if not self.mesh.active[i]:continue
            V,B=self.mesh.element_geometry(i)
            ids=np.array([[j*3,j*3+1,j*3+2] for j in tet]).ravel()
            strain=B@u[ids]
            scale=max(1e-8,(1.-self.damage[i])**2)
            stress[i]=scale*D@strain
            energy+=.5*scale*V*float(strain@(D@strain))
        reaction=np.zeros(3*n)
        reaction[fixed]=(k@u-forces.ravel())[fixed]
        return FEMResult(u.reshape((-1,3)),stress,float(energy),reaction.reshape((-1,3)))
    def advance(self,fixed_nodes,forces,seconds=1.,break_damage=.98):
        if seconds<=0 or not 0<break_damage<=1:raise ValueError('invalid time or threshold')
        result=self._elastic_solve(fixed_nodes,forces)
        max_stress=np.maximum(0.,result.max_principal_stress())
        overload=np.maximum(0.,max_stress/self.tensile-1.)
        step=np.minimum(.25,self.rate*seconds*overload/(1.+overload))
        # Neighbor regularization distributes damage drive, but the evolution
        # is irreversible.  This is not an isotropic phase-field PDE.
        if self.regularization>0:
            expanded=step.copy()
            for i,ns in enumerate(self._neighbors):
                if ns:
                    expanded[i]=(1.-self.regularization)*step[i]+self.regularization*np.mean(step[list(ns)])
            step=expanded
        new=np.minimum(1.,self.damage+step*self.mesh.active)
        failed=self.mesh.active & (new>=break_damage)
        self.damage=np.maximum(self.damage,new)
        self.mesh.active[failed]=False
        return DamageEvolution(result.displacement,result.stress,self.damage.copy(),failed,result.strain_energy_j)
    def fragments(self):
        visited=set();out=[]
        for start,active in enumerate(self.mesh.active):
            if not active or start in visited:continue
            todo=[start];visited.add(start);component=[]
            while todo:
                i=todo.pop();component.append(i)
                for j in self._neighbors[i]:
                    if self.mesh.active[j] and j not in visited:
                        visited.add(j);todo.append(j)
            selected=self.mesh.tets[component]
            old_nodes=np.unique(selected)
            remap={int(k):i for i,k in enumerate(old_nodes)}
            local_tets=np.array([[remap[int(k)] for k in tet] for tet in selected],dtype=int)
            out.append(TetModel(self.mesh.xyz[old_nodes],local_tets))
        return out
    def to_dict(self):
        return dict(xyz=self.mesh.xyz.tolist(),tets=self.mesh.tets.tolist(),active=self.mesh.active.tolist(),
                    young=self.young,poisson=self.poisson,tensile=self.tensile,density=self.density,
                    rate=self.rate,regularization=self.regularization,damage=self.damage.tolist())
    @classmethod
    def from_dict(cls,d):
        mesh=TetModel(d['xyz'],d['tets'],d['active'])
        obj=cls(mesh,d['young'],d['poisson'],d['tensile'],d['density'],d['rate'],d['regularization'])
        obj.damage=np.asarray(d['damage'],dtype=float)
        if obj.damage.shape!=(len(mesh.tets),) or np.any((obj.damage<0)|(obj.damage>1)):
            raise ValueError('invalid damage field')
        return obj
