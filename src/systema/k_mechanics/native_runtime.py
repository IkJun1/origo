"""Opt-in authoritative native mechanics clock and topology handoff.

A native engine is the ONLY rigid integrator while enabled. Chrono
supports rigid spheres, material-aware voxel boxes, and compliant distance
springs; unsupported native features fail closed. External factories are for contract tests and future adapters.
Native runtime state is ephemeral: snapshots persist World body states and must
explicitly re-enable a compatible backend after restore.
"""
from __future__ import annotations

import math
import numpy as np
from systema.k_mechanics.engine_sync import GeometrySync
from systema.k_mechanics.engines import ChronoCompoundBodies, MissingBackend, deformable_bounds
from systema.units import positive
from systema.k_mechanics.native_contacts import NativeContactObservation
from systema.m_matter.materials import get_material
from systema.k_mechanics.mechanics import Contact
from systema.k_mechanics.voxel_contacts import rotation_matrix

GROUND_NAMES = ('', '__systema_ground__')


def _point_velocity(state, point):
    position, velocity, angular_velocity = state
    return velocity + np.cross(angular_velocity, point - position)


def _own_surface_local(world, key, surface_point):
    """Body-local contact point; on a voxel body, coordinates within 1e-6 m of a grid plane snap onto it.

    shortcut: Bullet places box contact points ~1e-7 m off the face; within 1e-6 m the point is moved
    onto the voxel face so FEM surface loads (1e-10 m) accept it. Revisit if a backend reports
    larger offsets, e.g. with collision margins on.
    """
    body = world.mechanics.bodies[key]
    local = rotation_matrix(body.orientation).T@(surface_point - body.position)
    solid = world.mechanics.voxel_shapes.get(key)
    if solid is not None:
        grid = (local - solid.origin)/solid.pitch
        plane = np.rint(grid)
        near = np.abs(grid - plane)*solid.pitch <= 1e-6    # every axis: an interior plane may be nearest
        local[near] = (solid.origin + plane*solid.pitch)[near]
    return local


def _hertz_modulus(material_a, material_b):
    a, b = get_material(material_a), get_material(material_b)
    return 1./((1 - a.poisson**2)/a.young + (1 - b.poisson**2)/b.young)


