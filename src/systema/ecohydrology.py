"""Closed-budget reference soil water and individual-plant carbon exchange.

All state reservoirs have explicit physical units. Soil water is not an
equivalent of the legacy regional Ecology.soil_water dimensionless index.
Neither soil chemistry, photosynthesis nor water-use efficiency is calibrated
against field observations: these are bounded causal exchange models.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import math
import numpy as np

SPECIES=('grass','tree','shrub','grain')


def _finite_nonnegative(value, name):
    try:
        number=float(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(name+' must be finite and nonnegative') from exc
    if not math.isfinite(number) or number<0:
        raise ValueError(name+' must be finite and nonnegative')
    return number


@dataclass
class SoilWaterGrid:
    """Water storage per cell [m3], with an explicit finite pore capacity [m3]."""
    water_m3: np.ndarray
    capacity_m3: np.ndarray
    infiltration_m_s: float = 2e-6
    atmospheric_water_m3: float = 0.
    hydraulic_diffusivity_m2_s: float = 0.

    def __post_init__(self):
        self.water_m3=np.array(self.water_m3,dtype=np.float64,copy=True)
        self.capacity_m3=np.array(self.capacity_m3,dtype=np.float64,copy=True)
        if (self.water_m3.ndim!=2 or self.water_m3.shape!=self.capacity_m3.shape
            or not self.water_m3.size or not np.isfinite(self.water_m3).all()
            or not np.isfinite(self.capacity_m3).all()
            or (self.water_m3<0).any() or (self.capacity_m3<=0).any()
            or (self.water_m3>self.capacity_m3+1e-12).any()):
            raise ValueError('invalid soil volume or pore capacity')
        self.infiltration_m_s=_finite_nonnegative(self.infiltration_m_s,'infiltration_m_s')
        self.atmospheric_water_m3=_finite_nonnegative(self.atmospheric_water_m3,'atmospheric_water_m3')
        self.hydraulic_diffusivity_m2_s=_finite_nonnegative(
            self.hydraulic_diffusivity_m2_s,'hydraulic_diffusivity_m2_s')

    @classmethod
    def uniform(cls, shape, dx, *, depth_m=1., porosity=.35,
                saturation=.3, infiltration_m_s=2e-6,
                hydraulic_diffusivity_m2_s=0.):
        if (len(shape)!=2 or any(isinstance(k,bool) or not isinstance(k,(int,np.integer))
            or k<=0 for k in shape) or int(shape[0])*int(shape[1])>1_000_000):
            raise ValueError('invalid soil grid shape')
        dx=_finite_nonnegative(dx,'dx')
        depth_m=_finite_nonnegative(depth_m,'soil depth')
        porosity=_finite_nonnegative(porosity,'porosity')
        saturation=_finite_nonnegative(saturation,'saturation')
        if dx==0 or depth_m==0 or not 0<porosity<=1 or saturation>1:
            raise ValueError('soil depth/pitch/porosity/saturation out of bounds')
        cap=np.full(tuple(shape),dx*dx*depth_m*porosity,dtype=float)
        return cls(cap*saturation,cap,infiltration_m_s,0.,
                   hydraulic_diffusivity_m2_s)

    @property
    def stored_water_m3(self):
        return float(self.water_m3.sum())

    @property
    def capacity_fraction(self):
        return np.clip(self.water_m3/self.capacity_m3,0,1)

    def total_water_m3(self, surface, *, snowpack=None):
        self._check_surface(surface)
        extra=0. if snowpack is None else snowpack.total_water_m3
        return self.stored_water_m3+surface.volume_m3+self.atmospheric_water_m3+extra

    def _check_surface(self, surface):
        if (surface is None or surface.depth.shape!=self.water_m3.shape
            or not math.isfinite(float(surface.dx)) or surface.dx<=0):
            raise ValueError('soil and surface water grids are incompatible')

    def infiltrate(self, surface, dt_s):
        """Transfer existing water from SurfaceWater, with no hidden rain source."""
        dt=_finite_nonnegative(dt_s,'time')
        self._check_surface(surface)
        if dt==0:return 0.
        area=surface.dx**2
        available=surface.depth*area
        free=np.maximum(0.,self.capacity_m3-self.water_m3)
        amount=np.minimum(np.minimum(available,free),self.infiltration_m_s*area*dt)
        if not np.isfinite(amount).all() or (amount<0).any():
            raise FloatingPointError('soil infiltration overflow')
        # Both water owners are committed after pre-validating entire grid.
        surface.depth-=amount/area
        self.water_m3+=amount
        return float(amount.sum())

    def lateral_diffusion(self,dt_s,dx_m,*,max_substeps=10000):
        """Conservative 2D horizontal pore-water diffusion with zero-flux edges.

        Transfers are driven by normalized pore saturation, with face storage
        based on the smaller adjacent capacity. The explicit 4-neighbor
        coefficient is bounded at <=0.2 per substep to prevent any source
        becoming negative or destination exceeding its finite pore capacity.

        This is a reduced saturation diffusion proxy, not Darcy-richards
        groundwater hydraulics, unsaturated capillarity, or vertical flow.
        """
        dt=_finite_nonnegative(dt_s,'soil transport time')
        dx=_finite_nonnegative(dx_m,'soil transport pitch')
        if dx<=0 or isinstance(max_substeps,bool) or max_substeps<1:
            raise ValueError('soil transport pitch/budget invalid')
        if dt==0 or self.hydraulic_diffusivity_m2_s==0:
            return 0
        courant=self.hydraulic_diffusivity_m2_s*dt/dx**2
        if not math.isfinite(courant):
            raise ValueError('soil diffusion Courant number overflow')
        n=int(math.ceil(courant/.2))
        if n>max_substeps:
            raise RuntimeError('soil diffusion needs too many explicit substeps')
        strength=courant/n
        w=self.water_m3.copy()
        capacity=self.capacity_m3
        for _ in range(n):
            saturation=w/capacity
            face_x=(strength*np.minimum(capacity[:-1],capacity[1:])*
                    (saturation[:-1]-saturation[1:]))
            face_y=(strength*np.minimum(capacity[:,:-1],capacity[:,1:])*
                    (saturation[:,:-1]-saturation[:,1:]))
            delta=np.zeros_like(w)
            delta[:-1]-=face_x
            delta[1:]+=face_x
            delta[:,:-1]-=face_y
            delta[:,1:]+=face_y
            next_w=w+delta
            if (not np.isfinite(next_w).all() or
                (next_w<-1e-9).any() or (next_w>capacity+1e-9).any()):
                raise FloatingPointError('soil transport violated finite pore volume')
            w=next_w
        total_before=float(self.water_m3.sum())
        total_after=float(w.sum())
        if not math.isclose(total_before,total_after,rel_tol=2e-12,abs_tol=1e-11):
            raise ArithmeticError('soil transport did not conserve water')
        self.water_m3=w
        return n

    def to_dict(self):
        return dict(water_m3=self.water_m3.tolist(),capacity_m3=self.capacity_m3.tolist(),
                    infiltration_m_s=self.infiltration_m_s,
                    atmospheric_water_m3=self.atmospheric_water_m3,
                    hydraulic_diffusivity_m2_s=self.hydraulic_diffusivity_m2_s)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


@dataclass
class IndividualPlant:
    """Simple living carbon owner anchored to one soil cell and world position."""
    id: str
    species: str
    cell: tuple[int,int]
    position_m: tuple[float,float,float]
    carbon_kg: float

    def __post_init__(self):
        if not isinstance(self.id,str) or not self.id or self.species not in SPECIES:
            raise ValueError('invalid plant identity or species')
        self.cell=tuple(self.cell)
        if len(self.cell)!=2 or any(not isinstance(k,int) or k<0 for k in self.cell):
            raise ValueError('invalid plant soil cell')
        self.position_m=tuple(float(x) for x in self.position_m)
        if len(self.position_m)!=3 or not all(math.isfinite(x) for x in self.position_m):
            raise ValueError('invalid plant position')
        self.carbon_kg=_finite_nonnegative(self.carbon_kg,'plant carbon')

    def to_dict(self):
        return dict(id=self.id,species=self.species,cell=list(self.cell),
                    position_m=list(self.position_m),carbon_kg=self.carbon_kg)

    @classmethod
    def from_dict(cls,data):
        return cls(**data)


@dataclass
class PlantPopulation:
    """Finite atmospheric carbon source and explicit transpiration sink.

    All growth carbon is debited from atmospheric_carbon_kg; metabolic carbon
    is returned there. Root uptake debits soil water; the same volume is
    credited to soil.atmospheric_water_m3. No arbitrary mass creation.
    """
    atmospheric_carbon_kg: float = 100.
    plants: dict[str,IndividualPlant] = field(default_factory=dict)
    carbon_assimilation_kg: float = 0.
    carbon_respired_kg: float = 0.
    water_transpired_m3: float = 0.
    animal_dietary_carbon_kg: dict[str,float] = field(default_factory=dict)
    carbon_grazed_kg: float = 0.
    animal_respired_carbon_kg: float = 0.

    def __post_init__(self):
        self.atmospheric_carbon_kg=_finite_nonnegative(self.atmospheric_carbon_kg,'atmospheric carbon')
        for key, plant in self.plants.items():
            if key!=plant.id:
                raise ValueError('plant inventory id mismatch')
        for key,value in self.animal_dietary_carbon_kg.items():
            if not isinstance(key,str) or not key:
                raise ValueError('invalid dietary carbon owner')
            self.animal_dietary_carbon_kg[key]=_finite_nonnegative(value,'animal dietary carbon')
        self.carbon_grazed_kg=_finite_nonnegative(self.carbon_grazed_kg,'carbon grazing ledger')
        self.animal_respired_carbon_kg=_finite_nonnegative(self.animal_respired_carbon_kg,'animal respiration ledger')

    def add_plant(self, plant):
        if not isinstance(plant,IndividualPlant) or plant.id in self.plants:
            raise ValueError('invalid or duplicate plant')
        if plant.carbon_kg>self.atmospheric_carbon_kg:
            raise ValueError('insufficient atmospheric carbon for initial plant inventory')
        self.atmospheric_carbon_kg-=plant.carbon_kg
        self.plants[plant.id]=plant

    @property
    def total_carbon_kg(self):
        return (self.atmospheric_carbon_kg
                + sum(p.carbon_kg for p in self.plants.values())
                + sum(self.animal_dietary_carbon_kg.values()))

    def graze(self, animal_id, plant_id, requested_carbon_kg):
        """Carbon changes owner exactly once: plant -> animal dietary stock."""
        requested=_finite_nonnegative(requested_carbon_kg,'requested grazing carbon')
        if not isinstance(animal_id,str) or not animal_id:
            raise ValueError('invalid animal dietary owner')
        if plant_id not in self.plants:
            raise ValueError('unknown individual food plant')
        plant=self.plants[plant_id]
        taken=min(requested,plant.carbon_kg)
        plant.carbon_kg-=taken
        self.animal_dietary_carbon_kg[animal_id]=(
            self.animal_dietary_carbon_kg.get(animal_id,0.)+taken)
        self.carbon_grazed_kg+=taken
        return taken

    def respire_animal(self, animal_id, requested_carbon_kg):
        """Consumed dietary carbon is returned to the finite atmospheric owner."""
        requested=_finite_nonnegative(requested_carbon_kg,'requested carbon respiration')
        available=self.animal_dietary_carbon_kg.get(animal_id,0.)
        taken=min(requested,available)
        self.animal_dietary_carbon_kg[animal_id]=available-taken
        self.atmospheric_carbon_kg+=taken
        self.animal_respired_carbon_kg+=taken
        return taken

    def step(self, soil, dt_s, *, ambient_k=293.15, insolation=1.,
             per_plant_insolation=None):
        """Bounded carbon uptake, respiration and root water consumption.

        Rate constants are reference values, not validated biological kinetics.
        The whole caller step is prevalidated; plants are processed in sorted
        order for deterministic replay. Individual fluxes have a ledger.
        """
        if not isinstance(soil,SoilWaterGrid):
            raise TypeError('soil owner required')
        dt=_finite_nonnegative(dt_s,'time')
        if dt==0:return dict(assimilated_kg=0.,respired_kg=0.,transpired_m3=0.)
        if not math.isfinite(float(ambient_k)) or not math.isfinite(float(insolation)):
            raise ValueError('finite environmental input required')
        # Bounded environmental response (no photosynthesis below freezing).
        light=max(0.,min(1.5,float(insolation)))
        thermal=max(0.,min(1.,(float(ambient_k)-273.15)/20.))
        if per_plant_insolation is None:
            per_plant_insolation={}
        if not isinstance(per_plant_insolation,dict):
            raise ValueError('plant light factors must be a named mapping')
        for key,value in per_plant_insolation.items():
            if key not in self.plants or not math.isfinite(float(value)) or not 0<=float(value)<=1:
                raise ValueError('invalid physically observed plant light factor')
        for plant in self.plants.values():
            if (plant.cell[0]>=soil.water_m3.shape[0]
                or plant.cell[1]>=soil.water_m3.shape[1]
                or not math.isfinite(plant.carbon_kg) or plant.carbon_kg<0):
                raise ValueError('invalid plant or plant outside soil grid')
        # Create new state first; commit only after every transfer is finite.
        water=soil.water_m3.copy()
        atmosphere=float(self.atmospheric_carbon_kg)
        carbons={k:float(p.carbon_kg) for k,p in self.plants.items()}
        assimilated=respired=transpired=0.
        for name in sorted(self.plants):
            plant=self.plants[name]
            # Species-dependent rates in s^-1; reference-only.
            rate={'grass':2.5e-7,'tree':1.1e-7,'shrub':1.8e-7,'grain':3.2e-7}[plant.species]
            carbon=carbons[name]
            desired=carbon*rate*dt*light*thermal*float(per_plant_insolation.get(name,1.))
            # Need 0.25 m3 of water per kg C fixed. Water is then
            # transpirated to the atmosphere; no artificial water uptake.
            water_needed=desired*.25
            usable=min(float(water[plant.cell]),water_needed)
            gain=min(atmosphere,usable/.25)
            used=gain*.25
            water[plant.cell]-=used
            atmosphere-=gain
            respiration=min(carbon,carbon*3e-8*dt)
            atmosphere+=respiration
            carbons[name]=carbon+gain-respiration
            assimilated+=gain;respired+=respiration;transpired+=used
        if (not np.isfinite(water).all() or (water<-1e-9).any()
            or not math.isfinite(atmosphere) or atmosphere< -1e-9
            or any(not math.isfinite(v) or v< -1e-9 for v in carbons.values())):
            raise FloatingPointError('plant exchange became unstable')
        soil.water_m3=water
        soil.atmospheric_water_m3+=transpired
        self.atmospheric_carbon_kg=atmosphere
        for key,val in carbons.items():self.plants[key].carbon_kg=val
        self.carbon_assimilation_kg+=assimilated
        self.carbon_respired_kg+=respired
        self.water_transpired_m3+=transpired
        return dict(assimilated_kg=assimilated,respired_kg=respired,
                    transpired_m3=transpired)

    def to_dict(self):
        return dict(atmospheric_carbon_kg=self.atmospheric_carbon_kg,
                    plants={key:plant.to_dict() for key,plant in self.plants.items()},
                    carbon_assimilation_kg=self.carbon_assimilation_kg,
                    carbon_respired_kg=self.carbon_respired_kg,
                    water_transpired_m3=self.water_transpired_m3,
                    animal_dietary_carbon_kg=dict(self.animal_dietary_carbon_kg),
                    carbon_grazed_kg=self.carbon_grazed_kg,
                    animal_respired_carbon_kg=self.animal_respired_carbon_kg)

    @classmethod
    def from_dict(cls,data):
        record=dict(data)
        record['plants']={key:IndividualPlant.from_dict(p)
                          for key,p in record.get('plants',{}).items()}
        return cls(**record)
