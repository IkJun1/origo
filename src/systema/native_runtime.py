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
from .engine_sync import GeometrySync
from .engines import ChronoCompoundBodies, MissingBackend, deformable_bounds
from .units import positive
from .native_contacts import NativeContactObservation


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
    return (tuple(m.gravity), float(m.ground_z), m.ground_material,
            tuple((j.a,j.b,float(j.length),float(j.stiffness),float(j.damping))
                  for j in m.joints),
            tuple((k,id(world.deformables[k]),tuple(world.deformable_origins[k]),world.deformable_materials[k])
                  for k in sorted(world.deformables)))


class NativeMechanicsRuntime:
    """Authoritative stepper with transactional rebuilding after shape changes.

    Factory receives the World and returns a backend providing ``step(dt,
    loads, substeps)`` and ``states()``. Every result must contain complete
    position, velocity, quaternion and angular velocity for every World body.
    A bad result is rejected *before* modifying any World body. Native contact
    observations are retained separately from CPU impact impulses and must not
    be used for wear/sound without calibration.
    """
    def __init__(self, world, factory=None):
        self._default_chrono = factory is None
        self.factory = factory or (lambda w: ChronoCompoundBodies(
            w.mechanics.bodies.values(), gravity=w.mechanics.gravity,
            ground_z=w.mechanics.ground_z, geometry=w.geometry,
            joints=w.mechanics.joints, terrain=w.terrain,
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
        patch_expired=(patch is not None and any(
            not patch.contains_body(b,horizon_s) for b in (*world.mechanics.bodies.values(),
            *(deformable_bounds(s,world.deformable_origins[k]) for k,s in world.deformables.items()))))
        changes = self.sync.prepare(world)
        if self.backend is not None and not changes and not changed_pose and not changed_environment and not patch_expired:
            self.sync.acknowledge(world)
            return False
        try:
            candidate = self.factory(world)
            self._check_capabilities(world, candidate)
            # A failed or stale registration must never advance the watermark.
            self.sync.acknowledge(world)
        except Exception:
            self.sync.cancel()
            raise
        self.backend = candidate
        self.last_contact_observations = ()
        self.last_pose = _pose_fingerprint(world)
        self.last_environment = environment
        self.rebuild_count += 1
        return True

    def step(self, world, dt, substeps=1):
        positive(dt, 'dt')
        if (isinstance(substeps, (bool, np.bool_)) or
                not isinstance(substeps, (int, np.integer)) or substeps < 1):
            raise ValueError('substeps must be a positive integer')
        for key, solid in world.mechanics.voxel_shapes.items():
            solid.require_current(world.mechanics.bodies[key])
        self.synchronize(world,horizon_s=dt)
        loads = {key: (b.force.copy(), b.torque.copy()) for key,b in world.mechanics.bodies.items()}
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
            world.mechanics.last_contacts=[]
            self.last_contact_observations=observations
            self.last_pose=_pose_fingerprint(world)
            self.step_count += 1
            return []  # Keep CPU impulse contacts distinct from native force observations.
        except Exception:
            # Native state may have advanced; never reuse it after an error.
            self._invalidate()
            raise