def contact_records(world, sums, start, dt, last_substep, elastic_before, sleeping=frozenset()):
    """CPU-meaning Contact records from per-call Chrono pair sums (NUMERICS K2-rec).

    ``start`` maps body id to (position, velocity, angular velocity) before the call.
    Dissipation is minus the contact work sum F.(u_b - u_a)h integrated by Chrono substep, minus
    the change of Hertz elastic energy (8/15)E*sqrt(R)d^2.5 held in overlaps at the call ends. SMC clamps an attractive normal force to zero, so elastic
    energy still held when the force vanishes or the pair separates is dissipated, not returned.
    The elastic estimate jitters as Bullet's contact manifold changes, so a negative balance is
    carried per pair and netted against later calls; what is left when the pair ends is a
    numerical gain. Tangential spring energy is not counted.
    Returns (records, {pair: (elastic J, carry J, point, normal, material_a, material_b)}).
    """
    bodies = world.mechanics.bodies
    records, elastic = world.mechanics.last_contacts, {}   # CPU returns this same list

    def book(key, on_a, impulse, point, normal, approach, material_a, material_b, loss, overlap):
        loss = max(loss, 0.)
        world.mechanics.contact_dissipation_j += loss
        contact = Contact(key[0], key[1], impulse, point, normal, approach, material_a, material_b,
                          dissipated_energy_j=loss, penetration_m=overlap)
        world.mechanics._record_contact(contact, on_a, dt, 0)   # one sample spans the whole call; appends
        return contact

    for name_a, name_b, v in sums:
        if name_a.startswith('deformable:') or name_b.startswith('deformable:'):
            # shortcut: FEA contacts stay as observations only (CPU never recorded them);
            # record them when a consumer needs deformable contact work.
            continue
        a = None if name_a in GROUND_NAMES else name_a
        b = None if name_b in GROUND_NAMES else name_b
        if a is None and b is None:
            continue
        weighted = v[14] > 0.
        on_b = v[0:3].copy()
        surface_a = v[4:7]/v[14] if weighted else v[15:18]/v[21]
        surface_b = v[23:26]/v[14] if weighted else v[26:29]/v[21]
        normal = v[7:10] if weighted else v[18:21]
        normal = normal/np.linalg.norm(normal)
        if a is None:              # CPU keeps the body as `a` and the ground normal pointing into it
            a, b, on_a, surface_a, surface_b = b, None, on_b, surface_b, surface_a
        else:
            on_a, normal = -on_b, (normal if b is not None else -normal)
        # CPU records a ground contact on the analytical ground surface; a pair midway between the
        # surfaces. Bullet's ground point sits ~1e-7 m off the slab (up to the 2 mm mesh error on
        # terrain), enough to pick the wrong heat-grid cell, so its height is put on the surface.
        if b is None:
            point = surface_b.copy()
            point[2] = world.surface_at(point[0], point[1]).height_m
        else:
            point = .5*(surface_a + surface_b)
        toward_b = normal if b is not None else -normal
        u0 = lambda key: np.zeros(3) if key is None else _point_velocity(start[key], point)
        approach = float((u0(b) - u0(a))@toward_b)
        work = float(v[22])
        material_a = world.mechanics.contact_material(bodies[a], point)
        material_b = (world.mechanics.contact_material(bodies[b], point) if b is not None
                      else world.surface_at(point[0], point[1]).material)
        stored = (8/15*_hertz_modulus(material_a, material_b)*float(v[10])
                  if int(v[12]) == last_substep else 0.)
        before, carry = elastic_before.get((a, b), (0., 0.))[:2]
        loss = -work - (stored - before) + carry
        elastic[(a, b)] = (stored, min(loss, 0.), point, normal, material_a, material_b)
        contact = book((a, b), on_a, float(v[3]), point, normal, approach, material_a, material_b,
                       loss, float(v[13]))
        # Each body's local point is on its own surface, as structure loads need (FEM boundary 1e-10 m).
        contact.point_a_local = _own_surface_local(world, a, surface_a)
        if b is not None:
            contact.point_b_local = _own_surface_local(world, b, surface_b)
    for key, held in elastic_before.items():
        if key in elastic:
            continue
        if key[0] in sleeping or key[1] in sleeping:
            elastic[key] = held      # a sleeping body is frozen with its overlap
        elif key[0] in bodies and (key[1] is None or key[1] in bodies):
            # Separated at a call boundary while still holding overlap energy (see above).
            stored, carry, point, normal, material_a, material_b = held
            if stored + carry < 0:
                world.mechanics.contact_numerical_gain_j += -(stored + carry)
            book(key, np.zeros(3), 0., point, normal, 0., material_a, material_b, stored + carry, 0.)
    return records, elastic


def _pose_fingerprint(world):
    poses={key: (tuple(b.position), tuple(b.velocity), tuple(b.orientation),
                 tuple(b.angular_velocity)) for key,b in world.mechanics.bodies.items()}
    for key,solid in world.deformables.items():
        # Any edit outside the native step (set_initial_state, paired impulse) forces a rebuild.
        poses['deformable:'+key]=(solid.geometry_revision,solid.steps,solid.displacement_m.tobytes(),
                                   solid.velocity_m_s.tobytes())
    return poses


def _environment_fingerprint(world):
    m = world.mechanics
    terrain = world.terrain
    # The analytical terrain by value, not identity: a transaction clone of the same terrain must not
    # rebuild the engine. Sediment and snow are followed by ground swaps, not by this fingerprint.
    terrain_key = (None if terrain is None else
                   (terrain.seed, terrain.cell_m, terrain.amplitude_m, terrain.base_height_m))
    return (tuple(m.gravity), float(m.ground_z), m.ground_material, terrain_key,
            tuple((j.a,j.b,float(j.length),float(j.stiffness),float(j.damping))
                  for j in m.joints),
            tuple(repr(g.to_dict()) for g in m.grasps),
            tuple((k,id(world.deformables[k]),tuple(world.deformable_origins[k]),world.deformable_materials[k])
                  for k in sorted(world.deformables)))


