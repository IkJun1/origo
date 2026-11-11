"""Conservative finite suspended/bed sediment tied to actual World terrain.

The initial substrate is immutable procedural rock/soil. The finite mobile
surface layer is a SEPARATE explicit owner; its dry bulk mass is never created
by an arbitrary change to procedural base elevation. The interpolation is C1
across cell-center nodes; its visual volume is a smoothed proxy for the
conserved finite-volume material inventory, not a FEM solid displacement.

Water advection uses EXACT face transports exported by SurfaceWater.step,
rather than predicting flow a second time. This is not calibrated sediment
hydrodynamics, a full Exner morphodynamics solver or turbulent entrainment.
"""
from __future__ import annotations

import math
import numpy as np


class TerrainSedimentLayer:
    def __init__(self,bed_m3,suspended_m3,origin_xy,dx_m, *,
                 dry_density_kg_m3=1600.,erosion_rate_m_s=2e-5,
                 settling_rate_s=.02):
        self.bed_m3=np.asarray(bed_m3,dtype=float).copy()
        self.suspended_m3=np.asarray(suspended_m3,dtype=float).copy()
        self.origin_xy=np.asarray(origin_xy,dtype=float).copy()
        self.dx=float(dx_m)
        self.dry_density=float(dry_density_kg_m3)
        self.erosion_rate=float(erosion_rate_m_s)
        self.settling_rate=float(settling_rate_s)
        if (self.bed_m3.ndim!=2 or min(self.bed_m3.shape)<2
            or self.bed_m3.shape!=self.suspended_m3.shape
            or self.bed_m3.size>1_000_000
            or not np.isfinite(self.bed_m3).all()
            or not np.isfinite(self.suspended_m3).all()
            or (self.bed_m3<0).any() or (self.suspended_m3<0).any()
            or self.origin_xy.shape!=(2,) or not np.isfinite(self.origin_xy).all()
            or not math.isfinite(self.dx) or self.dx<=0
            or not math.isfinite(self.dry_density) or self.dry_density<=0
            or not math.isfinite(self.erosion_rate) or self.erosion_rate<0
            or not math.isfinite(self.settling_rate) or self.settling_rate<0):
            raise ValueError('invalid finite sediment layer')

    @classmethod
    def uniform(cls,shape,origin_xy,dx_m,initial_bed_depth_m=.08,**kw):
        shape=tuple(shape)
        if (len(shape)!=2 or any(type(v) is not int or v<2 for v in shape)
            or shape[0]*shape[1]>1_000_000
            or not math.isfinite(float(initial_bed_depth_m))
            or initial_bed_depth_m<0 or not math.isfinite(float(dx_m))
            or dx_m<=0):
            raise ValueError('invalid finite mobile sediment extent')
        volume=float(initial_bed_depth_m)*float(dx_m)**2
        return cls(np.full(shape,volume),np.zeros(shape),origin_xy,dx_m,**kw)

    @property
    def total_volume_m3(self):
        return float(self.bed_m3.sum()+self.suspended_m3.sum())

    @property
    def total_mass_kg(self):
        return self.total_volume_m3*self.dry_density

    @property
    def suspended_mass_kg(self):
        return float(self.suspended_m3.sum())*self.dry_density

    def _corner(self,ix,iy,field):
        nx,ny=field.shape
        mask=(ix>=0)&(ix<nx)&(iy>=0)&(iy<ny)
        return np.where(mask,field[np.clip(ix,0,nx-1),np.clip(iy,0,ny-1)],0.)

    def displacement_gradient(self,x_m,y_m):
        xx,yy=np.broadcast_arrays(np.asarray(x_m,dtype=float),
                                   np.asarray(y_m,dtype=float))
        if xx.size>1_000_000 or not np.isfinite(xx).all() or not np.isfinite(yy).all():
            raise ValueError('sediment query must be finite and bounded')
        gx=(xx-self.origin_xy[0])/self.dx-.5
        gy=(yy-self.origin_xy[1])/self.dx-.5
        ix=np.floor(gx).astype(np.int64)
        iy=np.floor(gy).astype(np.int64)
        tx=gx-ix;ty=gy-iy
        sx=tx*tx*(3-2*tx);sy=ty*ty*(3-2*ty)
        dsx=6*tx*(1-tx)/self.dx
        dsy=6*ty*(1-ty)/self.dx
        h=self.bed_m3/(self.dx**2)
        a=self._corner(ix,iy,h)
        b=self._corner(ix+1,iy,h)
        c=self._corner(ix,iy+1,h)
        d=self._corner(ix+1,iy+1,h)
        low=a+(b-a)*sx
        high=c+(d-c)*sx
        height=low+(high-low)*sy
        dx=((b-a)*(1-sy)+(d-c)*sy)*dsx
        dy=(high-low)*dsy
        return height,dx,dy

    def height_many(self,x_m,y_m):
        return self.displacement_gradient(x_m,y_m)[0]

    def step(self,water,dt_s,prior_water_depth_m,face_flux_m3):
        """One finite, conservative entrainment/transport/deposition update.

        Water state is already advanced. Its actual donor-limited face volumes
        are used with donor concentrations calculated from PRE-transport water.
        No outflow through the boundaries and no erosion below finite bed stock.
        """
        dt=float(dt_s)
        if not math.isfinite(dt) or dt<=0:
            raise ValueError('invalid sediment clock step')
        if (water.depth.shape!=self.bed_m3.shape
            or not math.isclose(float(water.dx),self.dx,rel_tol=1e-12)):
            raise ValueError('sediment and surface-water geometry mismatch')
        initial_depth=np.asarray(prior_water_depth_m,dtype=float)
        fx=np.asarray(face_flux_m3['x'],dtype=float)
        fy=np.asarray(face_flux_m3['y'],dtype=float)
        if (initial_depth.shape!=self.bed_m3.shape
            or fx.shape!=(self.bed_m3.shape[0]-1,self.bed_m3.shape[1])
            or fy.shape!=(self.bed_m3.shape[0],self.bed_m3.shape[1]-1)
            or not np.isfinite(initial_depth).all() or (initial_depth<0).any()
            or not np.isfinite(fx).all() or not np.isfinite(fy).all()):
            raise ValueError('invalid finite water-to-sediment transport flux')
        before=self.total_volume_m3
        bed=self.bed_m3.copy()
        suspended=self.suspended_m3.copy()
        head=water.terrain+initial_depth
        gx,gy=np.gradient(head,self.dx)
        slope=np.hypot(gx,gy)
        # Only water-covered mobile grains can be entrained. The coefficient
        # scales with the local head gradient, NOT a calibrated bed shear.
        entrained=np.minimum(bed,
            self.erosion_rate*dt*self.dx**2*np.minimum(slope,2.)*
            np.clip(initial_depth/.02,0.,1.))
        bed-=entrained
        suspended+=entrained
        water_m3=initial_depth*self.dx**2
        concentration=np.divide(suspended,water_m3,
                     out=np.zeros_like(suspended),where=water_m3>1e-12)
        moved_x=fx*np.where(fx>=0,concentration[:-1],concentration[1:])
        moved_y=fy*np.where(fy>=0,concentration[:,:-1],concentration[:,1:])
        delta=np.zeros_like(suspended)
        delta[:-1]-=moved_x
        delta[1:]+=moved_x
        delta[:,:-1]-=moved_y
        delta[:,1:]+=moved_y
        suspended+=delta
        if (not np.isfinite(suspended).all() or (suspended<-1e-9).any()):
            raise FloatingPointError('sediment advection exceeded mobile donor stock')
        # Exponential settling is nonnegative for any finite dt. Dry cells
        # cannot hold a suspended-water reservoir.
        settled=suspended*(1.-np.exp(-self.settling_rate*dt))
        settled=np.where(water.depth<=1e-12,suspended,settled)
        suspended-=settled
        bed+=settled
        after=float(bed.sum()+suspended.sum())
        if (not np.isfinite(bed).all() or not np.isfinite(suspended).all()
            or (bed<-1e-9).any() or (suspended<-1e-9).any()
            or not math.isclose(before,after,rel_tol=2e-12,abs_tol=1e-10)):
            raise ArithmeticError('sediment solid+suspension conservation failed')
        self.bed_m3=bed
        self.suspended_m3=suspended
        return dict(eroded_m3=float(entrained.sum()),
                    deposited_m3=float(settled.sum()),
                    advected_m3=float(abs(moved_x).sum()+abs(moved_y).sum()),
                    remaining_m3=after)

    def to_dict(self):
        return dict(bed_m3=self.bed_m3.tolist(),
                    suspended_m3=self.suspended_m3.tolist(),
                    origin_xy=self.origin_xy.tolist(),dx_m=self.dx,
                    dry_density_kg_m3=self.dry_density,
                    erosion_rate_m_s=self.erosion_rate,
                    settling_rate_s=self.settling_rate)

    @classmethod
    def from_dict(cls,record):
        return cls(**record)
