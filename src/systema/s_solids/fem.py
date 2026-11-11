"""Small-strain isotropic linear-elastic tetrahedral FEM proof-of-concept.

K_e = V B^T D B, sigma = D B u. 6 tetrahedra per hexahedral cell.
Supports fixed nodes, external nodal forces, tension-failure indicators,
strain energy, and tet deactivation. Valid only for small strain and elastic
materials; no contact, finite deformation, plasticity, phase-field, or crack
propagation across arbitrary topology.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter
import numpy as np
from scipy.sparse import lil_matrix,csc_matrix
from scipy.sparse.linalg import spsolve

@dataclass
class TetModel:
    xyz:np.ndarray # (N,3) in m
    tets:np.ndarray # (M,4)
    active:np.ndarray|None=None
    def __post_init__(self):
        self.xyz=np.asarray(self.xyz,dtype=float)
        self.tets=np.asarray(self.tets,dtype=np.int32)
        if self.xyz.ndim!=2 or self.xyz.shape[1]!=3 or self.tets.ndim!=2 or self.tets.shape[1]!=4:
            raise ValueError('invalid tetrahedral mesh')
        if self.active is None:self.active=np.ones(len(self.tets),dtype=bool)
        else:self.active=np.asarray(self.active,dtype=bool)

    @classmethod
    def cube(cls,nx=2,ny=2,nz=2,pitch=.1):
        if min(nx,ny,nz)<1:raise ValueError('grid dimensions must be positive')
        verts=np.array([[i*pitch,j*pitch,k*pitch] for i in range(nx+1) for j in range(ny+1) for k in range(nz+1)],dtype=float)
        idx=lambda i,j,k: i*(ny+1)*(nz+1)+j*(nz+1)+k
        tets=[]
        for i in range(nx):
            for j in range(ny):
                for k in range(nz):
                    a=idx(i,j,k); b=idx(i+1,j,k); c=idx(i,j+1,k);d=idx(i,j,k+1)
                    e=idx(i+1,j+1,k);f=idx(i+1,j,k+1);g=idx(i,j+1,k+1);h=idx(i+1,j+1,k+1)
                    # 6 tetrahedra around the long corner-to-corner a--h diagonal
                    tets.extend([(a,b,e,h),(a,e,c,h),(a,c,g,h),(a,g,d,h),(a,d,f,h),(a,f,b,h)])
        return cls(verts,np.array(tets,dtype=np.int32))

    @staticmethod
    def elasticity(E,nu):
        if not np.isfinite(E) or E<=0 or not -1<nu<.5:raise ValueError('invalid elastic constants')
        lam=E*nu/((1+nu)*(1-2*nu));mu=E/(2*(1+nu))
        d=np.zeros((6,6))
        d[:3,:3]=lam;d[0,0]+=2*mu;d[1,1]+=2*mu;d[2,2]+=2*mu
        d[3,3]=d[4,4]=d[5,5]=mu
        return d

    def element_geometry(self,ti):
        p=self.xyz[self.tets[ti]]
        M=np.column_stack([np.ones(4),p])
        vol=abs(np.linalg.det(M))/6.
        if vol<1e-15:raise ValueError('degenerate tetrahedron')
        # columns of inv(M) contain coefficients of nodal shape functions
        grad=np.linalg.inv(M)[1:,:].T
        b=np.zeros((6,12))
        for i,(gx,gy,gz) in enumerate(grad):
            j=i*3
            b[0,j]=gx;b[1,j+1]=gy;b[2,j+2]=gz
            b[3,j]=gy;b[3,j+1]=gx
            b[4,j+1]=gz;b[4,j+2]=gy
            b[5,j]=gz;b[5,j+2]=gx
        return vol,b
    def volume(self):return sum(self.element_geometry(t)[0] for t in range(len(self.tets)) if self.active[t])
    def assemble(self,E,nu):
        d=self.elasticity(E,nu)
        k=lil_matrix((len(self.xyz)*3,len(self.xyz)*3))
        for ti in range(len(self.tets)):
            if not self.active[ti]:continue
            vol,b=self.element_geometry(ti)
            ke=vol*b.T@d@b
            idx=np.array([[i*3,i*3+1,i*3+2] for i in self.tets[ti]]).ravel()
            for a,ia in enumerate(idx):
                for bidx,ib in enumerate(idx):k[ia,ib]+=ke[a,bidx]
        return k.tocsc()

    def surface_point_forces(self, points, forces):
        """Distribute local surface point forces [N] with linear face shape functions."""
        points=np.asarray(points,dtype=float)
        forces=np.asarray(forces,dtype=float)
        if (points.ndim!=2 or points.shape[1]!=3 or forces.shape!=points.shape
            or not np.isfinite(points).all() or not np.isfinite(forces).all()
            or not np.isfinite(self.xyz).all()):
            raise ValueError('surface loads require finite matching Nx3 points and forces')
        faces=Counter(tuple(sorted(tet[list(face)])) for tet in self.tets[self.active]
                      for face in ((0,1,2),(0,1,3),(0,2,3),(1,2,3)))
        boundary=[ids for ids,count in faces.items() if count==1]
        loads=np.zeros_like(self.xyz)
        for point,force in zip(points,forces):
            for ids in boundary:
                triangle=self.xyz[list(ids)]
                basis=(triangle[1:]-triangle[0]).T
                coordinates,_,rank,_=np.linalg.lstsq(basis,point-triangle[0],rcond=None)
                if rank!=2:
                    continue
                weights=np.r_[1.-coordinates.sum(),coordinates]
                if (np.linalg.norm(weights@triangle-point)<=1e-10
                    and np.min(weights)>=-1e-12 and np.max(weights)<=1.+1e-12):
                    loads[list(ids)]+=weights[:,None]*force
                    break
            else:
                raise ValueError('point load lies outside the active FEM boundary')
        if (not np.allclose(loads.sum(axis=0),forces.sum(axis=0),atol=1e-10,rtol=0.)
            or not np.allclose(np.cross(self.xyz,loads).sum(axis=0),
                               np.cross(points,forces).sum(axis=0),atol=1e-10,rtol=0.)):
            raise ArithmeticError('surface load distribution changed force or moment')
        return loads
    def solve(self,E,nu,fixed_nodes,forces):
        """fixed_nodes indices clamp all three displacement DoFs to zero.
        forces: Nx3 nodal loads in N. Returns displacement, sigma, energy.
        """
        n=len(self.xyz)
        force=np.asarray(forces,dtype=float)
        if force.shape!=(n,3) or not np.isfinite(force).all():raise ValueError('forces must be finite Nx3')
        fixed=np.unique(np.array([3*i+j for i in fixed_nodes for j in range(3)],dtype=int))
        if not len(fixed):raise ValueError('at least one fixed node needed')
        free=np.setdiff1d(np.arange(n*3),fixed)
        k=self.assemble(E,nu)
        u=np.zeros(n*3)
        if len(free):
            u[free]=spsolve(k[free,:][:,free],force.ravel()[free])
        if not np.isfinite(u).all():raise ValueError('underconstrained or singular finite element mesh')
        sigma=np.zeros((len(self.tets),6));strain_energy=0.
        D=self.elasticity(E,nu)
        for ti in range(len(self.tets)):
            if not self.active[ti]:continue
            vol,b=self.element_geometry(ti)
            ids=np.array([[v*3,v*3+1,v*3+2] for v in self.tets[ti]]).ravel()
            strain=b@u[ids]
            sigma[ti]=D@strain
            strain_energy+=.5*vol*strain@D@strain
        reaction=np.zeros(3*n)
        reaction[fixed]=(k@u-force.ravel())[fixed]
        return FEMResult(u.reshape((-1,3)),sigma,float(strain_energy),reaction.reshape((-1,3)))
    def failure_mask(self,result,critical_tensile_pa):
        """Maximum principal stress tensile failure. No crack extension solved."""
        return (result.max_principal_stress()>critical_tensile_pa)&self.active
    def deactivate(self,mask):
        mask=np.asarray(mask,dtype=bool)
        if mask.shape!=self.active.shape:raise ValueError('mask shape mismatch')
        before=self.volume();self.active[mask]=False
        return before-self.volume()

@dataclass
class FEMResult:
    displacement:np.ndarray
    stress:np.ndarray
    strain_energy_j:float
    reaction_forces:np.ndarray|None=None  # N, support-on-solid forces at fixed nodes only
    def max_principal_stress(self):
        s=self.stress
        t=np.zeros((len(s),3,3))
        t[:,0,0]=s[:,0];t[:,1,1]=s[:,1];t[:,2,2]=s[:,2]
        t[:,0,1]=t[:,1,0]=s[:,3]
        t[:,1,2]=t[:,2,1]=s[:,4]
        t[:,0,2]=t[:,2,0]=s[:,5]
        return np.linalg.eigvalsh(t)[:,-1]
