"""Local 3D incompressible MAC fluid grid (moved from field_solvers)."""
from __future__ import annotations
import numpy as np
from scipy.sparse import lil_matrix, diags, kron, eye
from scipy.sparse.linalg import spsolve, cg, LinearOperator
from scipy.ndimage import map_coordinates
from systema.units import _array3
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
