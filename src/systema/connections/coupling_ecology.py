"""Plants, regional climate, sunlight and physical animal stages (G)."""
from __future__ import annotations
import math
import numpy as np
from systema.g_ecology.ecohydrology import IndividualPlant, PlantPopulation
from systema.g_ecology.animal_physics import PhysicalAnimalState, SPECIES_BODY
from systema.g_ecology.grazing import GrazingLink
from systema.g_ecology.plant_colliders import PlantColliderLink, build_plant_solid
from systema.g_ecology.climate_boundary import RegionalClimateBoundary
from systema.o_optics.sunlight import SunlightBoundary, light_factors
from systema.g_ecology.biophysics import Organism
from systema.k_mechanics.mechanics import Body
from systema.g_ecology.ecology import Animal


class EcologyStages:
    """Plants, regional climate, sunlight and physical animal stages (G).

    Methods of CoupledSimulator (mixed in, so state lives on the simulator).
    """

    def bind_plant_collider(self, plant_id, *, pitch_m=.1, max_voxels=512):
        """Attach a rooted, collidable biomass geometry to an individual plant.

        The same plant carbon inventory determines body mass. All collider
        updates go through this coordinator, never through untracked
        World.engrave operations; a native engine re-registers changed shapes.
        """
        if self.local_plants is None or plant_id not in self.local_plants.plants:
            raise ValueError('register individual plant carbon before its collider')
        if plant_id in self.plant_colliders:
            raise ValueError('duplicate plant collider')
        body_id='plant:'+plant_id
        if body_id in self.world.mechanics.bodies:
            raise ValueError('plant collider body ID already used')
        link=PlantColliderLink(plant_id,body_id,pitch_m,max_voxels)
        plant=self.local_plants.plants[plant_id]
        solid=build_plant_solid(plant,link)
        position=np.asarray(plant.position_m,dtype=float)
        self.world.chunk_of(position)
        self.world.add_body(Body(body_id,position,material=solid.material,
                                 mass=solid.mass,static=True),solid)
        self.plant_colliders[plant_id]=link
        return link

    def _sync_plant_colliders(self):
        if not self.plant_colliders:
            return
        for key,link in list(self.plant_colliders.items()):
            if self.local_plants is None or key not in self.local_plants.plants:
                raise RuntimeError('plant collider lost its authoritative carbon owner')
            plant=self.local_plants.plants[key]
            if plant.carbon_kg<=0:
                # Explicit owner-supervised retirement. No voxel debris is
                # generated: all carbon has already transferred to diet or
                # atmosphere, and the same embodied dry mass disappears.
                self.world.mechanics.remove(link.body_id)
                self.world.geometry.pop(link.body_id)
                del self.plant_colliders[key]
                continue
            replacement=build_plant_solid(plant,link)
            current=self.world.geometry[link.body_id]
            body=self.world.mechanics.bodies[link.body_id]
            if current.cells.shape!=replacement.cells.shape:
                # Rebuild from the same original root coordinate; never grow
                # from the (possibly elevated) body centre of mass.
                replacement.revision=current.revision+1
                self.world.geometry[link.body_id]=replacement
                body.position=np.asarray(plant.position_m,dtype=float).copy()
                self.world.refresh_body_geometry(link.body_id)
            elif current.effective_mass_kg!=replacement.effective_mass_kg:
                current.edit(effective_mass_kg=replacement.effective_mass_kg)
                self.world.refresh_body_geometry(link.body_id)

    def bind_regional_climate(self,region_x,region_y,*,rainfall_scale=1.,
                              insolation_scale=1.,temperature_offset_k=0.):
        """Drive actual local water/plant fields from the deterministic World
        region/day climate, without creating an infinite rainfall source.
        """
        if self.hydrologic_cycle is None or self.local_plants is None:
            raise RuntimeError('regional climate requires finite water cycle and plants')
        if self.regional_climate is not None:
            raise ValueError('regional climate is already bound')
        driver=RegionalClimateBoundary(region_x,region_y,rainfall_scale,
                                       insolation_scale,temperature_offset_k)
        driver.sample(self.world.seed,self.world.time)  # prevalidate
        self.regional_climate=driver
        return driver

    def _regional_climate_step(self):
        if self.regional_climate is None:
            return
        if self.hydrologic_cycle is None or self.local_plants is None:
            raise RuntimeError('regional climate lost its finite forcing owners')
        sample=self.regional_climate.sample(self.world.seed,self.world.time)
        self.ambient_k=sample['ambient_k']
        self.local_insolation=sample['insolation']
        self.hydrologic_cycle.rainfall_rate_m_s=sample['rain_m_s']

    def enable_plant_shadows(self,sun_direction_xyz=(.5,-.6,1.),*,
                             max_distance_m=80.,diffuse_fraction=.15):
        """Opt-in sunline shadowing for actual anchored individual plants."""
        if self.local_plants is None:
            raise RuntimeError('enable individual plants before sunlight shadow tracking')
        boundary=SunlightBoundary(sun_direction_xyz,max_distance_m,diffuse_fraction)
        self.sunlight_boundary=boundary
        return boundary

    # shortcut: sunline shading is recomputed once per simulated second (its ray casts were 85 % of a
    # 0.02 s observer step); a moving occluder shades plants up to 1 s late, negligible for
    # photosynthesis that integrates over hours. Lower the period if fast shading matters.
    PLANT_LIGHT_PERIOD_S=1.

    def _plant_light_for_step(self):
        """Light factors for this step, cached per PLANT_LIGHT_PERIOD_S bucket of World time.

        The cache is part of the snapshot, so a run restored mid-bucket uses the same factors.
        """
        if self.sunlight_boundary is None or self.local_plants is None:
            return None
        bucket=int(self.world.time//self.PLANT_LIGHT_PERIOD_S)
        cached=self._plant_light_cache
        if cached is None or cached[0]!=bucket or set(cached[1])!=set(self.local_plants.plants):
            self._plant_light_cache=(bucket,self._plant_light_factors())
        return dict(self._plant_light_cache[1])

    def _plant_light_factors(self):
        if self.sunlight_boundary is None or self.local_plants is None:
            return None
        colliders={k:v.body_id for k,v in self.plant_colliders.items()}
        return light_factors(self.world,self.local_plants.plants,
                             self.sunlight_boundary,colliders)

    def register_local_plants(self, atmospheric_carbon_kg=100.):
        """Separate finite-carbon individual ecology; no aggregate biomass duplication."""
        if self.soil_water is None or self.world.terrain is None:
            raise RuntimeError('register terrain soil before individual plants')
        if self.local_plants is not None:
            raise ValueError('plant system already registered')
        self.local_plants=PlantPopulation(atmospheric_carbon_kg)
        return self.local_plants

    def add_local_plant(self, plant_id, species, cell, initial_carbon_kg):
        if self.local_plants is None or self.soil_water is None:
            raise RuntimeError('register local plant system first')
        cell=tuple(cell)
        if (len(cell)!=2 or any(not isinstance(c,int) or c<0 or
            c>=self.soil_water.water_m3.shape[i] for i,c in enumerate(cell))):
            raise ValueError('plant cell outside soil grid')
        ox,oy=self.water_origin_xy
        x=ox+(cell[0]+.5)*self.water.dx
        y=oy+(cell[1]+.5)*self.water.dx
        plant=IndividualPlant(plant_id,species,cell,(x,y,self.world.terrain.height(x,y)),
                              initial_carbon_kg)
        self.local_plants.add_plant(plant)
        return plant

    def register_physical_animal(self, animal_id, *, species='deer',
                                 position=(64.,64.), stored_energy_j=3e6):
        """Attach a 3D colliding body, a finite energy reserve and rule motor.

        The physics body is a sphere approximating the animal's overall mass;
        all motion thereafter is mechanically integrated. No trained animal
        cognitive model or implicit food mass source is involved.
        """
        if animal_id in self.physical_animals or species not in SPECIES_BODY:
            raise ValueError('duplicate animal or unsupported species')
        if animal_id in self.world.animals and self.world.animals[animal_id].species!=species:
            raise ValueError('animal species identity conflict')
        if not isinstance(animal_id,str) or not animal_id:
            raise ValueError('invalid animal identifier')
        xy=np.asarray(position,dtype=float)
        if xy.shape!=(2,) or not np.isfinite(xy).all():
            raise ValueError('invalid animal spawn position')
        self.world.chunk_of([xy[0],xy[1],0.])
        if not math.isfinite(float(stored_energy_j)) or stored_energy_j<=0:
            raise ValueError('animal energy reservoir must be positive')
        mass,radius,max_speed=SPECIES_BODY[species]
        body_id='animal:'+animal_id
        if body_id in self.world.mechanics.bodies:
            raise ValueError('animal body identifier already in use')
        floor=self.world.surface_at(*xy).height_m
        start=np.array([xy[0],xy[1],floor+radius+.01],dtype=float)
        animal=self.world.animals.get(animal_id)
        if animal is None:animal=Animal(animal_id,species,start.copy(),energy=1.)
        organism=Organism(animal_id,mass,float(stored_energy_j)*animal.energy,
                          blood_kg=max(.15,mass*.06))
        state=PhysicalAnimalState(animal_id,body_id,organism,max_speed,
                                  max_force_n=mass*4.,
                                  initial_energy_j=float(stored_energy_j))
        self.world.add_body(Body(body_id,start,radius=radius,mass=mass,
                                 material='flesh',temperature=organism.temperature_k))
        animal.position=start.copy()
        self.world.animals[animal_id]=animal
        self.physical_animals[animal_id]=state
        return state

    def set_physical_animal_goal(self, animal_id, target_xy):
        if animal_id not in self.physical_animals:
            raise KeyError('unknown physical animal')
        if target_xy is not None:
            xy=np.asarray(target_xy,dtype=float)
            if xy.shape!=(2,) or not np.isfinite(xy).all():
                raise ValueError('invalid physical animal goal')
            self.world.chunk_of([*xy,0.])
        self.physical_animals[animal_id].set_goal(target_xy)

    def register_grazing_link(self, animal_id, plant_id, *,
                              carbon_rate_kg_s=2e-4, reach_m=1.5):
        """Bind individual-food identity and physical reach; no global telefeeding."""
        if (self.local_plants is None or animal_id not in self.physical_animals
            or plant_id not in self.local_plants.plants):
            raise ValueError('grazing requires a registered animal and food plant')
        if any(link.animal_id==animal_id and link.plant_id==plant_id
               for link in self.grazing_links):
            raise ValueError('duplicate grazing link')
        link=GrazingLink(animal_id,plant_id,carbon_rate_kg_s,reach_m)
        self.grazing_links.append(link)
        return link

    def _animal_grazing_step(self,dt):
        if not self.grazing_links:
            return
        import numpy as _np
        if self.local_plants is None:
            raise RuntimeError('grazing links lost their plant carbon owner')
        for link in self.grazing_links:
            state=self.physical_animals[link.animal_id]
            if not state.organism.physically_viable:
                continue
            body=self.world.mechanics.bodies[state.body_id]
            plant=self.local_plants.plants[link.plant_id]
            distance=float(_np.linalg.norm(body.position-plant.position_m))
            if distance>link.reach_m:
                continue
            taken=self.local_plants.graze(link.animal_id,link.plant_id,
                                         link.carbon_rate_kg_s*dt)
            state.feed_from_plant_carbon(taken)
            self.diagnostics.dietary_carbon_grazed_kg+=taken
            animal=self.world.animals[link.animal_id]
            animal.energy=float(_np.clip(state.organism.stored_energy_j/
                                         state.initial_energy_j,0.,1.))
            if taken>0:animal.action='graze'
        self._sync_plant_colliders()

    def _animal_force_step(self,dt):
        for state in self.physical_animals.values():
            state.apply_traction(self.world,dt)

    def _animal_state_step(self,dt,contacts):
        for state in self.physical_animals.values():
            carbon=state.after_mechanics(self.world,dt,self.ambient_k,contacts)
            if carbon>0:
                if self.local_plants is None:
                    raise RuntimeError('animal dietary carbon owner missing')
                returned=self.local_plants.respire_animal(state.animal_id,carbon)
                if not math.isclose(returned,carbon,rel_tol=1e-9,abs_tol=1e-12):
                    raise RuntimeError('dietary carbon and metabolic energy ownership disagree')
                self.diagnostics.dietary_carbon_respired_kg+=returned