class NativeMechanicsRuntime:
    """Authoritative stepper with transactional rebuilding after shape changes.

    Factory receives the World and returns a backend providing ``step(dt,
    loads, substeps)`` and ``states()``. Every result must contain complete
    position, velocity, quaternion and angular velocity for every World body.
    A bad result is rejected *before* modifying any World body. A step returns
    CPU-meaning ``Contact`` records built from per-substep backend sums
    (``contact_records``); end-of-call ``NativeContactObservation`` snapshots
    are kept separately for observers.
    """
    def __init__(self, world, factory=None):
        self._default_chrono = factory is None
        self.factory = factory or (lambda w: ChronoCompoundBodies(
            w.mechanics.bodies.values(), gravity=w.mechanics.gravity,
            ground_z=w.mechanics.ground_z, geometry=w.geometry,
            joints=w.mechanics.joints, terrain=w.terrain, grasps=w.mechanics.grasps,
            ground_material=w.mechanics.ground_material,
            deformables={k: (s, w.deformable_origins[k], w.deformable_materials[k])
                         for k, s in w.deformables.items()}))
        self.backend = None
        self.sync = GeometrySync()
        self.last_pose = None
        self.last_environment = None
        self.rebuild_count = 0
        self.step_count = 0
        self.last_contact_observations = ()
        self._elastic = {}
        self._grasp_heat = {}
        self._world = None
        self.synchronize(world)

    def _check_capabilities(self, world, backend):
        if world.terrain is not None and not getattr(backend,'supports_terrain',False):
            raise MissingBackend('native backend does not implement terrain; refusing flat proxy')
        if world.geometry and not getattr(backend, 'supports_voxels', False):
            raise MissingBackend('native backend cannot register voxel geometry; refusing sphere proxy')
        if world.deformables and not getattr(backend, 'supports_deformables', False):
            raise MissingBackend('native backend cannot integrate World deformables')
        if world.mechanics.joints and not getattr(backend, 'supports_joints', False):
            raise MissingBackend('native backend does not implement World distance joints')
        if world.mechanics.grasps and not getattr(backend, 'supports_grasps', False):
            raise MissingBackend('native backend does not implement World grasps')
        if not callable(getattr(backend, 'step', None)) or not callable(getattr(backend, 'states', None)):
            raise TypeError('backend requires step(dt, loads, substeps) and states()')

    def _invalidate(self):
        self.backend = None
        self.sync = GeometrySync()
        self.last_pose = None
        self.last_environment = None
        self.last_contact_observations = ()

    def synchronize(self, world, *, horizon_s=0.):
        # Always verify capability, including when the scene is otherwise unchanged.
        environment = _environment_fingerprint(world)
        changed_pose = self.last_pose is not None and self.last_pose != _pose_fingerprint(world)
        changed_environment = self.last_environment is not None and self.last_environment != environment
        patch=getattr(self.backend,'terrain_patch',None)
        footprint=(*(b for b in world.mechanics.bodies.values() if not b.static),
                   *(deformable_bounds(s,world.deformable_origins[k]) for k,s in world.deformables.items()))
        patch_expired=patch is not None and any(not patch.contains_body(b,horizon_s) for b in footprint)
        changes = self.sync.prepare(world)
        movable = patch_expired and callable(getattr(self.backend, 'move_ground', None))
        if (self.backend is not None and not changes and not changed_pose and not changed_environment
                and (not patch_expired or movable)):
            self.sync.acknowledge(world)
            self._world = world
            if patch_expired:
                self.backend.move_ground(footprint)     # a body neared the patch edge: re-centre the ground
            refresh = getattr(self.backend, 'refresh_terrain', None)
            if refresh is not None and world.terrain is not None:
                # Sediment/snow move the surface without a topology change: swap only the ground.
                refresh(world.terrain, footprint)
            return False
        try:
            candidate = self.factory(world)
            self._check_capabilities(world, candidate)
            # A failed or stale registration must never advance the watermark.
            self.sync.acknowledge(world)
        except Exception:
            self.sync.cancel()
            raise
        if world is not self._world:
            # Contact and grasp memories describe the World last stepped; a rebuilt engine for
            # another World (a discarded transaction candidate) must not inherit them.
            self._elastic, self._grasp_heat = {}, {}
        self.backend = candidate
        self._world = world
        self.last_contact_observations = ()
        self.last_pose = _pose_fingerprint(world)
        self.last_environment = environment
        self.rebuild_count += 1
        return True

    def _grasp_ledgers(self, mechanics):
        """Book this call's damper heat and the elastic energy of grasps that broke (CPU meaning)."""
        mechanics.last_grasp_damping_j = {}
        mechanics.grasp_damping_processed = False
        laws = {gid: law for gid, (_, law) in getattr(self.backend, 'grasps', {}).items()}
        broken = []
        for grasp in mechanics.grasps:
            law = laws.get(grasp.id)
            if law is None:
                continue
            seen_law, seen = self._grasp_heat.get(grasp.id, (None, 0.))
            heat = law.heat_j - (seen if seen_law is law else 0.)
            self._grasp_heat[grasp.id] = (law, law.heat_j)
            mechanics.grasp_damping_heat_j += heat
            mechanics.last_grasp_damping_j[grasp.id] = heat
            if law.broken_length_m is not None:
                mechanics.grasp_unresolved_release_energy_j += .5*grasp.stiffness_n_m*law.broken_length_m**2
                broken.append(grasp.id)
        if broken:
            mechanics.grasps = [g for g in mechanics.grasps if g.id not in broken]

    def step(self, world, dt, substeps=1):
        positive(dt, 'dt')
        if (isinstance(substeps, (bool, np.bool_)) or
                not isinstance(substeps, (int, np.integer)) or substeps < 1):
            raise ValueError('substeps must be a positive integer')
        for key, solid in world.mechanics.voxel_shapes.items():
            solid.require_current(world.mechanics.bodies[key])
        self.synchronize(world,horizon_s=dt)
        mechanics = world.mechanics
        loads = {key: (b.force.copy(), b.torque.copy()) for key,b in mechanics.bodies.items()}
        start = {key: (b.position.copy(), b.velocity.copy(), b.angular_velocity.copy())
                 for key,b in mechanics.bodies.items()}
        energy_before = mechanics._accounted_energy_j()
        try:
            self.backend.step(dt, loads=loads, substeps=int(substeps))
            raw = self.backend.states()
            observations=tuple(getattr(self.backend,'contact_observations',()))
            if observations and not getattr(self.backend,'contact_reporting_available',False):
                raise ValueError('backend returned unadvertised contact observations')
            for sample in observations:
                if not isinstance(sample,NativeContactObservation):
                    raise ValueError('native contact must be a validated observation')
                known=world.mechanics.bodies.keys()|world.deformables.keys()
                if (sample.body_a is not None and sample.body_a not in known or
                    sample.body_b is not None and sample.body_b not in known):
                    raise ValueError('native contact references missing World body')
            if set(raw) != set(world.mechanics.bodies):
                raise ValueError('native body IDs differ from authoritative World IDs')
            pending = {}
            for key, state in raw.items():
                fields = {}
                for name,size in [('position',3),('velocity',3),('orientation',4),('angular_velocity',3)]:
                    array=np.asarray(state[name], dtype=float)
                    if array.shape != (size,) or not np.all(np.isfinite(array)):
                        raise ValueError(f'native invalid {name} for {key}')
                    fields[name]=array.copy()
                norm=float(np.linalg.norm(fields['orientation']))
                if not math.isfinite(norm) or norm < 1e-8:
                    raise ValueError(f'native invalid orientation norm for {key}')
                fields['orientation'] /= norm
                pending[key]=fields
            deformable_states=(self.backend.deformable_states() if world.deformables else {})
            if set(deformable_states)!=set(world.deformables):
                raise ValueError('native deformable IDs differ from authoritative World deformables')
            candidates={key: world.deformables[key].native_candidate(u, v, dt, a)
                        for key,(u,v,a) in deformable_states.items()}
            # Stage validation fully before applying a single native state.
            for key, candidate in candidates.items():
                world.deformables[key]._commit(candidate)
            for key, fields in pending.items():
                body=world.mechanics.bodies[key]
                for name, value in fields.items():
                    setattr(body,name,value)
                body.force[:]=0
                body.torque[:]=0
            for key, body in mechanics.bodies.items():
                if body.static:
                    continue
                travel = body.position - start[key][0]
                force, torque = loads[key]
                mechanics.external_load_work_j += float(
                    force@travel + torque@(start[key][2] + body.angular_velocity)*(.5*dt))
                mechanics.gravity_work_j += float(body.mass*(mechanics.gravity@travel))
            self._grasp_ledgers(mechanics)
            mechanics.last_contacts = []
            records, self._elastic = contact_records(
                world, getattr(self.backend, 'contact_sums', ()), start, dt,
                getattr(self.backend, 'last_substeps', 1) - 1, self._elastic,
                getattr(self.backend, 'sleeping', frozenset()))
            mechanics.last_step_diagnostics = dict(
                max_penetration_m=max((c.penetration_m for c in records), default=0.),
                energy_gain_j=mechanics._accounted_energy_j() - energy_before)
            self.last_contact_observations=observations
            self.last_pose=_pose_fingerprint(world)
            self.step_count += 1
            return records
        except Exception:
            # Native state may have advanced; never reuse it after an error.
            self._invalidate()
            raise
