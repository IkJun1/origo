"""Large persistent world with deterministic procedural regions + lazy background
catch-up on a fixed global daily schedule. Fine mechanics only while active.
One global clock, deterministic weather keyed to region/day and seed.
"""
from __future__ import annotations
from dataclasses import dataclass,field
from pathlib import Path
import hashlib,json,math,os
import copy
import numpy as np
from systema.g_ecology.ecology import Ecology,Animal
from systema.k_mechanics.mechanics import Body,Mechanics
from systema.m_matter.geometry import VoxelSolid
from systema.c_chemistry.chemistry import Mixture
from systema.a_acoustics.acoustics import Acoustics,Sound
from systema.vec import v3
from systema.w_world.regional_flux import RegionalFluxLedger
from systema.k_mechanics.voxel_contacts import rotation_matrix
from systema.w_world.terrain import TerrainHeightfield
from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.w_world.region_path import trace_region_chord

DAY=86400.
REGION_SIZE=128.
WORLD_CHUNKS=64

def stable_uniform(*args):
    h=hashlib.blake2b(repr(args).encode(),digest_size=8).digest()
    return int.from_bytes(h,'little')/2**64

@dataclass
class Region:
    x:int
    y:int
    seed:int
    ecology:Ecology=field(default_factory=Ecology)
    last_day:int=0
    terrain_mean:float=0.
    groundwater_m:float=1.
    fire_damage:float=0.
    events:list[dict]=field(default_factory=list)
    def weather(self,day:int):
        # annual sun/temp + site-specific hashed daily rain; no dependency on visit order
        annual=2*np.pi*(day%365)/365
        temp=283.15+14*np.sin(annual-.5)+2*(stable_uniform(self.seed,self.x,self.y,day,'temp')-.5)
        rain=.006 if stable_uniform(self.seed,self.x,self.y,day,'rain')<.28 else 0.
        insolation=np.clip(.65+.35*np.sin(annual-.5),.2,1.)
        return float(temp),rain,float(insolation)
    def catch_up(self,target_day:int,external_events=()):
        if target_day<self.last_day:raise ValueError('region cannot travel backwards in time')
        by_day={}
        for e in external_events:
            if self.last_day<=e['day']<target_day:by_day.setdefault(e['day'],[]).append(e)
        for day in range(self.last_day,target_day):
            t,r,sun=self.weather(day)
            self.ecology.day(t,r,sun)
            self.groundwater_m=max(0.,.999*self.groundwater_m+r*.2)
            for event in by_day.get(day,()):
                if event['kind']=='fire':
                    burned=min(self.ecology.vegetation_kg,max(0.,event.get('intensity',.5))*self.ecology.vegetation_kg)
                    self.ecology.vegetation_kg-=burned
                    self.ecology.detritus_kg+=burned*.15
                    self.fire_damage=min(1.,self.fire_damage+burned/max(1.,self.ecology.carrying_capacity_kg))
                elif event['kind']=='rain':
                    self.ecology.soil_water=min(1.,self.ecology.soil_water+event.get('amount',0.)*4)
                elif event['kind']=='flood':
                    # Coarse regional inundation: no hydraulically resolved flood front.
                    severity=max(0.,event.get('intensity',0.))
                    self.groundwater_m+=severity*.02
                    self.ecology.soil_water=min(1.,self.ecology.soil_water+.1*severity)
                elif event['kind']=='pathogen':
                    # Exposure source only; progression is governed by ecology.day().
                    self.ecology.pathogen_load=max(0.,self.ecology.pathogen_load+event.get('intensity',0.)*.01)
                self.events.append(dict(event))
            self.fire_damage*=.999
        self.last_day=target_day
    def to_dict(self):
        return dict(x=self.x,y=self.y,seed=self.seed,ecology=self.ecology.to_dict(),last_day=self.last_day,
                    terrain_mean=self.terrain_mean,groundwater_m=self.groundwater_m,fire_damage=self.fire_damage,
                    events=copy.deepcopy(self.events))
    @classmethod
    def from_dict(cls,d):
        d=dict(d);d['ecology']=Ecology.from_dict(d['ecology'])
        d['events']=copy.deepcopy(d.get('events',[]))
        return cls(**d)

