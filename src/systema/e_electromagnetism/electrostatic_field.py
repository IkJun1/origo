"""Local 3D electrostatic potential field (moved from field_solvers)."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.sparse import lil_matrix, diags, kron, eye
from scipy.sparse.linalg import spsolve, cg, LinearOperator
from systema.units import _array3
@dataclass
class ElectrostaticField3D:
    """Scalar electrostatic potential, variable permittivity, Dirichlet electrodes.

    Solve -div(eps * grad(phi)) = charge_density on a fixed 3D cell grid.
    Outer boundaries are insulated (zero normal electric displacement).
    At least one electrode/fixed-potential cell removes the Neumann nullspace.
    The output potential is defined at cell centers, E = -grad(phi).
    """
    permittivity: np.ndarray      # F/m
    charge_density: np.ndarray   # C/m3
    electrode_mask: np.ndarray
    electrode_voltage: np.ndarray
    dx: float
    def __post_init__(self):
        self.permittivity=_array3(self.permittivity,'permittivity',positive=True)
        self.charge_density=_array3(self.charge_density,'charge_density')
        self.electrode_voltage=_array3(self.electrode_voltage,'voltage')
        self.electrode_mask=np.asarray(self.electrode_mask,dtype=bool).copy()
        if not all(x.shape==self.permittivity.shape for x in [self.charge_density,self.electrode_mask,self.electrode_voltage]):
            raise ValueError('electrostatic grid shape mismatch')
        if not self.electrode_mask.any():raise ValueError('at least one reference/electrode required')
        if not np.isfinite(self.dx) or self.dx<=0:raise ValueError('invalid dx')
    def solve(self):
        shape=self.permittivity.shape;n=self.permittivity.size
        A=lil_matrix((n,n));b=np.zeros(n)
        fixed=self.electrode_mask.ravel();volt=self.electrode_voltage.ravel()
        e=self.permittivity
        for cell in np.ndindex(shape):
            i=np.ravel_multi_index(cell,shape)
            if fixed[i]:
                A[i,i]=1.;b[i]=volt[i];continue
            b[i]=self.charge_density[cell]*self.dx**2
            diag=0.
            for axis in range(3):
                for sign in (-1,1):
                    neighbor=list(cell);neighbor[axis]+=sign
                    if neighbor[axis]<0 or neighbor[axis]>=shape[axis]:continue
                    j=np.ravel_multi_index(tuple(neighbor),shape)
                    eg=2*e[cell]*e[tuple(neighbor)]/(e[cell]+e[tuple(neighbor)])
                    diag+=eg
                    if fixed[j]:b[i]+=eg*volt[j]
                    else:A[i,j]-=eg
            A[i,i]=diag
        phi=np.asarray(spsolve(A.tocsc(),b)).reshape(shape)
        if not np.all(np.isfinite(phi)):raise FloatingPointError('electrostatic solver singular')
        return phi
    def electric_field(self,phi):
        phi=_array3(phi,'potential')
        if phi.shape!=self.permittivity.shape:raise ValueError('shape mismatch')
        gradients=np.gradient(phi,self.dx,edge_order=2 if min(phi.shape)>=3 else 1)
        return -np.stack(gradients,axis=-1)
    def to_dict(self):
        return dict(permittivity=self.permittivity.tolist(),charge_density=self.charge_density.tolist(),
                    electrode_mask=self.electrode_mask.tolist(),electrode_voltage=self.electrode_voltage.tolist(),dx=self.dx)
    @classmethod
    def from_dict(cls,data):return cls(**data)
