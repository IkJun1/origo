"""Deterministic C1 continuous world-scale heightfield.

The same seeded global lattice is queried by region ecology, reference
mechanical contact and overland hydrology. No tile-local random offsets are
allowed: chunk borders therefore have matching heights and gradients.

This is a bounded-resolution *terrain proxy*, not a geologically calibrated
DEM, deformable soil, a complete vegetation mesh, or a native Chrono terrain.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import math
import numpy as np


@dataclass(frozen=True)
class TerrainSample:
    height_m: float
    normal: tuple[float, float, float]
    slope: float
    material: str


class TerrainHeightfield:
    """Procedural continuous height with analytic derivatives (Z-up, SI units)."""

    def __init__(self, seed=42, cell_m=32., amplitude_m=4., base_height_m=0.):
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ValueError('terrain seed must be an integer')
        params=(cell_m, amplitude_m, base_height_m)
        if not all(math.isfinite(float(v)) for v in params) or cell_m<=0 or amplitude_m<0:
            raise ValueError('invalid terrain scale, amplitude or base height')
        self.seed=seed
        self.cell_m=float(cell_m)
        self.amplitude_m=float(amplitude_m)
        self.base_height_m=float(base_height_m)
        self.sediment_layer=None  # authoritative finite mobile surface stock
        self.snowpack=None  # authoritative finite snow-water-equivalent stock

    def _node(self, octave, x, y):
        payload=f'{self.seed}:{octave}:{x}:{y}'.encode()
        value=int.from_bytes(hashlib.blake2b(payload,digest_size=8).digest(),'little')
        return 2.*value/(2**64)-1.

    def _value_gradient(self, x, y, octave):
        # Fractal octave with different *global* lattice periods. Smoothstep
        # gives zero derivative at each lattice boundary, even across tiles.
        period=self.cell_m*(2**octave)
        gx=x/period;gy=y/period
        ix=math.floor(gx);iy=math.floor(gy)
        tx=gx-ix;ty=gy-iy
        sx=tx*tx*(3.-2.*tx);sy=ty*ty*(3.-2.*ty)
        dsx=6.*tx*(1.-tx)/period
        dsy=6.*ty*(1.-ty)/period
        a=self._node(octave,ix,iy);b=self._node(octave,ix+1,iy)
        c=self._node(octave,ix,iy+1);d=self._node(octave,ix+1,iy+1)
        lower=a+(b-a)*sx;upper=c+(d-c)*sx
        height=lower+(upper-lower)*sy
        dhdx=((b-a)*(1.-sy)+(d-c)*sy)*dsx
        dhdy=(upper-lower)*dsy
        return height,dhdx,dhdy

    def sample(self, x_m, y_m):
        x=float(x_m);y=float(y_m)
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError('terrain position must be finite')
        height=self.base_height_m
        gradx=grady=0.
        weights=(1.,.45,.2)
        # Normalize so amplitude_m bounds the absolute signed displacement.
        scale=self.amplitude_m/sum(weights)
        for octave,weight in enumerate(weights):
            value,dx,dy=self._value_gradient(x,y,octave)
            height+=scale*weight*value
            gradx+=scale*weight*dx
            grady+=scale*weight*dy
        if self.sediment_layer is not None:
            sediment,dsx,dsy=self.sediment_layer.displacement_gradient(x,y)
            height+=float(sediment)
            gradx+=float(dsx);grady+=float(dsy)
        snow_depth=0.
        if self.snowpack is not None:
            depth,gx,gy=self.snowpack.displacement_gradient(x,y)
            snow_depth=float(depth)
            height+=snow_depth
            gradx+=float(gx);grady+=float(gy)
        slope=math.hypot(gradx,grady)
        length=math.sqrt(1.+slope*slope)
        normal=(-gradx/length,-grady/length,1./length)
        material=('snow' if snow_depth>.003 else
                  ('granite' if slope>.38 else 'soil'))
        return TerrainSample(float(height),normal,float(slope),material)

    def height(self,x_m,y_m):
        return self.sample(x_m,y_m).height_m

    def height_many(self, x_m, y_m):
        """Vectorized globally consistent heights (see sample_many)."""
        return self.sample_many(x_m, y_m)[0]

    def sample_many(self, x_m, y_m):
        """Vectorized sample(): (height, d/dx, d/dy, material) with the same rule.

        Hash each DISTINCT lattice node once, even for thousands of rays.
        Identical global coordinates always yield the same terrain value
        regardless of region/chunk loading order.
        """
        xx,yy=np.broadcast_arrays(np.asarray(x_m,dtype=float),
                                   np.asarray(y_m,dtype=float))
        if xx.size>1_000_000 or not np.isfinite(xx).all() or not np.isfinite(yy).all():
            raise ValueError('terrain query must be finite and bounded')
        out=np.full(xx.shape,self.base_height_m,dtype=float)
        gradx=np.zeros(xx.shape)
        grady=np.zeros(xx.shape)
        weights=(1.,.45,.2)
        scale=self.amplitude_m/sum(weights)
        for octave,weight in enumerate(weights):
            period=self.cell_m*(2**octave)
            gx=xx/period;gy=yy/period
            ix=np.floor(gx).astype(np.int64);iy=np.floor(gy).astype(np.int64)
            tx=gx-ix;ty=gy-iy
            sx=tx*tx*(3.-2.*tx);sy=ty*ty*(3.-2.*ty)
            xi=ix.ravel();yi=iy.ravel()
            px=np.concatenate((xi,xi+1,xi,xi+1))
            py=np.concatenate((yi,yi,yi+1,yi+1))
            # One int64 key per lattice node: a 1-D unique is far faster than unique(axis=0).
            keys,inverse=np.unique(px*(1<<32)+(py+(1<<31)),return_inverse=True)
            values=np.fromiter((self._node(octave,int(k)>>32,(int(k)&0xffffffff)-(1<<31)) for k in keys),
                               dtype=float,count=len(keys))
            inverse=inverse.ravel()
            a,b,c,d=(part.reshape(xx.shape) for part in np.split(values[inverse],4))
            low=a+(b-a)*sx
            high=c+(d-c)*sx
            out+=scale*weight*(low+(high-low)*sy)
            gradx+=scale*weight*((b-a)*(1.-sy)+(d-c)*sy)*(6.*tx*(1.-tx)/period)
            grady+=scale*weight*(high-low)*(6.*ty*(1.-ty)/period)
        if self.sediment_layer is not None:
            depth,dx,dy=self.sediment_layer.displacement_gradient(xx,yy)
            out+=depth;gradx+=dx;grady+=dy
        snow=np.zeros(xx.shape)
        if self.snowpack is not None:
            snow,dx,dy=self.snowpack.displacement_gradient(xx,yy)
            out+=snow;gradx+=dx;grady+=dy
        material=np.where(snow>.003,'snow',np.where(np.hypot(gradx,grady)>.38,'granite','soil'))
        return out,gradx,grady,material

    def grid(self, origin_xy, shape, dx):
        """Sample the shared terrain at SurfaceWater cell centers.

        Axis 0 is world X and axis 1 world Y, matching CoupledSimulator's
        existing buoyancy lookup. A sampled bed stays fixed during routing.
        """
        if len(shape)!=2 or any(isinstance(i,bool) or not isinstance(i,(int,np.integer))
                                or i<=0 for i in shape) or int(shape[0])*int(shape[1])>1_000_000:
            raise ValueError('invalid or too large terrain water grid')
        if not math.isfinite(float(dx)) or dx<=0:
            raise ValueError('water grid pitch must be positive')
        xy=np.asarray(origin_xy,dtype=float)
        if xy.shape!=(2,) or not np.all(np.isfinite(xy)):
            raise ValueError('invalid terrain grid origin')
        return np.array([[self.height(xy[0]+(i+.5)*dx,xy[1]+(j+.5)*dx)
                          for j in range(int(shape[1]))] for i in range(int(shape[0]))],
                        dtype=np.float64)

    def to_dict(self):
        record=dict(seed=self.seed,cell_m=self.cell_m,amplitude_m=self.amplitude_m,
                    base_height_m=self.base_height_m)
        if self.sediment_layer is not None:
            record['sediment_layer']=self.sediment_layer.to_dict()
        if self.snowpack is not None:
            record['snowpack']=self.snowpack.to_dict()
        return record

    @classmethod
    def from_dict(cls,data):
        record=dict(data)
        sediment=record.pop('sediment_layer',None)
        snow=record.pop('snowpack',None)
        obj=cls(**record)
        if sediment is not None:
            from systema.f_fluids.sediment import TerrainSedimentLayer
            obj.sediment_layer=TerrainSedimentLayer.from_dict(sediment)
        if snow is not None:
            from systema.f_fluids.snowpack import Snowpack2D
            obj.snowpack=Snowpack2D.from_dict(snow)
        return obj
