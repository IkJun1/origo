"""Optional high-resolution local *3D* finite-volume fields for System A.

Scientific scope: conservative heat conduction with insulating external boundaries,
finite-volume electrostatics with electrodes and insulating outer boundary, and
incompressible MAC-grid pressure projection.  This is a validated numerical base,
NOT a general CFD/Maxwell/phase-change package. SI units throughout.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.sparse import lil_matrix, diags, kron, eye
from scipy.sparse.linalg import spsolve, cg, LinearOperator
from scipy.ndimage import map_coordinates


def _array3(a, name, positive=False):
    x=np.asarray(a,dtype=np.float64)
    if x.ndim!=3 or not np.all(np.isfinite(x)) or (positive and np.any(x<=0)):
        raise ValueError(f'invalid {name}: expected finite 3D array' + (' >0' if positive else ''))
    return x.copy()


@dataclass
class HeatField3D:
    """Conservative face-wise heat conduction; optional limited passive heat advection.

    density [kg/m3], cp [J/(kg K)], conductivity [W/(m K)], dx [m].
    Internal energy is sum(rho * cp * dx**3 * T). Radiative and phase terms
    can later be supplied by conservative energy exchange through add_heat_j().
    """
    temperature: np.ndarray
    density: np.ndarray
    cp: np.ndarray
    conductivity: np.ndarray
    dx: float
    def __post_init__(self):
        self.temperature=_array3(self.temperature,'temperature',positive=True)
        self.density=_array3(self.density,'density',positive=True)
        self.cp=_array3(self.cp,'cp',positive=True)
        self.conductivity=_array3(self.conductivity,'conductivity',positive=True)
        if self.dx<=0 or not np.isfinite(self.dx):raise ValueError('invalid cell pitch')
        if any(a.shape!=self.temperature.shape for a in (self.density,self.cp,self.conductivity)):
            raise ValueError('inconsistent field shapes')
    @property
    def capacity(self):return self.density*self.cp*self.dx**3
    @property
    def energy_j(self):return float(np.sum(self.temperature*self.capacity))
    def add_heat_j(self,energy_j):
        e=_array3(energy_j,'heat sources')
        if e.shape!=self.temperature.shape:raise ValueError('heat source shape mismatch')
        self.temperature+=e/self.capacity
        if np.any(self.temperature<=0):raise ValueError('negative absolute temperature')
    def add_cell_heat_j(self, cell, energy_j):
        """Add a localized energy source/sink to a single fixed-volume cell.

        This accounts for *sensible* heat only, not reaction-species enthalpy or
        advection. The transfer must be paired with a caller-owned energy debit
        or an identified external chemical energy source.
        """
        try:
            indices = tuple(cell)
        except TypeError as exc:
            raise ValueError('heat cell requires three integer indices') from exc
        if len(indices) != 3 or any(not isinstance(i, (int, np.integer))
                                    or isinstance(i, (bool, np.bool_))
                                    or i < 0 or i >= n
                                    for i, n in zip(indices, self.temperature.shape)):
            raise ValueError('heat cell outside grid')
        energy_j = float(energy_j)
        if not np.isfinite(energy_j):
            raise ValueError('cell heat must be finite')
        resulting = self.temperature[indices] + energy_j / self.capacity[indices]
        if not np.isfinite(resulting) or resulting <= 0:
            raise ValueError('heat exchange produces invalid absolute temperature')
        self.temperature[indices] = resulting

    def advect_sensible_heat(self, flow, seconds):
        """Conservative passive sensible heat transport in a *uniform-capacity* gas.

        Reuses the MAC donor-cell fluxes to move energy density [J/m3]. Fixed
        rho*cp is required; treating nonuniform fixed cells as advected gas
        would be thermodynamically inconsistent. No pressure work, compressible
        heating, or species-specific enthalpy is modeled. The flow itself is
        unaffected, so this is one-way coupling only.
        """
        if not isinstance(flow, IncompressibleMAC3D) or flow.shape != self.temperature.shape or not np.isclose(flow.dx, self.dx, atol=0, rtol=1e-12):
            raise ValueError('heat advection requires aligned MAC flow grid')
        if not np.isfinite(seconds) or seconds <= 0:
            raise ValueError('heat advection time must be positive')
        capacity_density = self.density * self.cp
        if not np.allclose(capacity_density, capacity_density.flat[0], atol=0., rtol=1e-12):
            raise ValueError('passive heat advection requires uniform volumetric heat capacity')
        if flow.max_divergence > 1e-8:
            raise ValueError('heat advection requires divergence-free MAC velocity')
        energy_density, steps = flow.advect_density(self.temperature * capacity_density, seconds)
        candidate = energy_density / capacity_density
        if not np.isfinite(candidate).all() or np.any(candidate <= 0):
            raise FloatingPointError('heat transport produced invalid temperature')
        self.temperature[:] = candidate
        return steps

    def step(self,seconds:float):
        if seconds<=0:raise ValueError('seconds must be positive')
        # For every face, the exact same transferred energy is subtracted from
        # the donor and added to the receiving cell.  The per-cell outgoing
        # conductance determines an explicit monotonicity/stability time bound.
        edges=[];total_g=np.zeros_like(self.temperature)
        for axis in range(3):
            a=[slice(None)]*3;b=[slice(None)]*3
            a[axis]=slice(None,-1);b[axis]=slice(1,None)
            a=tuple(a);b=tuple(b)
            ka=self.conductivity[a];kb=self.conductivity[b]
            g=2*ka*kb/(ka+kb)*self.dx  # harmonic interface k * A/dx
            edges.append((a,b,g))
            total_g[a]+=g;total_g[b]+=g
        positive=total_g>0
        safe=float(np.min(self.capacity[positive]/total_g[positive])) if np.any(positive) else seconds
        substeps=max(1,int(np.ceil(seconds/(.9*safe))))
        if substeps>1_000_000:raise ValueError('thermal stability requires excessive substeps')
        dt=seconds/substeps
        for _ in range(substeps):
            delta=np.zeros_like(self.temperature)
            for a,b,g in edges:
                q=dt*g*(self.temperature[a]-self.temperature[b])
                delta[a]-=q;delta[b]+=q
            self.temperature+=delta/self.capacity
        return substeps
    def to_dict(self):
        return dict(temperature=self.temperature.tolist(),density=self.density.tolist(),
                    cp=self.cp.tolist(),conductivity=self.conductivity.tolist(),dx=self.dx)
    @classmethod
    def from_dict(cls,data):return cls(**data)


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


class IncompressibleMAC3D:
    """Local 3D constant-density finite-volume velocity projection (closed box).

    Face velocities are in m/s.  Projection enforces a discretely divergence-free
    field with zero wall-normal flux.  There is NO free surface, moving obstacle,
    advection or turbulence yet; this solver does not replace external CFD.
    """
    def __init__(self,shape=(6,6,6),dx=.1,density=1000.):
        nx,ny,nz=map(int,shape)
        if min(nx,ny,nz)<2 or dx<=0 or density<=0:raise ValueError('invalid grid')
        self.shape=(nx,ny,nz);self.dx=float(dx);self.density=float(density)
        self.u=np.zeros((nx+1,ny,nz));self.v=np.zeros((nx,ny+1,nz));self.w=np.zeros((nx,ny,nz+1))
        self._pressure_operator=None;self._pressure_preconditioner=None
    def divergence(self):
        return ((self.u[1:]-self.u[:-1])+(self.v[:,1:]-self.v[:,:-1])+(self.w[:,:,1:]-self.w[:,:,:-1]))/self.dx
    def _enforce_boundaries(self):
        self.u[0]=0;self.u[-1]=0;self.v[:,0]=0;self.v[:,-1]=0;self.w[:,:,0]=0;self.w[:,:,-1]=0
    def project(self,dt):
        if dt<=0:raise ValueError('invalid dt')
        self._enforce_boundaries()
        d=self.divergence();shape=self.shape;n=d.size
        rhs=-(self.density/dt)*self.dx**2*d.ravel()
        # Neumann finite-volume Laplacian. Build once, reuse across steps.
        # The constant nullspace is removed by solving on the mean-zero subspace.
        # CG avoids a cubic sparse direct factorization at larger grid sizes.
        rhs-=rhs.mean()
        if self._pressure_operator is None:
            axes=[]
            for count in shape:
                main=np.full(count,2.,dtype=float);main[0]=main[-1]=1.
                axes.append(diags([-np.ones(count-1),main,-np.ones(count-1)],
                                  [-1,0,1],shape=(count,count),format='csr'))
            ax,ay,az=axes
            self._pressure_operator=(kron(kron(ax,eye(shape[1],format='csr')),eye(shape[2],format='csr'))
                                     +kron(kron(eye(shape[0],format='csr'),ay),eye(shape[2],format='csr'))
                                     +kron(kron(eye(shape[0],format='csr'),eye(shape[1],format='csr')),az)).tocsr()
            diagonal=self._pressure_operator.diagonal()
            self._pressure_preconditioner=LinearOperator((n,n),matvec=lambda x:x/diagonal)
        pressure_flat,info=cg(self._pressure_operator,rhs,M=self._pressure_preconditioner,
                              rtol=1e-13,atol=1e-14,maxiter=max(1000,4*max(shape)**2))
        if info!=0 or not np.isfinite(pressure_flat).all():
            raise RuntimeError(f'pressure CG failed to converge: {info}')
        pressure=pressure_flat.reshape(shape)
        h=dt/(self.density*self.dx)
        self.u[1:-1]-=h*(pressure[1:]-pressure[:-1])
        self.v[:,1:-1]-=h*(pressure[:,1:]-pressure[:,:-1])
        self.w[:,:,1:-1]-=h*(pressure[:,:,1:]-pressure[:,:,:-1])
        return pressure
    def apply_boussinesq_buoyancy(self, temperature, seconds, reference_k=300.,
                                  thermal_expansion_per_k=None):
        """Add thermal buoyancy to *incompressible* MAC vertical face velocities.

        For small relative temperature/density perturbations, buoyancy is
        g*beta*(T-T_ref) on each interior Z face. A pressure projection then
        enforces closed-box incompressibility. This does not evolve density,
        pressure work, viscous stress or the compressible gas energy equation.
        """
        t = _array3(temperature, 'buoyancy temperature', positive=True)
        if t.shape != self.shape:
            raise ValueError('buoyancy temperature grid must match flow')
        reference_k = float(reference_k)
        beta = (1. / reference_k if thermal_expansion_per_k is None
                else float(thermal_expansion_per_k))
        if not np.isfinite(seconds) or seconds <= 0 or not np.isfinite(reference_k) or reference_k <= 0:
            raise ValueError('invalid buoyancy duration/reference temperature')
        if not np.isfinite(beta) or beta < 0:
            raise ValueError('buoyancy thermal expansion must be finite and nonnegative')
        face_temp = .5 * (t[:, :, 1:] + t[:, :, :-1])
        self.w[:, :, 1:-1] += 9.80665 * beta * (face_temp-reference_k) * seconds
        self.project(seconds)
        return float(np.max(np.abs(self.w)))

    def _sample_components(self,xyz,u,v,w):
        """Sample old staggered velocity fields at physical coordinates xyz."""
        pos=np.asarray(xyz,dtype=np.float64)/self.dx
        def interp(a,offset):
            indices=[(pos[...,i]-offset[i]).ravel() for i in range(3)]
            return map_coordinates(a,indices,order=1,mode='nearest').reshape(pos.shape[:-1])
        return np.stack([interp(u,(0,.5,.5)),interp(v,(.5,0,.5)),interp(w,(.5,.5,0))],axis=-1)

    def _advect(self,dt):
        """First-order semi-Lagrangian advection on staggered faces.
        Stable but NOT energy/momentum conservative; pressure projection
        subsequently restores discrete incompressibility.
        """
        old_u,old_v,old_w=self.u.copy(),self.v.copy(),self.w.copy()
        def advect_component(shape,offset,old):
            grid=np.indices(shape,dtype=float).transpose(1,2,3,0)
            xyz=(grid+np.asarray(offset))*self.dx
            velocities=self._sample_components(xyz,old_u,old_v,old_w)
            backward=xyz-dt*velocities
            pos=backward/self.dx-np.asarray(offset)
            coords=[pos[...,i].ravel() for i in range(3)]
            return map_coordinates(old,coords,order=1,mode='nearest').reshape(shape)
        self.u=advect_component(self.u.shape,(0,.5,.5),old_u)
        self.v=advect_component(self.v.shape,(.5,0,.5),old_v)
        self.w=advect_component(self.w.shape,(.5,.5,0),old_w)
        self._enforce_boundaries()

    def _diffuse(self,dt,viscosity):
        if viscosity<=0:return
        for key in ('u','v','w'):
            x=getattr(self,key)
            pad=np.pad(x,1,mode='edge')
            middle=tuple(slice(1,-1) for _ in range(3))
            lap=np.zeros_like(x)
            for axis in range(3):
                f=[slice(1,-1)]*3;b=f.copy()
                f[axis]=slice(2,None);b[axis]=slice(None,-2)
                lap+=(pad[tuple(f)]-2.*pad[middle]+pad[tuple(b)])/self.dx**2
            setattr(self,key,x+dt*viscosity*lap)

    def step(self,seconds,viscosity_m2_s=1e-6,acceleration=(0.,0.,0.)):
        """Local 3D incompressible Navier-Stokes approximation.

        Semi-Lagrangian advection + explicit viscosity + external acceleration
        + pressure projection; zero normal wall flow. Constant density;
        no free-surface, thermal buoyancy, variable viscosity, or FSI.
        """
        if seconds<=0 or viscosity_m2_s<0:raise ValueError('invalid fluid parameters')
        force=np.asarray(acceleration,dtype=float)
        if force.shape!=(3,) or not np.isfinite(force).all():raise ValueError('invalid acceleration')
        max_speed=max(np.max(np.abs(self.u)),np.max(np.abs(self.v)),np.max(np.abs(self.w)),1e-6)
        advection_step=.45*self.dx/max_speed
        viscous_step=.45*self.dx*self.dx/max(6.*viscosity_m2_s,1e-30)
        n=max(1,int(np.ceil(seconds/min(advection_step,viscous_step))))
        if n>10000:raise ValueError('excessive fluid substeps')
        dt=seconds/n
        for _ in range(n):
            self._advect(dt)
            self._diffuse(dt,viscosity_m2_s)
            self.u+=dt*force[0]
            self.v+=dt*force[1]
            self.w+=dt*force[2]
            self.project(dt)
        return n

    def advect_density(self, density, seconds, *, enforce_nonnegative=True):
        """Conservatively transport a passive cell-centered density [kg/m^3].

        Finite-volume donor-cell fluxes through the MAC faces, zero flux through
        the box walls.  This transports *mass*, not a chemical reaction or a
        two-way fluid coupling.  Substeps satisfy the sum-of-outgoing-flux CFL
        bound for positivity even when the velocity field is not solenoidal.
        The caller owns species inventories; no state is silently mutated.
        """
        field = _array3(density, 'passive density')
        if field.shape != self.shape:
            raise ValueError('passive density shape mismatch')
        if not np.isfinite(seconds) or seconds <= 0:
            raise ValueError('invalid transport duration')
        if enforce_nonnegative and np.any(field < 0):
            raise ValueError('passive density must be nonnegative')
        if not all(np.isfinite(v).all() for v in (self.u, self.v, self.w)):
            raise ValueError('nonfinite MAC velocity')
        # Boundary fluxes are always zero, irrespective of stored wall velocities.
        u = self.u[1:-1]
        v = self.v[:, 1:-1]
        w = self.w[:, :, 1:-1]
        outgoing = np.zeros(self.shape, dtype=np.float64)
        for vel, axis in ((u, 0), (v, 1), (w, 2)):
            left = [slice(None)] * 3
            right = [slice(None)] * 3
            left[axis] = slice(None, -1)
            right[axis] = slice(1, None)
            left, right = tuple(left), tuple(right)
            outgoing[left] += np.maximum(vel, 0)
            outgoing[right] += np.maximum(-vel, 0)
        max_outgoing = float(outgoing.max())
        substeps = max(1, int(np.ceil(seconds * max_outgoing / (0.9 * self.dx))))
        if substeps > 100_000:
            raise ValueError('transport requires excessive CFL substeps')
        dt = seconds / substeps
        for _ in range(substeps):
            delta = np.zeros_like(field)
            for vel, axis in ((u, 0), (v, 1), (w, 2)):
                left = [slice(None)] * 3
                right = [slice(None)] * 3
                left[axis] = slice(None, -1)
                right[axis] = slice(1, None)
                left, right = tuple(left), tuple(right)
                flux = np.maximum(vel, 0) * field[left] + np.minimum(vel, 0) * field[right]
                transfer = (dt / self.dx) * flux
                delta[left] -= transfer
                delta[right] += transfer
            field += delta
        if enforce_nonnegative and np.any(field < -1e-12 * max(1., float(np.max(np.abs(density))))):
            raise FloatingPointError('passive density became negative')
        return field, substeps

    @property
    def max_divergence(self):return float(np.max(np.abs(self.divergence())))
    def to_dict(self):
        return dict(shape=self.shape,dx=self.dx,density=self.density,
                    u=self.u.tolist(),v=self.v.tolist(),w=self.w.tolist())
    @classmethod
    def from_dict(cls,d):
        f=cls(d['shape'],d['dx'],d['density'])
        for key in ('u','v','w'):
            val=np.asarray(d[key],dtype=float)
            if val.shape!=getattr(f,key).shape:raise ValueError('velocity shape mismatch')
            setattr(f,key,val)
        return f
