"""Standalone, persistent small-strain 3D tetrahedral elastodynamics reference.

This is an *independent physical owner* of nodal mass, velocity, displacement
and elastic energy. It does NOT move a World rigid body, alter its collider or
consume a CPU contact impulse. Never connect both owners to one mass/energy
account without an explicit paired momentum/energy transaction.

Lumped-mass velocity Verlet with a conservative Gershgorin timestep bound.
No material plasticity, contact, damping, moving mesh remeshing or FSI.

Nodal displacement/velocity are read-only outside this class. They change only
through ``set_initial_state`` (before any dynamics), ``step``,
``apply_surface_impulse``, a World candidate commit or ``from_dict``. Every
change of node positions advances ``geometry_revision``; ``surface()`` is the
single revision-tagged geometry handed to contact and sensor consumers.
"""
from __future__ import annotations

from collections import Counter
import copy
from dataclasses import dataclass
import math
import numpy as np
from systema.s_solids.fem import TetModel


def _frozen(array):
    out = np.array(array, dtype=float)
    out.flags.writeable = False
    return out


@dataclass(frozen=True)
class DeformedSurface:
    """Immutable boundary triangles of one geometry revision (m)."""
    revision: int
    vertices_m: np.ndarray   # (N,3), read-only
    triangles: np.ndarray    # (K,3) node indices, read-only

    def translated(self, offset_m):
        return DeformedSurface(self.revision, _frozen(self.vertices_m + np.asarray(offset_m, dtype=float)),
                               self.triangles)