class World:
    def __init__(self,seed=42,*,mechanics=None):
        """mechanics: 'chrono' (authoritative engine) or 'cpu' (reference baseline). None reads
        SYSTEMA_MECHANICS and defaults to 'chrono'; a missing Chrono install fails, never falls back.
        """
        self.seed=int(seed)
        self.time=0.
        self.mechanics=Mechanics()
        self.regions:dict[tuple[int,int],Region]={}
        self.geometry:dict[str,VoxelSolid]={}
        # Mutually exclusive mass/elasticity owners, with no collision proxy yet.
        self.deformables:dict[str,DynamicTetSolid]={}
        self.deformable_origins:dict[str,np.ndarray]={}
        self.deformable_materials:dict[str,str|None]={}   # catalog contact material (native contact)
        self.surface_wear={} # fine 2.5D surface patches keyed by object id
        self.mixture:dict[str,Mixture]={}
        self.debris:dict[str,dict]={} # aggregated solid parcels, conserve detached mass/momentum
        self.animals:dict[str,Animal]={}
        self.acoustics=Acoustics()
        self.region_events:list[dict]=[]
        self.log:list[dict]=[]
        self.model_version=3
        self.regional_flux=RegionalFluxLedger()
        self._topology_guards=[]  # runtime-only, never serialized
        self._geometry_edit_guards=[]  # external live biomass/geometry owners
        self._native_runtime=None  # opt-in authoritative engine, never serialized
        self.terrain:TerrainHeightfield|None=None  # optional global lazy C1 terrain
        engine=os.environ.get('SYSTEMA_MECHANICS','chrono') if mechanics is None else mechanics
        if engine not in ('cpu','chrono'):
            raise ValueError("mechanics must be 'cpu' or 'chrono' (SYSTEMA_MECHANICS)")
        if engine=='chrono':
            self.use_native_mechanics('chrono')

    def use_native_mechanics(self, backend='chrono', *, factory=None):
        """Explicitly select an authoritative mechanics engine.

        The Chrono adapter supports spheres, bounded voxel compound boxes and
        an explicit finite collision-tile approximation for active terrain.
        It does not implement unrestricted triangle meshes or CCD.
        Pass a factory only for a backend implementing the explicit runtime
        contract; unsupported geometry fails before any native step.
        """
        if backend == 'cpu':
            self._native_runtime=None
            return
        if backend != 'chrono':
            raise ValueError('supported mechanics backends: cpu, chrono')
        if self.deformables:
            self._check_deformable_ownership()
            missing=[k for k,m in self.deformable_materials.items() if m is None]
            if missing:
                raise ValueError('native deformable contact needs a catalog material; pass material= to '
                                 'add_deformable for: '+', '.join(sorted(missing)))
        from systema.k_mechanics.native_runtime import NativeMechanicsRuntime
        self._native_runtime=NativeMechanicsRuntime(self, factory=factory)

    def adopt_native_runtime(self, runtime):
        """Share another World's default Chrono runtime with this clone (transactions).

        The runtime rebuilds whenever the World it steps differs from its last state, so a
        clone with identical state continues the engine (sleeping, contact history) and the
        original rebuilds if it is stepped again.
        """
        if not getattr(runtime,'_default_chrono',False):
            raise RuntimeError('only the default Chrono runtime can be shared')
        self._native_runtime=runtime

    def enable_terrain(self, *, cell_m=32., amplitude_m=4., base_height_m=0.):
        """Opt into one continuous terrain for mechanics, water, and regions."""
        self.terrain=TerrainHeightfield(self.seed,cell_m,amplitude_m,base_height_m)
        self.mechanics.terrain_sampler=self.terrain.sample
        for (x,y),region in self.regions.items():
            region.terrain_mean=self.terrain.height((x+.5)*REGION_SIZE,(y+.5)*REGION_SIZE)
        return self.terrain

    def disable_terrain(self):
        if (self.terrain is not None and
            (self.terrain.sediment_layer is not None or self.terrain.snowpack is not None)):
            raise RuntimeError('cannot drop terrain while sediment/snow owns its surface')
        self.terrain=None
        self.mechanics.terrain_sampler=None

    def surface_at(self,x,y):
        if self.terrain is None:
            from systema.w_world.terrain import TerrainSample
            return TerrainSample(float(self.mechanics.ground_z),(0.,0.,1.),0.,
                                 self.mechanics.ground_material)
        return self.terrain.sample(x,y)

    def native_contact_observations(self):
        """Last Chrono substep observations, never CPU impulse events.

        Transient diagnostics are not serialized; callers must not treat
        ``reaction_local`` as a measured impact impulse.
        """
        if self._native_runtime is None:
            return ()
        return tuple(self._native_runtime.last_contact_observations)

    def _check_deformable_ownership(self):
        overlap=(set(self.deformables) & (set(self.mechanics.bodies) |
                 set(self.geometry) | set(self.mixture) | set(self.debris)))
        if overlap:
            raise RuntimeError('deformable and rigid/material owners overlap: ' +
                               ', '.join(sorted(overlap)))
        if set(self.deformables)!=set(self.deformable_origins) or set(self.deformables)!=set(self.deformable_materials):
            raise RuntimeError('deformable local-to-world frame registry is inconsistent')
        for key, origin in self.deformable_origins.items():
            if not isinstance(origin,np.ndarray) or origin.shape!=(3,) or not np.isfinite(origin).all():
                raise RuntimeError('invalid deformable world frame: '+key)

    def add_deformable(self, entity, solid:DynamicTetSolid, origin_world_xyz, material=None):
        """Register a *sole* deformable mass owner at a fixed world-space origin.

        No rigid body, voxel collider, World force coupling or sensor proxy is
        synthesized. The deformable's own nodal frame is translated by origin.
        `material` (catalog name) sets its contact friction/restitution under Chrono.
        """
        if not isinstance(entity,str) or not entity:
            raise ValueError('deformable id must be a nonempty string')
        if not isinstance(solid,DynamicTetSolid):
            raise TypeError('deformable must be a DynamicTetSolid')
        self._check_deformable_ownership()
        if any(other is solid for other in self.deformables.values()):
            raise ValueError('same deformable solver cannot own mass in two world entities')
        if (entity in self.deformables or entity in self.mechanics.bodies or
                entity in self.geometry or entity in self.mixture or
                entity in self.debris or entity in self.animals):
            raise ValueError('deformable id is already owned in the world')
        origin=np.asarray(origin_world_xyz,dtype=float)
        if origin.shape!=(3,) or not np.isfinite(origin).all():
            raise ValueError('deformable origin must be a finite XYZ position in metres')
        self.chunk_of(origin)
        solid._check_state()
        if material is not None:
            from systema.m_matter.materials import get_material
            get_material(material)
        if self._native_runtime is not None and material is None:
            raise ValueError('native deformable contact needs a catalog material')
        self.deformables[entity]=solid
        self.deformable_origins[entity]=origin.copy()
        self.deformable_materials[entity]=material
        return solid

    def apply_paired_deformable_impulse(self, rigid_id, deformable_id,
                                        contact_world_m, impulse_on_deformable_n_s,
                                        *, deformed_surface=False,
                                        expected_geometry_revision=None):
        """Apply a supplied equal/opposite point impulse to two distinct owners.

        This is an explicit external coupling primitive, NOT collision detection,
        contact resolution, or a claim of physical contact. The rigid owner receives both linear and angular impulse using its world
        inertia tensor. The deformable
        point must lie on its reference surface, as required by its solver.
        """
        self._check_deformable_ownership()
        if self._native_runtime is not None:
            raise RuntimeError('paired deformable impulse requires CPU mechanics')
        if rigid_id not in self.mechanics.bodies or deformable_id not in self.deformables:
            raise KeyError('paired impulse requires existing rigid and deformable owners')
        rigid=self.mechanics.bodies[rigid_id]
        solid=self.deformables[deformable_id]
        point=np.asarray(contact_world_m,dtype=float)
        impulse=np.asarray(impulse_on_deformable_n_s,dtype=float)
        if (point.shape!=(3,) or impulse.shape!=(3,) or
                not np.isfinite(point).all() or not np.isfinite(impulse).all()):
            raise ValueError('contact point and impulse must be finite XYZ vectors')
        if rigid.static:
            raise ValueError('paired impulse requires a dynamic rigid momentum owner')
        if expected_geometry_revision is not None:
            if (isinstance(expected_geometry_revision, (bool, np.bool_)) or
                not isinstance(expected_geometry_revision, (int, np.integer)) or
                expected_geometry_revision != solid.geometry_revision):
                raise RuntimeError('stale deformable geometry revision')
        arm=point-rigid.position
        new_velocity=rigid.velocity-impulse/rigid.mass
        new_angular=rigid.angular_velocity-rigid.inv_inertia_world@np.cross(arm,impulse)
        if not np.isfinite(new_velocity).all() or not np.isfinite(new_angular).all():
            raise ValueError('rigid impulse would overflow velocity')
        local_point=point-self.deformable_origins[deformable_id]
        # Compute FEM changes on an isolated candidate; reject invalid surface
        # points or overflowing energy before touching either physical owner.
        trial=solid._candidate()
        result=trial.apply_surface_impulse(local_point,impulse, deformed_surface=deformed_surface)
        inertia=rigid.inertia_world
        before=(.5*rigid.mass*float(np.dot(rigid.velocity,rigid.velocity))+
                .5*float(rigid.angular_velocity@inertia@rigid.angular_velocity))
        after=(.5*rigid.mass*float(np.dot(new_velocity,new_velocity))+
               .5*float(new_angular@inertia@new_angular))
        rigid_work=after-before
        if not math.isfinite(rigid_work):
            raise ValueError('rigid impulse would overflow energy')
        rigid.velocity[:]=new_velocity
        rigid.angular_velocity[:]=new_angular
        solid._commit(trial)
        return {'rigid_kinetic_delta_j':rigid_work,
                'deformable_kinetic_delta_j':result['impulse_work_j'],
                'unresolved_contact_energy_delta_j':rigid_work+result['impulse_work_j'],
                'support_impulse_n_s':result['support_impulse_n_s']}

    def deformable_geometry_revision(self, entity):
        """Revision token for consumers of live deformable world vertices."""
        self._check_deformable_ownership()
        return self.deformables[entity].geometry_revision

    def deformable_world_vertices(self, entity):
        """Current world positions for diagnostics only; NOT collision geometry."""
        self._check_deformable_ownership()
        return (self.deformable_origins[entity] +
                self.deformables[entity].node_position_local_m)

    def deformable_surface(self, entity):
        """World-frame boundary triangles of the current geometry revision.

        This is the geometry sensors render. Automatic deformable contact
        does not exist yet; paired impulses check the same revision token.
        """
        self._check_deformable_ownership()
        return self.deformables[entity].surface().translated(self.deformable_origins[entity])

    def deformable_surfaces(self):
        return [self.deformable_surface(name) for name in sorted(self.deformables)]

    def step_mechanics(self, dt, substeps=1, *, ballistic_ccd=False):
        """Advance rigid mechanics and independent deformables without double ownership.

        Deformable steps are prepared on isolated candidates and committed only
        after the existing rigid solver succeeds. No cross-body contact exchange.
        """
        if self.deformables and self._native_runtime is None:
            self._check_deformable_ownership()
            if ballistic_ccd:
                raise RuntimeError('coupled deformable/CCD contact is not implemented')
            if (isinstance(dt,(bool,np.bool_)) or not math.isfinite(float(dt)) or dt<=0 or
                    isinstance(substeps,(bool,np.bool_)) or
                    not isinstance(substeps,(int,np.integer)) or substeps<1):
                raise ValueError('invalid deformable/rigid integration time or substep count')
            minimum_dt=min(s.max_dt_s for s in self.deformables.values())
            steps=max(int(substeps),math.ceil(dt/minimum_dt))
            if steps>50000:
                raise ValueError('deformable explicit stability requires excessive microsteps')
            h=dt/steps
            candidates={}
            for entity in sorted(self.deformables):
                trial=self.deformables[entity]._candidate()
                for _ in range(steps):
                    trial.step(h)
                candidates[entity]=trial
            # The CPU solver may mutate rigid owners and ledgers before raising.
            # Restore the prior state without replacing externally held body objects.
            mechanics=self.mechanics
            body_refs=dict(mechanics.bodies)
            snapshot={key: copy.deepcopy(value) for key,value in mechanics.__dict__.items()
                      if key not in ('terrain_sampler','voxel_shapes')}
            try:
                contacts=mechanics.step(dt,substeps=substeps)
            except Exception:
                for key in list(mechanics.__dict__):
                    if key not in ('terrain_sampler','voxel_shapes') and key not in snapshot:
                        del mechanics.__dict__[key]
                for key,value in snapshot.items():
                    if key!='bodies':
                        mechanics.__dict__[key]=value
                mechanics.bodies=body_refs
                for key,owner in body_refs.items():
                    owner.__dict__.clear()
                    owner.__dict__.update(snapshot['bodies'][key].__dict__)
                raise
            # Commit in place: external references to the registered *owner*
            # remain valid after an otherwise independent, successful step.
            for entity, trial in candidates.items():
                self.deformables[entity]._commit(trial)
            return contacts
        if ballistic_ccd:
            if self._native_runtime is not None:
                raise RuntimeError('ballistic CCD path requires CPU mechanics')
            return self.mechanics.step_ballistic_ccd(dt)
        if self._native_runtime is None:
            return self.mechanics.step(dt, substeps=substeps)
        return self._native_runtime.step(self, dt, substeps=substeps)

    @property
    def mechanics_backend(self):
        return 'cpu' if self._native_runtime is None else 'chrono'

    def attach_grasp(self, actor_id, target_id, *, actor_anchor_local,
                     target_anchor_local, id=None, stiffness_n_m=600.,
                     damping_n_s_m=45., maximum_force_n=1200.,
                     release_force_n=1800., release_gap_m=.30,
                     initial_gap_m=.06):
        """Make a finite force-pair spring between *nearby physical surfaces*.

        An actor cannot pick up a distant object: BOTH anchors must touch
        their own occupied-body boundary and be within a bounded gap.
        CPU mechanics and the Chrono backend integrate the same law (NUMERICS K2-grasp).
        """
        from systema.k_mechanics.mechanics import GraspConstraint
        from systema.k_mechanics.voxel_contacts import exposed_voxel_surface_point,rotation_matrix
        import math
        if actor_id not in self.mechanics.bodies or target_id not in self.mechanics.bodies:
            raise ValueError('grasp body identity is unknown')
        actor=self.mechanics.bodies[actor_id]
        target=self.mechanics.bodies[target_id]
        if actor.static:
            raise ValueError('grasping actor must be dynamically simulated')
        grasp=GraspConstraint(id or ('grasp:'+actor_id),actor_id,target_id,
                              actor_anchor_local,target_anchor_local,
                              stiffness_n_m,damping_n_s_m,maximum_force_n,
                              release_force_n,release_gap_m)
        def check_anchor(body,point):
            if body.id in self.geometry:
                return exposed_voxel_surface_point(self.geometry[body.id],point)
            return abs(np.linalg.norm(point)-body.radius)<=max(1e-7,.02*body.radius)
        if not check_anchor(actor,grasp.anchor_a_local):
            raise ValueError('actor grasp anchor is not on its physical body surface')
        if not check_anchor(target,grasp.anchor_b_local):
            raise ValueError('target grasp anchor is not on its physical body surface')
        gap=float(np.linalg.norm(actor.position+
                rotation_matrix(actor.orientation)@grasp.anchor_a_local-
                target.position-
                rotation_matrix(target.orientation)@grasp.anchor_b_local))
        if not math.isfinite(float(initial_gap_m)) or not 0<=initial_gap_m<=.2:
            raise ValueError('initial grasp tolerance out of range')
        if gap>initial_gap_m:
            raise ValueError('grasp requires real proximity between surface anchors')
        return self.mechanics.add_grasp(grasp)

    def release_grasp(self, grasp_id):
        return self.mechanics.release_grasp(grasp_id)

    def register_topology_guard(self,callback):
        """Prevent unsafe parent deletion while external state owners exist."""
        self._topology_guards.append(callback)

    def register_geometry_edit_guard(self,callback):
        """Register runtime veto for uncoordinated voxel/surface edits."""
        self._geometry_edit_guards.append(callback)

    def _check_geometry_edit(self,entity):
        if any(g.a==entity or g.b==entity for g in self.mechanics.grasps):
            raise RuntimeError('release the attached grasp before changing object topology')
        for callback in self._geometry_edit_guards:
            callback(entity)

    def _check_topology_change(self,entity):
        if any(g.a==entity or g.b==entity for g in self.mechanics.grasps):
            raise RuntimeError('release the attached grasp before splitting object topology')
        for guard in self._topology_guards:
            guard(entity)
    def chunk_of(self,position):
        x,y=position[:2]
        i=math.floor(float(x)/REGION_SIZE)
        j=math.floor(float(y)/REGION_SIZE)
        if not 0<=i<WORLD_CHUNKS or not 0<=j<WORLD_CHUNKS:raise ValueError('position outside world')
        return i,j
    def get_region(self,x:int,y:int):
        if not 0<=x<WORLD_CHUNKS or not 0<=y<WORLD_CHUNKS:raise ValueError('region outside world')
        key=(x,y)
        if key not in self.regions:
            # Deterministic regional attributes: no global grid allocation
            r=Region(x,y,self.seed)
            r.terrain_mean=(self.terrain.height((x+.5)*REGION_SIZE,(y+.5)*REGION_SIZE)
                            if self.terrain is not None else 3.*np.sin(x*.13)*np.cos(y*.19))
            r.ecology.vegetation_kg*=.7+.6*stable_uniform(self.seed,x,y,'vegetation')
            self.regions[key]=r
        r=self.regions[key]
        self.regional_flux.catch_up(int(self.time//DAY))
        events=[e for e in self.region_events if e['x']==x and e['y']==y]
        r.catch_up(int(self.time//DAY),events)
        return r
    def record_region_event(self,x,y,kind,day=None,**data):
        day=int(self.time//DAY) if day is None else int(day)
        if day<int(self.time//DAY):raise ValueError('cannot schedule events in elapsed days')
        e={'x':x,'y':y,'kind':kind,'day':day,**data}
        self.region_events.append(e)
        self.log.append(dict(type='region_event',time=self.time,event=e))
        return e
    def seed_region_resource(self,region,resource,quantity):
        """Register conserved regional initial conditions at world creation."""
        if self.time!=0:raise ValueError('cannot seed region after world clock advances')
        self.regional_flux.seed(region,resource,quantity)

    def schedule_region_diffusion(self, *, resource, volumes_m3, diffusivity_m2_s,
                                  interface_area_m2, center_spacing_m, duration_s):
        """Atomically plan physical passive diffusion on the current World day.

        The referenced regional ledger is retained across successful commits;
        pending transfers from earlier days are applied to a copy before new
        fluxes are calculated. No world or ledger state is altered on failure.
        Inventories here are intentionally separate from ecological stores.
        """
        from systema.w_world.region_transport import schedule_passive_diffusion
        day=int(self.time//DAY)
        candidate=RegionalFluxLedger.from_dict(self.regional_flux.to_dict())
        candidate.catch_up(day)
        planned=schedule_passive_diffusion(
            candidate,resource=resource,volumes_m3=volumes_m3,
            diffusivity_m2_s=diffusivity_m2_s,
            interface_area_m2=interface_area_m2,
            center_spacing_m=center_spacing_m,duration_s=duration_s)
        self.regional_flux.balances=candidate.balances
        self.regional_flux.pending=candidate.pending
        self.regional_flux.current_day=candidate.current_day
        self.regional_flux.applied_ids=candidate.applied_ids
        return planned

    def schedule_region_transfer(self,source,target,resource,quantity,day,transfer_id):
        if day<int(self.time//DAY):raise ValueError('cannot schedule past regional transfer')
        return self.regional_flux.plan(source,target,resource,quantity,day,transfer_id)

    def schedule_disturbance(self,disturbance):
        """Pre-register regional impacts and time of arrival, without chunk loads.

        Exactly the same planned event history is available even if the observer
        never visits a source region.  Changes to the already elapsed past are
        disallowed.  Use an event model with a new ID for different physics.
        """
        from systema.w_world.disturbances import radial_events
        planned=radial_events(disturbance,REGION_SIZE,WORLD_CHUNKS)
        if planned and planned[0]['day']<int(self.time//DAY):
            raise ValueError('disturbance would rewrite elapsed history')
        for e in planned:
            self.region_events.append(e)
        self.log.append(dict(type='disturbance',time=self.time,origin=[disturbance.source_x,disturbance.source_y],
                             event_count=len(planned),kind=disturbance.kind))
        return len(planned)

    def refresh_body_geometry(self,entity):
        """Synchronize shape, COM, mass, inertia and collision radius atomically.

        The body's position is its COM; recentering a voxel solid preserves the
        world location of every retained cell and its rigid-body velocity field.
        Call after *every* nonempty geometric or condensed-mass revision.
        """
        b=self.mechanics.bodies[entity]
        solid=self.geometry[entity]
        if not solid.occupied or solid.mass<=0:
            raise ValueError('cannot refresh an empty/massless geometry')
        mass,local_com,_=solid.mass_properties()
        if np.linalg.norm(local_com)>1e-12:
            shift=rotation_matrix(b.orientation) @ local_com
            b.position+=shift
            b.velocity+=np.cross(b.angular_velocity,shift)
            solid.origin=solid.origin-local_com
        mass,local_com,inertia=solid.mass_properties()
        b.mass=mass
        b.inertia_local=inertia
        b.geometry_revision=solid.revision
        b.radius=max(float(np.linalg.norm(solid.positions(),axis=1).max()+np.sqrt(3)/2*solid.pitch),1e-9)
        self.mechanics.register_voxel(entity,solid)

    def add_body(self,b:Body,solid=None,mixture=None):
        if b.id in self.deformables:
            raise ValueError('a deformable already owns this body id; duplicate mass forbidden')
        self.chunk_of(b.position)
        self.mechanics.add(b)
        if solid is not None:
            if not solid.occupied or solid.mass<=0:
                self.mechanics.remove(b.id)
                raise ValueError('cannot add an empty solid')
            self.geometry[b.id]=solid
            self.refresh_body_geometry(b.id)
        if mixture is not None:self.mixture[b.id]=mixture
        return b
    def engrave(self,entity,local_center,radius,energy_j,tool_material,*,split_disconnected=False):
        """Energy-limited voxel wear, limited by hardness. Local coordinate contact."""
        from systema.m_matter.materials import get_material
        if split_disconnected:
            # Fail before mutating geometry if a coupled solver cannot safely
            # redistribute its external thermal/chemical state to children.
            self._check_topology_change(entity)
        self._check_geometry_edit(entity)
        solid=self.geometry[entity]
        b=self.mechanics.bodies[entity]
        original_mass=b.mass
        original_pos=b.position.copy()
        original_velocity=b.velocity.copy()
        original_omega=b.angular_velocity.copy()
        removed=solid.removed_volume_ball(
            local_center,radius,energy_j,get_material(tool_material).hardness,
            on_empty=(lambda: self._check_topology_change(entity)))
        removed_materials=dict(solid.last_removed_material_masses)
        if removed>0:
            if solid.mass<=0:
                self.mechanics.remove(entity)
                self.geometry.pop(entity)
                removed_linear_momentum=removed*original_velocity
            else:
                self.refresh_body_geometry(entity)
                # Detached material inherits the original rigid velocity
                # field. This makes total linear momentum conservative even
                # for rotating shapes whose COM shifts as they are carved.
                removed_com=original_pos-(b.mass/removed)*(b.position-original_pos)
                removed_velocity=original_velocity+np.cross(original_omega,removed_com-original_pos)
                removed_linear_momentum=removed*removed_velocity
            # Debris material provenance is preserved for heterogeneous solids;
            # its rigid-body velocity comes from the original local velocity field.
            for material,mass in removed_materials.items():
                if mass<=0:continue
                debris=self.debris.setdefault(material,{'mass_kg':0.,'momentum_kg_m_s':[0.,0.,0.]})
                debris['mass_kg']+=mass
                momentum=removed_linear_momentum*(mass/removed)
                debris['momentum_kg_m_s']=(np.asarray(debris['momentum_kg_m_s'])+momentum).tolist()
            self.log.append(dict(type='engrave',time=self.time,entity=entity,removed_mass=removed,
                                 materials_kg=removed_materials,energy_j=energy_j))
            if split_disconnected and entity in self.geometry:
                self.split_disconnected(entity)
        return removed
    def engrave_surface(self,entity,x_m,y_m,radius_m,work_j,tool_material):
        """Fine surface carving without globally refining entire 3D voxel object."""
        from systema.m_matter.surface import SurfaceWearField
        self._check_geometry_edit(entity)
        if entity not in self.mechanics.bodies:raise ValueError('unknown physical object')
        b=self.mechanics.bodies[entity]
        if entity not in self.surface_wear:
            self.surface_wear[entity]=SurfaceWearField(b.material)
        layer=self.surface_wear[entity]
        removed=layer.scratch(x_m,y_m,radius_m,work_j,tool_material)
        if removed>0:
            self.debris.setdefault(b.material,{'mass_kg':0.,'momentum_kg_m_s':[0.,0.,0.]})['mass_kg']+=removed
            if entity in self.geometry:
                # The 2.5D wear surface does not reconstruct the voxel boundary;
                # it *does* share its bulk mass ledger and inertia approximation.
                solid=self.geometry[entity]
                solid.edit(effective_mass_kg=max(1e-6,solid.mass-removed))
                self.refresh_body_geometry(entity)
            else:
                b.mass=max(1e-6,b.mass-removed)
            self.log.append(dict(type='surface_wear',entity=entity,time=self.time,removed_mass=removed,work_j=work_j))
        return removed
    def _spawn_components(self,entity,parts,event_type,work_j=None):
        """Replace one rigid object with separated shapes at its current COM frame.

        Original mass and linear momentum are partitioned according to each
        child's actual material density; child COM velocities inherit the
        parent rigid velocity field. Existing joints and unreconstructable
        surface wear are removed, not silently duplicated onto children.
        """
        self._check_topology_change(entity)
        b=self.mechanics.bodies[entity]
        before_mass=b.mass
        before_momentum=b.mass*b.velocity.copy()
        total_mass=sum(part.mass for part in parts)
        if not np.isclose(before_mass,total_mass,atol=1e-10,rtol=1e-10):
            raise ValueError('fragment mass does not equal parent mass')
        if len(parts)<2:
            return []
        self.mechanics.remove(entity)
        self.geometry.pop(entity)
        parcel=self.mixture.pop(entity,None)
        patch=self.surface_wear.pop(entity,None)
        if patch is not None:
            self.log.append(dict(type='surface_patch_invalidated',entity=entity,revision=patch.revision))
        rotation=rotation_matrix(b.orientation)
        out=[]
        for i,part in enumerate(parts):
            bid=f'{entity}_fragment_{i}_{len(self.log)}'
            while bid in self.mechanics.bodies:
                bid+='_'
            mass,center,_=part.mass_properties()
            part.origin=part.origin-center
            offset=rotation@center
            position=b.position+offset
            nb=Body(id=bid,position=position,
                    velocity=b.velocity+np.cross(b.angular_velocity,offset),
                    angular_velocity=b.angular_velocity.copy(),orientation=b.orientation.copy(),
                    radius=max(part.pitch,float(np.linalg.norm(part.positions(),axis=1).max()+.866*part.pitch)),
                    mass=mass,material=b.material,static=b.static,temperature=b.temperature,
                    charge=b.charge*mass/total_mass)
            self.mechanics.add(nb)
            self.geometry[bid]=part
            self.refresh_body_geometry(bid)
            out.append(bid)
            if parcel is not None:
                ratio=mass/total_mass
                self.mixture[bid]=Mixture({key:value*ratio for key,value in parcel.moles.items()},parcel.energy_j*ratio)
        after_momentum=sum((self.mechanics.bodies[key].mass*self.mechanics.bodies[key].velocity
                            for key in out),start=v3())
        if not np.allclose(before_momentum,after_momentum,rtol=1e-9,atol=1e-9):
            raise AssertionError('fragment linear momentum must be conserved')
        self.log.append(dict(type=event_type,time=self.time,parent=entity,children=out,
                             work_j=work_j,materials_kg={name:sum(p.mass_by_material().get(name,0.) for p in parts)
                                                                for name in sorted(set().union(*(p.mass_by_material() for p in parts))) }))
        return out

    def split_disconnected(self,entity):
        """Turn disconnected components into independent bodies immediately.

        Must be called at an explicit synchronization point; coupling owners
        keyed to the old body ID (thermal nodes/reactors) need reassignment by
        their higher-level coordinator before they are stepped again.
        """
        self._check_topology_change(entity)
        solid=self.geometry[entity]
        parts=solid.connected_components()
        if len(parts)<2:
            return []
        self.refresh_body_geometry(entity)
        return self._spawn_components(entity,parts,'topology_split')

    def fracture(self,entity,point,normal,work_j):
        """Plane-cut proxy; children share the canonical topology split path."""
        self._check_topology_change(entity)
        original=self.geometry[entity]
        parts=original.slice_plane(point,normal,work_j)
        if not parts:return []
        return self._spawn_components(entity,parts,'fracture',work_j)

    def emit(self,source,frequency_hz,amplitude_pa_m,duration_s):
        self.acoustics.emit(Sound(np.array(source),self.time,frequency_hz,amplitude_pa_m,duration_s))
    def advance(self,seconds:float,physics_step=1/120,fast_background=False):
        """Advance by a finite interval without corrupting the persistent clock."""
        if isinstance(seconds,(bool,np.bool_)) or isinstance(physics_step,(bool,np.bool_)):
            raise ValueError('time and physics_step must be finite physical durations')
        try:
            seconds=float(seconds)
            physics_step=float(physics_step)
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError('time and physics_step must be finite physical durations') from exc
        if not math.isfinite(seconds) or seconds<0:
            raise ValueError('cannot advance by a negative or nonfinite duration')
        if not math.isfinite(physics_step) or physics_step<=0:
            raise ValueError('physics_step must be positive and finite')
        if not math.isfinite(self.time) or self.time<0 or not math.isfinite(self.time+seconds):
            raise ValueError('world clock would become invalid or overflow')
        if fast_background and (self.mechanics.bodies or self.deformables):
            raise ValueError('fast background would freeze active rigid/deformable bodies')
        if (not self.mechanics.bodies and not self.deformables) or fast_background:
            self.time+=seconds;return
        # Make no hidden fast-forward approximation when physics bodies exist.
        if seconds/physics_step>2_000_000:
            raise ValueError('too many active physics steps; run in epochs, use background-only world, or HPC')
        total=int(np.ceil(seconds/physics_step))
        h=seconds/max(1,total)
        begin_s=self.time
        def region_or_none(body):
            try:
                return self.chunk_of(body.position)
            except (ValueError,OverflowError):
                # Escaping the logical World domain has a separate boundary
                # policy; do not invent a valid destination outside it.
                return None
        previous={name:region_or_none(body)
                  for name,body in self.mechanics.bodies.items()}
        previous_xy={name:tuple(float(v) for v in body.position[:2])
                     for name,body in self.mechanics.bodies.items()}
        crossings=[]
        for substep in range(total):
            self.step_mechanics(h)
            # Sorted IDs make the event journal invariant to registration
            # order, while the physics integrator controls actual movement.
            for name in sorted(self.mechanics.bodies):
                body=self.mechanics.bodies[name]
                current=region_or_none(body)
                prior=previous.get(name)
                endpoint=tuple(float(v) for v in body.position[:2])
                if current is not None and prior is not None and prior!=current:
                    for origin,destination,fraction in trace_region_chord(
                            previous_xy[name],endpoint,prior,current):
                        crossings.append(dict(
                            type='body_region_transition',body_id=name,
                            from_region=list(origin),to_region=list(destination),
                            # The observed endpoints are authoritative.
                            # Intermediate intersections are chord estimates;
                            # do not pretend to measure contact-driven paths.
                            estimated_chord_fraction=fraction,
                            spatial_precision='endpoint_straight_chord_estimate',
                            observed_interval_start_s=begin_s+substep*h,
                            observed_interval_end_s=begin_s+(substep+1)*h,
                            time_precision='physics_substep_bracket'))
                elif (current is None) != (prior is None):
                    # The physical body can leave/re-enter the defined 8.2 km
                    # logical map. Do not silently discard the transition or
                    # invent a valid destination outside the World.
                    crossings.append(dict(
                        type='body_world_boundary_transition',body_id=name,
                        boundary_kind='exit' if current is None else 'entry',
                        from_region=None if prior is None else list(prior),
                        to_region=None if current is None else list(current),
                        observed_interval_start_s=begin_s+substep*h,
                        observed_interval_end_s=begin_s+(substep+1)*h,
                        time_precision='physics_substep_bracket',
                        spatial_precision='endpoint_only_unresolved_boundary'))
                previous[name]=current
                previous_xy[name]=endpoint
        self.time+=seconds
        # Journal only after the complete integration returns successfully.
        # Independent callers of World.advance still need their own CPU
        # candidate/rollback wrapper for failures within mechanics.
        self.log.extend(crossings)
        self.acoustics.gc(self.time)
    def advance_calendar(self,days:int):
        """Advance whole calendar days; never permit a backwards/nonfinite clock."""
        if isinstance(days,(bool,np.bool_)):
            raise ValueError('calendar days must be a nonnegative finite integer')
        try:
            n=float(days)
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError('calendar days must be a nonnegative finite integer') from exc
        if not math.isfinite(n) or n<0 or not n.is_integer():
            raise ValueError('calendar days must be a nonnegative finite integer')
        delta=n*DAY
        if not math.isfinite(self.time) or self.time<0 or not math.isfinite(delta) or not math.isfinite(self.time+delta):
            raise ValueError('world calendar would become invalid or overflow')
        if self.mechanics.bodies or self.deformables:
            raise ValueError('active rigid/deformable bodies require explicit physics steps')
        self.time+=delta
    def canonical_state_digest(self):
        """Identity-normalized, diagnostic-only state digest (not replay hash)."""
        from systema.w_world.state_digest import canonical_world_state_digest
        return canonical_world_state_digest(self.to_dict())

    def to_dict(self):
        self._check_deformable_ownership()
        data=dict(version=self.model_version,seed=self.seed,time=self.time,
                    # A custom (test) backend cannot be rebuilt from a snapshot: it restores on the CPU.
                    mechanics_engine=('chrono' if getattr(self._native_runtime,'_default_chrono',False) else 'cpu'),
                    terrain=None if self.terrain is None else self.terrain.to_dict(),
                    mechanics=self.mechanics.to_dict(),
                    regions=[r.to_dict() for r in self.regions.values()],
                    geometry={k:v.to_dict() for k,v in self.geometry.items()},
                    surface_wear={k:v.to_dict() for k,v in self.surface_wear.items()},
                    mixture={k:dict(moles=copy.deepcopy(v.moles),energy_j=v.energy_j) for k,v in self.mixture.items()},
                    animals={k:v.to_dict() for k,v in self.animals.items()},debris=copy.deepcopy(self.debris),
                    region_events=copy.deepcopy(self.region_events),log=copy.deepcopy(self.log),
                    regional_flux=self.regional_flux.to_dict(),
                    acoustics=[dict(source=e.source.tolist(),emit_time=e.emit_time,frequency_hz=e.frequency_hz,amplitude_pa_m=e.amplitude_pa_m,duration_s=e.duration_s) for e in self.acoustics.events])
        if self.deformables:
            data['deformables']={name:dict(
                origin_world_xyz=self.deformable_origins[name].tolist(),
                material=self.deformable_materials[name],
                solid=self.deformables[name].to_dict())
                for name in sorted(self.deformables)}
        return data
    @classmethod
    def from_dict(cls,d):
        if d.get('version',1) not in (1,2,3):raise ValueError('unsupported model version')
        # Snapshots from before the engine field ran on the CPU (the native runtime was not saved).
        x=cls(d['seed'],mechanics=d.get('mechanics_engine','cpu'))
        x.time=d['time'];x.mechanics=Mechanics.from_dict(d['mechanics'])
        if d.get('terrain') is not None:
            x.terrain=TerrainHeightfield.from_dict(d['terrain'])
            if x.terrain.seed!=x.seed:
                raise ValueError('terrain seed and World seed disagree')
            x.mechanics.terrain_sampler=x.terrain.sample
        x.regions={(r['x'],r['y']):Region.from_dict(r) for r in d['regions']}
        x.geometry={k:VoxelSolid.from_dict(v) for k,v in d.get('geometry',{}).items()}
        for key in x.geometry:
            if key not in x.mechanics.bodies:
                raise ValueError('geometry references unknown body')
            x.refresh_body_geometry(key)
        from systema.m_matter.surface import SurfaceWearField
        x.surface_wear={k:SurfaceWearField.from_dict(v) for k,v in d.get('surface_wear',{}).items()}
        x.mixture={k:Mixture(**v) for k,v in d.get('mixture',{}).items()}
        x.animals={k:Animal.from_dict(v) for k,v in d.get('animals',{}).items()}
        # Copies are required: rejected adaptive trials must never append
        # ghost face events through shared mutable checkpoint references.
        x.region_events=copy.deepcopy(d.get('region_events',[]))
        x.log=copy.deepcopy(d.get('log',[]))
        x.debris=copy.deepcopy(d.get('debris',{}))
        x.regional_flux=RegionalFluxLedger.from_dict(d.get('regional_flux',{}))
        for name, info in d.get('deformables',{}).items():
            x.add_deformable(name,DynamicTetSolid.from_dict(info['solid']),
                             info['origin_world_xyz'],info.get('material'))
        for event in d.get('acoustics',[]):x.acoustics.emit(Sound(**event))
        return x
    def save(self,path):
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        temp=p.with_suffix(p.suffix+'.tmp')
        temp.write_text(json.dumps(self.to_dict(),separators=(',',':')),encoding='utf-8')
        temp.replace(p)
        return str(p)
    @classmethod
    def load(cls,path):return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))
