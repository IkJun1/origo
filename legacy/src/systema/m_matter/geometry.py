"""Editable finite-resolution volumetric solids with per-cell material ownership.

Material labels are integer-indexed rather than a Python object per voxel. A
solid carries a single canonical occupancy, material inventory and geometry
revision used by collision, rigid inertia, wear, fracture and serialization.
This is a voxel constitutive *proxy*, not a general FEM/MPM fracture solver.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy import ndimage
from systema.vec import v3
from systema.m_matter.materials import get_material


@dataclass
class VoxelSolid:
    cells: np.ndarray
    pitch: float
    origin: np.ndarray
    material: str
    revision: int = 0
    effective_mass_kg: float | None = None
    material_palette: tuple[str, ...] | None = None
    material_labels: np.ndarray | None = None

    def __post_init__(self):
        # Read-only: shape changes go through edit(), which always bumps the revision.
        self.cells = np.array(self.cells, dtype=bool)
        self.cells.flags.writeable = False
        self.origin = np.asarray(self.origin, dtype=float)
        self.pitch = float(self.pitch)
        if (self.cells.ndim != 3 or not self.cells.size or self.cells.size > 10_000_000
                or not np.isfinite(self.pitch) or self.pitch <= 0 or self.origin.shape != (3,)
                or not np.isfinite(self.origin).all()):
            raise ValueError('invalid voxel volume')
        get_material(self.material)
        if (self.material_palette is None) != (self.material_labels is None):
            raise ValueError('material palette and voxel labels must be supplied together')
        if self.material_palette is not None:
            self.material_palette = tuple(self.material_palette)
            if not self.material_palette or len(set(self.material_palette)) != len(self.material_palette):
                raise ValueError('material palette must be nonempty with unique names')
            for name in self.material_palette:
                get_material(name)
            raw_labels = np.asarray(self.material_labels)
            if (raw_labels.shape != self.cells.shape or raw_labels.dtype.kind not in 'iu'
                    or np.any(raw_labels[self.cells] < 0)
                    or np.any(raw_labels[self.cells] >= len(self.material_palette))):
                raise ValueError('invalid material label grid')
            self.material_labels = raw_labels.astype(np.int32, copy=True)
            self.material_labels.flags.writeable = False
        if self.effective_mass_kg is not None:
            if not np.isfinite(self.effective_mass_kg) or self.effective_mass_kg < 0:
                raise ValueError('invalid effective bulk mass')
            if not self.cells.any() and self.effective_mass_kg > 0:
                raise ValueError('empty geometry cannot carry bulk mass')

    @classmethod
    def block(cls, size, pitch, material):
        size = np.asarray(size, dtype=float)
        if size.shape != (3,) or np.any(~np.isfinite(size)) or np.any(size <= 0):
            raise ValueError('block dimensions must be finite and positive')
        if not np.isfinite(pitch) or pitch <= 0:
            raise ValueError('pitch must be positive')
        shape = np.maximum(1, np.ceil(size/pitch).astype(int))
        return cls(np.ones(tuple(shape), dtype=bool), float(pitch), -shape*pitch/2., material)

    @classmethod
    def from_shape(cls, contains, lower, upper, pitch, material, *, material_at=None, effective_mass_kg=None):
        """Voxelize any shape: a cell is occupied when its centre is inside.

        `contains(points)` takes local (N, 3) metres and returns N booleans (a trimesh mesh
        works via `mesh.contains`); optional `material_at(points)` returns N material names.
        """
        lower, upper = np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)
        if (lower.shape != (3,) or upper.shape != (3,) or not np.isfinite(lower).all()
                or not np.isfinite(upper).all() or np.any(upper <= lower)
                or not np.isfinite(pitch) or pitch <= 0):
            raise ValueError('invalid voxelization box or pitch')
        shape = np.maximum(1, np.ceil((upper-lower)/pitch).astype(int))
        if int(np.prod(shape)) > 10_000_000:
            raise ValueError('voxelization exceeds the cell budget')
        centres = lower+(np.indices(shape).reshape(3, -1).T+.5)*pitch
        inside = np.asarray(contains(centres), dtype=bool).reshape(-1)
        if inside.shape != (len(centres),):
            raise ValueError('contains() must return one boolean per point')
        names = np.full(len(centres), None, dtype=object)
        names[inside] = (material if material_at is None
                         else np.asarray(material_at(centres[inside]), dtype=object).reshape(-1))
        return cls.from_material_grid(names.reshape(tuple(shape)), pitch, origin=lower,
                                      effective_mass_kg=effective_mass_kg)

    def resampled(self, pitch):
        """This body at another pitch, same local frame; total mass kept exactly."""
        def cells_of(points):
            ijk = np.floor((points-self.origin)/self.pitch).astype(int)
            return ijk, np.all((ijk >= 0) & (ijk < self.cells.shape), axis=1)

        def contains(points):
            ijk, inside = cells_of(points)
            out = np.zeros(len(points), dtype=bool)
            out[inside] = self.cells[tuple(ijk[inside].T)]
            return out

        def material_at(points):
            if self.material_labels is None:
                return [self.material]*len(points)
            ijk, _ = cells_of(points)
            return [self.material_palette[int(k)] for k in self.material_labels[tuple(ijk.T)]]

        return VoxelSolid.from_shape(contains, self.origin, self.origin+np.array(self.cells.shape)*self.pitch,
                                     pitch, self.material, material_at=material_at, effective_mass_kg=self.mass)

    @classmethod
    def from_material_grid(cls, grid, pitch, origin=None, empty=None, effective_mass_kg=None):
        """Build one physical solid with heterogeneous cells.

        `grid` entries are registered material names, or `empty` for vacuum.
        Every occupied voxel owns exactly one material; no implicit mixtures.
        """
        grid = np.asarray(grid, dtype=object)
        if grid.ndim != 3 or not grid.size:
            raise ValueError('material grid must be nonempty 3D')
        cells = np.asarray(grid != empty, dtype=bool)
        if not cells.any():
            raise ValueError('material grid needs at least one occupied voxel')
        names = tuple(sorted(set(grid[cells].tolist())))
        for name in names:
            if not isinstance(name, str):
                raise ValueError('material names must be strings')
            get_material(name)
        labels = np.zeros(grid.shape, dtype=np.int32)
        for k, name in enumerate(names):
            labels[grid == name] = k
        if origin is None:
            origin = -np.asarray(grid.shape)*float(pitch)/2
        return cls(cells, pitch, origin, names[0], effective_mass_kg=effective_mass_kg,
                   material_palette=names, material_labels=labels)

    @property
    def cell_volume(self):
        return self.pitch**3

    @property
    def occupied(self):
        return int(np.count_nonzero(self.cells))

    def _occupied_indices_and_raw_masses(self):
        ijk = np.argwhere(self.cells)
        if self.material_labels is None:
            masses = np.full(len(ijk), self.cell_volume*get_material(self.material).density)
        else:
            densities = np.asarray([get_material(name).density for name in self.material_palette], dtype=float)
            masses = densities[self.material_labels[tuple(ijk.T)]]*self.cell_volume
        return ijk, masses

    def _occupied_indices_and_masses(self):
        ijk, masses = self._occupied_indices_and_raw_masses()
        if self.effective_mass_kg is not None and len(masses):
            masses *= self.effective_mass_kg/float(masses.sum())
        return ijk, masses

    @property
    def mass(self):
        if self.effective_mass_kg is not None:
            return self.effective_mass_kg
        return float(self._occupied_indices_and_raw_masses()[1].sum())

    def mass_by_material(self):
        ijk, masses = self._occupied_indices_and_masses()
        if self.material_labels is None:
            return {self.material: float(masses.sum())} if len(ijk) else {}
        lab = self.material_labels[tuple(ijk.T)]
        return {name: float(masses[lab == k].sum()) for k, name in enumerate(self.material_palette)
                if np.any(lab == k)}

    def material_near(self, local_point):
        """Material at nearest occupied voxel centre (for contact sampling)."""
        points = self.positions()
        if not len(points):
            raise ValueError('cannot sample material of empty voxel solid')
        idx = int(np.argmin(np.sum((points-np.asarray(local_point, dtype=float))**2, axis=1)))
        if self.material_labels is None:
            return self.material
        ijk = np.argwhere(self.cells)[idx]
        return self.material_palette[int(self.material_labels[tuple(ijk)])]

    def mass_properties(self):
        ijk, masses = self._occupied_indices_and_masses()
        if not len(ijk) or float(masses.sum()) == 0:
            return 0., v3(), np.zeros((3, 3))
        pts = self.origin + (ijk + .5)*self.pitch
        total = float(masses.sum())
        center = np.einsum('i,ij->j', masses, pts)/total
        delta = pts-center
        inertia = np.eye(3)*(np.sum(masses*np.sum(delta**2, axis=1)) + total*self.pitch**2/6)
        inertia -= np.einsum('i,ij,ik->jk', masses, delta, delta)
        return total, center, inertia

    _UNCHANGED = object()

    def edit(self, *, cells=None, effective_mass_kg=_UNCHANGED):
        """The one mutation path for shape or bulk mass: validates and bumps the revision.

        Bodies using this solid must then be refreshed (World.refresh_body_geometry);
        collision, rendering and sensors refuse a body whose revision lags.
        """
        new = self.cells if cells is None else np.array(cells, dtype=bool)
        if new.shape != self.cells.shape:
            raise ValueError('voxel edit must keep the grid shape')
        mass = self.effective_mass_kg if effective_mass_kg is VoxelSolid._UNCHANGED else effective_mass_kg
        if mass is not None and (not np.isfinite(mass) or mass < 0 or (mass > 0 and not new.any())):
            raise ValueError('invalid effective bulk mass for edited voxels')
        new.flags.writeable = False
        self.cells = new
        self.effective_mass_kg = mass
        self.revision += 1

    def positions(self):
        return self.origin+(np.argwhere(self.cells)+.5)*self.pitch

    def _component(self, mask, effective_mass=None):
        return VoxelSolid(mask, self.pitch, self.origin.copy(), self.material, self.revision,
                          effective_mass, self.material_palette,
                          None if self.material_labels is None else self.material_labels.copy())

    def connected_components(self):
        labels, count = ndimage.label(self.cells, structure=ndimage.generate_binary_structure(3, 1))
        if not count:
            return []
        raw_total = float(self._occupied_indices_and_raw_masses()[1].sum())
        result = []
        for label in range(1, count+1):
            mask = labels == label
            raw = float(self._component(mask)._occupied_indices_and_raw_masses()[1].sum())
            effective = None if self.effective_mass_kg is None else self.effective_mass_kg*raw/raw_total
            result.append(self._component(mask, effective))
        return result

    def removed_volume_ball(self, center, radius, energy_j, tool_hardness, *, on_empty=None):
        """Remove material by a local work budget and material-specific resistance.

        Each removed cell consumes volume/(specific_wear * hardness_ratio) J.
        The actual vector of removed material masses is available in
        `last_removed_material_masses` until the next wear operation.
        """
        self.last_removed_material_masses = {}
        if energy_j <= 0 or radius <= 0 or tool_hardness <= 0 or not self.occupied:
            return 0.
        ijk, raw_masses = self._occupied_indices_and_raw_masses()
        initial_raw = float(raw_masses.sum())
        original_mass = self.mass
        pts = self.origin+(ijk+.5)*self.pitch
        d = np.linalg.norm(pts-np.asarray(center, dtype=float), axis=1)
        cand = np.flatnonzero(d <= radius)
        selected = []
        budget = float(energy_j)
        for i in cand[np.argsort(d[cand], kind='stable')]:
            name = self.material if self.material_labels is None else self.material_palette[int(self.material_labels[tuple(ijk[i])])]
            mat = get_material(name)
            ratio = min(1., tool_hardness/max(mat.hardness, 1.))
            work = self.cell_volume/(mat.specific_wear*ratio) if ratio > 0 and mat.specific_wear > 0 else float('inf')
            if budget + 1e-12 < work:
                continue
            budget -= work
            selected.append(i)
        if not selected:
            return 0.
        # External thermal/chemical owners must be approved before the
        # final occupied cell is removed. Callback runs before ANY mutation.
        if len(selected)==len(ijk) and on_empty is not None:
            on_empty()
        selected = np.asarray(selected, dtype=int)
        cells = self.cells.copy()
        cells[tuple(ijk[selected].T)] = False
        removed_raw = float(raw_masses[selected].sum())
        removed_mass = original_mass*removed_raw/initial_raw
        names = ([self.material]*len(selected) if self.material_labels is None else
                 [self.material_palette[int(x)] for x in self.material_labels[tuple(ijk[selected].T)]])
        for name, raw in zip(names, raw_masses[selected]):
            self.last_removed_material_masses[name] = self.last_removed_material_masses.get(name, 0.) + original_mass*float(raw)/initial_raw
        self.edit(cells=cells, effective_mass_kg=(None if self.effective_mass_kg is None
                                                  else max(0., original_mass-removed_mass)))
        return removed_mass

    def slice_plane(self, point, normal, fracture_work_j):
        n = np.asarray(normal, dtype=float)
        norm = np.linalg.norm(n)
        if norm <= 1e-12:
            raise ValueError('fracture plane normal cannot be zero')
        n /= norm
        pts = self.positions()
        side = (pts-np.asarray(point))@n
        if not np.any(side > 0) or not np.any(side <= 0):
            return []
        # Conservative upper-bound proxy: the hardest constituent controls
        # the plane cut threshold. Constitutive crack growth is not modeled.
        materials = self.material_palette if self.material_palette is not None else (self.material,)
        cut_area = (min(self.cells.shape)*self.pitch)**2
        if fracture_work_j < max(get_material(name).toughness for name in materials)*cut_area:
            return []
        initial_raw = float(self._occupied_indices_and_raw_masses()[1].sum())
        total = self.mass
        idx = np.argwhere(self.cells)
        left = self.cells.copy()
        right = self.cells.copy()
        left[tuple(idx[side > 0].T)] = False
        right[tuple(idx[side <= 0].T)] = False
        parts = []
        for mask in (left, right):
            if mask.any():
                raw = float(self._component(mask)._occupied_indices_and_raw_masses()[1].sum())
                effective = None if self.effective_mass_kg is None else total*raw/initial_raw
                parts.append(self._component(mask, effective))
        self.edit(cells=np.zeros_like(self.cells), effective_mass_kg=(None if self.effective_mass_kg is None else 0.))
        return parts

    def require_current(self, body):
        """Refuse a body whose mass, inertia and radius predate this shape."""
        if body.geometry_revision != self.revision:
            raise RuntimeError(f'stale geometry for {body.id!r}: body revision {body.geometry_revision} '
                               f'!= solid revision {self.revision}; call World.refresh_body_geometry')

    def to_surface_mesh(self, with_materials=False):
        """Triangle surface mesh; optional material name per surface triangle."""
        directions=[((1,0,0),[(1,0,0),(1,1,0),(1,1,1),(1,0,1)]),
                    ((-1,0,0),[(0,0,0),(0,0,1),(0,1,1),(0,1,0)]),
                    ((0,1,0),[(0,1,0),(0,1,1),(1,1,1),(1,1,0)]),
                    ((0,-1,0),[(0,0,0),(1,0,0),(1,0,1),(0,0,1)]),
                    ((0,0,1),[(0,0,1),(1,0,1),(1,1,1),(0,1,1)]),
                    ((0,0,-1),[(0,0,0),(0,1,0),(1,1,0),(1,0,0)])]
        vertices=[]; faces=[];face_materials=[];lookup={};shape=np.array(self.cells.shape)
        for ijk in np.argwhere(self.cells):
            name=self.material if self.material_labels is None else self.material_palette[int(self.material_labels[tuple(ijk)])]
            for delta,corners in directions:
                q=ijk+delta
                if np.all((q>=0)&(q<shape)) and self.cells[tuple(q)]:
                    continue
                base=[]
                for corner in corners:
                    key=tuple(ijk+corner)
                    if key not in lookup:
                        lookup[key]=len(vertices)
                        vertices.append((self.origin+np.array(key)*self.pitch).tolist())
                    base.append(lookup[key])
                faces.extend([(base[0],base[1],base[2]),(base[0],base[2],base[3])])
                face_materials.extend((name,name))
        result=(np.array(vertices,dtype=float).reshape((-1,3)),np.array(faces,dtype=np.int64).reshape((-1,3)))
        return (*result,face_materials) if with_materials else result

    def to_dict(self):
        ijk=np.argwhere(self.cells)
        result=dict(shape=self.cells.shape, indices=ijk.tolist(), pitch=self.pitch,
                    origin=self.origin.tolist(), material=self.material,
                    revision=self.revision, effective_mass_kg=self.effective_mass_kg)
        if self.material_labels is not None:
            result['material_palette']=list(self.material_palette)
            result['occupied_material_labels']=self.material_labels[tuple(ijk.T)].tolist()
        return result

    @classmethod
    def from_dict(cls, data):
        cells=np.zeros(tuple(data['shape']),dtype=bool)
        indices=np.asarray(data['indices'],dtype=int).reshape((-1,3))
        if len(indices):
            if (np.any(indices < 0) or np.any(indices >= np.asarray(cells.shape))
                    or len(np.unique(indices, axis=0)) != len(indices)):
                raise ValueError('invalid sparse voxel indices')
            cells[tuple(indices.T)]=True
        palette=data.get('material_palette')
        labels=None
        if palette is not None:
            occupied_labels=np.asarray(data['occupied_material_labels'])
            if occupied_labels.shape != (len(indices),) or occupied_labels.dtype.kind not in 'iu':
                raise ValueError('invalid sparse material labels')
            labels=np.zeros(cells.shape,dtype=np.int32)
            if len(indices):
                labels[tuple(indices.T)]=occupied_labels
        return cls(cells,data['pitch'],np.asarray(data['origin']),data['material'],
                   data.get('revision',0),data.get('effective_mass_kg'),palette,labels)