class DynamicTetSolid:
    """Linear-elastic dynamics in local Cartesian (m, kg, s, N, J)."""

    SNAPSHOT_VERSION = 2

    def __init__(self, mesh: TetModel, young_pa: float, poisson: float,
                 density_kg_m3: float, fixed_nodes=(), *, max_strain=0.08):
        if not isinstance(mesh, TetModel):
            raise TypeError('mesh must be a TetModel')
        if any(isinstance(x, (bool, np.bool_)) for x in
               (young_pa, poisson, density_kg_m3, max_strain)):
            raise ValueError('elastic parameters must be physical numbers')
        values = np.asarray([young_pa, poisson, density_kg_m3, max_strain], dtype=float)
        if not np.isfinite(values).all() or values[2] <= 0 or not 0 < values[3] <= .20:
            raise ValueError('finite positive density and a small-strain limit are required')
        TetModel.elasticity(float(values[0]), float(values[1]))
        if (len(mesh.xyz) == 0 or len(mesh.tets) == 0 or
                not np.isfinite(mesh.xyz).all() or
                mesh.active.shape != (len(mesh.tets),) or not mesh.active.all()):
            raise ValueError('a finite connected, fully active reference mesh is required')
        f = np.asarray(fixed_nodes)
        if f.ndim != 1 or (f.size and f.dtype.kind not in 'iu'):
            raise ValueError('fixed nodes must be integer indices')
        if np.any(f < 0) or np.any(f >= len(mesh.xyz)):
            raise ValueError('fixed node index out of range')
        self.mesh = mesh
        self._rest_xyz = mesh.xyz.copy()
        self._rest_tets = mesh.tets.copy()
        self._rest_active = mesh.active.copy()
        self.young_pa, self.poisson, self.density_kg_m3, self.max_strain = map(float, values)
        self.fixed_nodes = np.unique(f.astype(int))
        self._fixed = np.repeat(self.fixed_nodes * 3, 3) + np.tile(np.arange(3), len(self.fixed_nodes))
        self._free = np.setdiff1d(np.arange(len(mesh.xyz) * 3), self._fixed)
        geometry = [mesh.element_geometry(i) for i in range(len(mesh.tets))]
        volumes = np.array([vol for vol, _ in geometry])
        # Per-element strain operators and DOF indices, built once for batched validation.
        self._strain_b = np.array([b for _, b in geometry]).reshape((-1, 6, 12))
        self._element_dofs = (np.repeat(mesh.tets * 3, 3, axis=1)
                              + np.tile(np.arange(3), (len(mesh.tets), 4))).reshape((-1, 12))
        rest = mesh.xyz[mesh.tets]
        self._rest_det = np.linalg.det(np.transpose(rest[:, 1:] - rest[:, :1], (0, 2, 1)))
        node_masses = np.zeros(len(mesh.xyz), dtype=float)
        np.add.at(node_masses, mesh.tets.ravel(),
                  np.repeat(volumes * self.density_kg_m3 / 4., 4))
        if not np.isfinite(node_masses).all() or np.any(node_masses <= 0):
            raise ValueError('all nodes need positive lumped masses')
        self.node_mass_kg = node_masses
        self._mass_dofs = np.repeat(node_masses, 3)
        self._stiffness = mesh.assemble(self.young_pa, self.poisson)
        if not np.isfinite(self._stiffness.data).all():
            raise ValueError('nonfinite elastic stiffness')
        self._kff = self._stiffness[self._free, :][:, self._free].tocsr()
        if self._free.size:
            inv_sqrt = 1. / np.sqrt(self._mass_dofs[self._free])
            omega_sq_bound = float(np.max(np.asarray(abs(self._kff) @ inv_sqrt).ravel() * inv_sqrt))
            self.max_dt_s = (1.6 / math.sqrt(omega_sq_bound) if omega_sq_bound > 0 else math.inf)
        else:
            self.max_dt_s = math.inf
        faces = Counter(tuple(sorted(tet[list(face)])) for tet in mesh.tets
                        for face in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)))
        triangles = np.array([ids for ids, count in faces.items() if count == 1], dtype=np.int32)
        triangles.flags.writeable = False
        self._triangles = triangles
        self._u = np.zeros_like(mesh.xyz)
        self._v = np.zeros_like(mesh.xyz)
        self._revision = 0
        self._surface_cache = None
        self.external_force_work_j = 0.
        self.impulse_work_j = 0.
        self.numerical_energy_residual_j = 0.  # signed: Δ(K+U) - external work
        self.support_impulse_n_s = np.zeros(3)
        self.elapsed_s = 0.
        self.steps = 0
        # Last accelerations from an implicit native integrator (Chrono HHT). Restarting HHT without
        # them shifted a 1 m cantilever by 2e-6 m after 50 ms; with them by 1e-9 m. Any other state
        # change makes them stale, so they are dropped.
        self.native_acceleration_m_s2 = None
        self._fundamental_period = None

    @property
    def displacement_m(self):
        """Read-only nodal displacement (m); see the module docstring for writers."""
        view = self._u.view()
        view.flags.writeable = False
        return view

    @property
    def velocity_m_s(self):
        view = self._v.view()
        view.flags.writeable = False
        return view

    def set_initial_state(self, displacement_m=None, velocity_m_s=None):
        """Set initial conditions once, before any step, impulse or work is recorded."""
        self._check_state()
        if (self.steps or self.elapsed_s or self.impulse_work_j or self.external_force_work_j
                or self.numerical_energy_residual_j or np.any(self.support_impulse_n_s)):
            raise RuntimeError('initial state is only settable before any dynamics')
        try:
            u = (self._u.copy() if displacement_m is None else
                 np.broadcast_to(np.asarray(displacement_m, dtype=float), self._u.shape).copy())
            v = (self._v.copy() if velocity_m_s is None else
                 np.broadcast_to(np.asarray(velocity_m_s, dtype=float), self._v.shape).copy())
        except ValueError as exc:
            raise ValueError('initial state must broadcast to Nx3 nodal arrays') from exc
        if not np.isfinite(u).all() or not np.isfinite(v).all():
            raise ValueError('initial nodal state must be finite')
        if np.any(u[self.fixed_nodes]) or np.any(v[self.fixed_nodes]):
            raise ValueError('fixed nodes cannot have initial displacement or velocity')
        self._validate_deformation(u.ravel())
        moved = not np.array_equal(u, self._u)
        self._u, self._v = u, v
        self.native_acceleration_m_s2 = None
        if moved:
            self._revision += 1

    def surface(self):
        """Boundary surface of the current revision, cached until positions change."""
        self._check_state()
        cached = self._surface_cache
        if cached is None or cached.revision != self._revision:
            cached = DeformedSurface(self._revision, _frozen(self._rest_xyz + self._u), self._triangles)
            self._surface_cache = cached
        return cached

    def _candidate(self):
        """Isolated copy for all-or-nothing World transactions."""
        trial = copy.copy(self)
        trial._u = self._u.copy()
        trial._v = self._v.copy()
        trial.support_impulse_n_s = self.support_impulse_n_s.copy()
        trial._surface_cache = None
        return trial

    @property
    def fundamental_period_s(self):
        """Period of the lowest elastic (non-rigid) mode of this mesh, computed once."""
        if self._fundamental_period is None:
            from scipy.sparse import diags
            from scipy.sparse.linalg import eigsh
            mass = diags(self._mass_dofs[self._free])
            count = min(8, self._free.size - 1)
            # Shift below zero so free (singular) meshes factor; skip the six rigid modes.
            values = eigsh(self._kff, k=count, M=mass, sigma=-1., which='LM', return_eigenvectors=False)
            scale = max(float(np.max(values)), 1e-300)
            elastic = np.sort(values[values > 1e-8*scale])
            self._fundamental_period = (2*math.pi/math.sqrt(float(elastic[0])) if elastic.size else math.inf)
        return self._fundamental_period

    def native_candidate(self, displacement_m, velocity_m_s, dt_s, acceleration_m_s2=None):
        """Candidate holding a state integrated by an authoritative engine (Chrono FEA).

        Same validation as `step` (finite, small strain, no inversion); fixed nodes are pinned
        to zero against engine round-off. Commit with `_commit`; nothing here mutates self.
        """
        u = np.array(displacement_m, dtype=float)
        v = np.array(velocity_m_s, dtype=float)
        if u.shape != self._u.shape or v.shape != self._v.shape or not np.isfinite(dt_s) or dt_s <= 0:
            raise ValueError('native deformable state must match the mesh and a positive dt')
        u[self.fixed_nodes] = 0.
        v[self.fixed_nodes] = 0.
        trial = self._candidate()
        trial._u, trial._v = u, v
        trial.native_acceleration_m_s2 = (None if acceleration_m_s2 is None
                                          else np.array(acceleration_m_s2, dtype=float))
        if trial.native_acceleration_m_s2 is not None:
            if trial.native_acceleration_m_s2.shape != u.shape or not np.isfinite(trial.native_acceleration_m_s2).all():
                raise ValueError('native accelerations must be finite and match the mesh')
            trial.native_acceleration_m_s2[self.fixed_nodes] = 0.
        trial._check_state()
        trial._validate_deformation(u.ravel())
        if not np.array_equal(u, self._u):
            trial._revision += 1
        trial.steps += 1
        trial.elapsed_s += float(dt_s)
        return trial

    def _commit(self, trial):
        """Adopt a successful candidate produced by ``_candidate`` of this owner."""
        if (trial is self or not isinstance(trial, DynamicTetSolid) or trial.mesh is not self.mesh
                or trial._revision < self._revision or trial.steps < self.steps):
            raise ValueError('candidate does not belong to this deformable owner')
        trial._check_state()
        for key in ('_u', '_v', 'support_impulse_n_s', 'external_force_work_j', 'impulse_work_j',
                    'numerical_energy_residual_j', 'elapsed_s', 'steps', '_revision',
                    'native_acceleration_m_s2'):
            setattr(self, key, getattr(trial, key))
        self._surface_cache = None

    def _check_state(self):
        if (not np.array_equal(self.mesh.xyz, self._rest_xyz) or
                not np.array_equal(self.mesh.tets, self._rest_tets) or
                not np.array_equal(self.mesh.active, self._rest_active)):
            raise RuntimeError('reference mesh changed; rebuild/remesh transaction required')
        if (self._u.shape != self._rest_xyz.shape or
                self._v.shape != self._rest_xyz.shape or
                not np.isfinite(self._u).all() or
                not np.isfinite(self._v).all() or
                np.any(self._u.ravel()[self._fixed] != 0.) or
                np.any(self._v.ravel()[self._fixed] != 0.)):
            raise ValueError('invalid dynamic nodal state')

    def _energies(self, u, v):
        kinetic = .5 * float(np.dot(self._mass_dofs, v * v))
        elastic = .5 * float(u @ (self._stiffness @ u))
        return kinetic, elastic

    @property
    def kinetic_energy_j(self):
        return self._energies(self._u.ravel(), self._v.ravel())[0]

    @property
    def elastic_energy_j(self):
        return self._energies(self._u.ravel(), self._v.ravel())[1]

    @property
    def total_energy_j(self):
        return self.kinetic_energy_j + self.elastic_energy_j

    @property
    def node_position_local_m(self):
        return self._rest_xyz + self._u

    @property
    def geometry_revision(self):
        """Monotonic token, advanced whenever any node position changes."""
        return self._revision

    @property
    def linear_momentum_n_s(self):
        return np.sum(self.node_mass_kg[:, None] * self._v, axis=0)

    def stress_pa(self):
        """6-component [xx,yy,zz,xy,yz,xz] Cauchy stress under small strain."""
        self._check_state()
        constitutive = TetModel.elasticity(self.young_pa, self.poisson)
        u = self._u.ravel()
        out = np.zeros((len(self.mesh.tets), 6))
        for i, tet in enumerate(self.mesh.tets):
            _, b = self.mesh.element_geometry(i)
            dofs = np.repeat(tet * 3, 3) + np.tile(np.arange(3), 4)
            out[i] = constitutive @ (b @ u[dofs])
        return out

    def _validate_deformation(self, trial):
        if not np.isfinite(trial).all():
            raise ValueError('nonfinite nodal displacement')
        ex, ey, ez, gxy, gyz, gxz = np.einsum('mij,mj->im', self._strain_b, trial[self._element_dofs])
        strain = np.stack((np.stack((ex, gxy / 2, gxz / 2), -1), np.stack((gxy / 2, ey, gyz / 2), -1),
                           np.stack((gxz / 2, gyz / 2, ez), -1)), -2)
        if np.max(np.abs(np.linalg.eigvalsh(strain))) > self.max_strain:
            raise ValueError('small-strain validity exceeded; no state committed')
        new = (self._rest_xyz + trial.reshape((-1, 3)))[self.mesh.tets]
        det_new = np.linalg.det(np.transpose(new[:, 1:] - new[:, :1], (0, 2, 1)))
        if not np.isfinite(det_new).all() or np.any(det_new * self._rest_det <= 0):
            raise ValueError('tetrahedron inverted; no state committed')

    def apply_surface_impulse(self, point_local_m, impulse_n_s, *, deformed_surface=False):
        """Externally supplied surface impulse, not an automatic World contact debit.

        Fixed-node shares are balanced by the support and do not change energy.
        The exact kinetic-energy gain/loss is the work of the applied impulse.
        """
        self._check_state()
        p = np.asarray(point_local_m, dtype=float)
        J = np.asarray(impulse_n_s, dtype=float)
        if p.shape != (3,) or J.shape != (3,) or not np.isfinite(p).all() or not np.isfinite(J).all():
            raise ValueError('impulse and contact location must be finite 3-vectors')
        contact_mesh = (TetModel(self.surface().vertices_m, self.mesh.tets, self.mesh.active)
                        if deformed_surface else self.mesh)
        applied = contact_mesh.surface_point_forces(p.reshape((1, 3)), J.reshape((1, 3)))
        increments = applied.ravel().copy()
        old_v = self._v.ravel()
        candidate = old_v.copy()
        candidate[self._free] += increments[self._free] / self._mass_dofs[self._free]
        support = -increments.reshape((-1, 3))[self.fixed_nodes].sum(axis=0)
        if not np.isfinite(candidate).all():
            raise ValueError('impulse would overflow nodal velocity')
        before = self._energies(self._u.ravel(), old_v)[0]
        after = self._energies(self._u.ravel(), candidate)[0]
        impulse_work = after - before
        if not math.isfinite(impulse_work):
            raise ValueError('impulse would overflow energy')
        if not np.isfinite(self.support_impulse_n_s + support).all():
            raise ValueError('support impulse accumulator overflow')
        if not math.isfinite(self.impulse_work_j + impulse_work):
            raise ValueError('impulse work accumulator overflow')
        self._v = candidate.reshape((-1, 3))
        self.native_acceleration_m_s2 = None
        self.impulse_work_j += impulse_work
        self.support_impulse_n_s = self.support_impulse_n_s + support
        return {'impulse_work_j': impulse_work,
                'applied_impulse_n_s': J.tolist(),
                'support_impulse_n_s': support.tolist()}

    def step(self, dt_s, nodal_forces_n=None):
        """Advance persistent nodal state with conservative-bound velocity Verlet.

        Forces are assumed constant over this step. Returns a signed numerical
        energy residual, rather than inventing a thermal reservoir for it.
        """
        self._check_state()
        if isinstance(dt_s, (bool, np.bool_)):
            raise ValueError('dt must be a physical duration')
        dt = float(dt_s)
        if not math.isfinite(dt) or dt <= 0 or dt > self.max_dt_s:
            raise ValueError('dt violates positivity, finiteness or explicit stability bound')
        if nodal_forces_n is None:
            forces = np.zeros_like(self._rest_xyz)
        else:
            forces = np.asarray(nodal_forces_n, dtype=float)
        if forces.shape != self._rest_xyz.shape or not np.isfinite(forces).all():
            raise ValueError('nodal forces must be finite Nx3 newtons')
        f = forces.ravel()
        u = self._u.ravel()
        v = self._v.ravel()
        before = sum(self._energies(u, v))
        a = np.zeros_like(u)
        a[self._free] = (f[self._free] - (self._stiffness @ u)[self._free]) / self._mass_dofs[self._free]
        half = v + .5 * dt * a
        trial_u = u + dt * half
        a2 = np.zeros_like(u)
        a2[self._free] = (f[self._free] - (self._stiffness @ trial_u)[self._free]) / self._mass_dofs[self._free]
        trial_v = half + .5 * dt * a2
        if not np.isfinite(trial_v).all():
            raise ValueError('nonfinite nodal velocity; no state committed')
        self._validate_deformation(trial_u)
        kinetic, elastic = self._energies(trial_u, trial_v)
        work = float(f @ (trial_u - u))
        residual = kinetic + elastic - before - work
        if not all(map(math.isfinite, (kinetic, elastic, work, residual, self.elapsed_s + dt,
                                     self.external_force_work_j + work,
                                     self.numerical_energy_residual_j + residual))):
            raise ValueError('energy/time overflow; no state committed')
        if kinetic < 0 or elastic < -1e-9 * max(kinetic, 1.):
            raise ArithmeticError('invalid dynamic mechanical energy')
        if not np.array_equal(trial_u, u):
            self._revision += 1
        self._u = trial_u.reshape((-1, 3))
        self._v = trial_v.reshape((-1, 3))
        self.external_force_work_j += work
        self.numerical_energy_residual_j += residual
        self.elapsed_s += dt
        self.steps += 1
        self.native_acceleration_m_s2 = None
        return {'kinetic_energy_j': kinetic, 'elastic_energy_j': elastic,
                'force_work_j': work, 'numerical_energy_residual_j': residual}

    def to_dict(self):
        self._check_state()
        return {'version': self.SNAPSHOT_VERSION,
                'mesh': {'xyz': self._rest_xyz.tolist(), 'tets': self._rest_tets.tolist(),
                         'active': self._rest_active.tolist()},
                'young_pa': self.young_pa, 'poisson': self.poisson,
                'density_kg_m3': self.density_kg_m3, 'max_strain': self.max_strain,
                'fixed_nodes': self.fixed_nodes.tolist(),
                'displacement_m': self._u.tolist(),
                'velocity_m_s': self._v.tolist(),
                'geometry_revision': self._revision,
                **({} if self.native_acceleration_m_s2 is None
                   else {'native_acceleration_m_s2': self.native_acceleration_m_s2.tolist()}),
                'external_force_work_j': self.external_force_work_j,
                'impulse_work_j': self.impulse_work_j,
                'numerical_energy_residual_j': self.numerical_energy_residual_j,
                'support_impulse_n_s': self.support_impulse_n_s.tolist(),
                'elapsed_s': self.elapsed_s, 'steps': self.steps}

    @classmethod
    def from_dict(cls, data):
        version = data.get('version')
        if version not in (1, cls.SNAPSHOT_VERSION):
            raise ValueError('unsupported dynamic Tet snapshot version')
        mesh = TetModel(**data['mesh'])
        obj = cls(mesh, data['young_pa'], data['poisson'], data['density_kg_m3'],
                  data['fixed_nodes'], max_strain=data['max_strain'])
        obj._u = np.array(data['displacement_m'], dtype=float)
        obj._v = np.array(data['velocity_m_s'], dtype=float)
        obj.support_impulse_n_s = np.asarray(data['support_impulse_n_s'], dtype=float)
        for key in ('external_force_work_j', 'impulse_work_j',
                    'numerical_energy_residual_j', 'elapsed_s'):
            value = float(data[key])
            if not math.isfinite(value) or (key == 'elapsed_s' and value < 0):
                raise ValueError('invalid dynamic Tet snapshot scalar')
            setattr(obj, key, value)
        obj.steps = data['steps']
        if isinstance(obj.steps, bool) or not isinstance(obj.steps, int) or obj.steps < 0:
            raise ValueError('invalid dynamic Tet snapshot step count')
        # Version 1 used the step count as the geometry revision.
        obj._revision = data['geometry_revision'] if version >= 2 else obj.steps
        if isinstance(obj._revision, bool) or not isinstance(obj._revision, int) or obj._revision < 0:
            raise ValueError('invalid dynamic Tet snapshot geometry revision')
        if obj.support_impulse_n_s.shape != (3,) or not np.isfinite(obj.support_impulse_n_s).all():
            raise ValueError('invalid dynamic Tet support impulse')
        if data.get('native_acceleration_m_s2') is not None:
            acceleration = np.array(data['native_acceleration_m_s2'], dtype=float)
            if acceleration.shape != obj._u.shape or not np.isfinite(acceleration).all():
                raise ValueError('invalid native acceleration snapshot')
            obj.native_acceleration_m_s2 = acceleration
        obj._check_state()
        obj._validate_deformation(obj._u.ravel())
        return obj
