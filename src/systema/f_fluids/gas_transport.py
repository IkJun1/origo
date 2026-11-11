"""Conservative finite-volume *passive* transport of chemical gas species.

Fields represent molar concentration [mol/m^3] in a closed MAC box.  Species
are transported by the supplied flow and mixed by a stable explicit Fickian
flux.  The flow's pressure, density, temperature and velocity are NOT affected
by species concentration: this is not compressible reacting CFD.
"""
from __future__ import annotations

import math
import numpy as np
from systema.c_chemistry.chemistry import SPECIES
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.units import _array3
from systema.c_chemistry.reactive_objects import GASEOUS


class GasSpeciesField3D:
    def __init__(self, shape, dx, diffusion_m2_s=1e-5, concentrations=None,
                 flow=None):
        self.shape = tuple(map(int, shape))
        if len(self.shape) != 3 or min(self.shape) < 2:
            raise ValueError('gas field requires a 3D shape with each axis >= 2')
        self.dx = float(dx)
        self.diffusion_m2_s = float(diffusion_m2_s)
        if not np.isfinite(self.dx) or self.dx <= 0:
            raise ValueError('gas field cell size must be positive')
        if not np.isfinite(self.diffusion_m2_s) or self.diffusion_m2_s < 0:
            raise ValueError('diffusion coefficient must be finite and nonnegative')
        self.concentrations = {}
        for name, value in (concentrations or {}).items():
            self._validate_species(name)
            field = _array3(value, f'{name} molar concentration')
            if field.shape != self.shape or np.any(field < 0):
                raise ValueError('gas concentrations require nonnegative matching 3D arrays')
            self.concentrations[name] = field
        # A supplied closed-box MAC flow is a *persistent input owner* for
        # local passive gas advection. The velocity field is copied so no
        # external mutable alias can silently change World evolution.
        self.flow=None
        if flow is not None:
            if (not isinstance(flow,IncompressibleMAC3D) or
                flow.shape!=self.shape or
                not math.isclose(flow.dx,self.dx,rel_tol=1e-12,abs_tol=0)):
                raise ValueError('persistent gas flow MAC shape/pitch mismatch')
            if (not math.isfinite(flow.density) or flow.density<=0 or
                any(not np.isfinite(getattr(flow,name)).all()
                    for name in ('u','v','w')) or
                np.any(flow.u[0]!=0) or np.any(flow.u[-1]!=0) or
                np.any(flow.v[:,0]!=0) or np.any(flow.v[:,-1]!=0) or
                np.any(flow.w[:,:,0]!=0) or np.any(flow.w[:,:,-1]!=0)):
                raise ValueError('persistent gas flow requires finite closed-wall MAC fields')
            if flow.max_divergence>1e-7:
                raise ValueError('persistent gas flow is not discretely divergence-free')
            self.flow=IncompressibleMAC3D.from_dict(flow.to_dict())

    @staticmethod
    def _validate_species(name):
        if name not in GASEOUS:
            raise ValueError(f'not a supported gas species: {name}')

    @property
    def cell_volume_m3(self):
        return self.dx ** 3

    def total_moles(self, species):
        self._validate_species(species)
        field = self.concentrations.get(species)
        return 0. if field is None else float(np.sum(field) * self.cell_volume_m3)

    @property
    def total_mass_kg(self):
        return sum(self.total_moles(name) * SPECIES[name][1] for name in self.concentrations)

    def elemental_moles(self):
        elements = {}
        for name in self.concentrations:
            mol = self.total_moles(name)
            for element, count in SPECIES[name][0].items():
                elements[element] = elements.get(element, 0.) + count * mol
        return elements

    def _valid_cell(self, cell):
        try:
            indices = tuple(cell)
        except TypeError as exc:
            raise ValueError('cell requires three integer indices') from exc
        if len(indices) != 3 or any(not isinstance(i, (int, np.integer)) or isinstance(i, (bool, np.bool_))
                                      or i < 0 or i >= extent for i, extent in zip(indices, self.shape)):
            raise ValueError('cell outside gas grid')
        return indices

    def deposit(self, species, cell, amount_mol):
        """Transfer moles from an external owner to one cell; caller debits it."""
        self._validate_species(species)
        cell = self._valid_cell(cell)
        amount_mol = float(amount_mol)
        if not np.isfinite(amount_mol) or amount_mol < 0:
            raise ValueError('deposit amount must be finite and nonnegative')
        if amount_mol == 0:
            return
        if species not in self.concentrations:
            self.concentrations[species] = np.zeros(self.shape, dtype=float)
        self.concentrations[species][cell] += amount_mol / self.cell_volume_m3

    def withdraw(self, species, cell, requested_mol):
        """Take up to requested moles from a single cell without overdrawing.

        The caller becomes the owner of the withdrawn quantity and is responsible
        for conserving it (e.g. transferring it to a chemical parcel).  Returns
        the *actual* withdrawn moles; this is not a boundary inflow source.
        """
        self._validate_species(species)
        cell = self._valid_cell(cell)
        requested_mol = float(requested_mol)
        if not np.isfinite(requested_mol) or requested_mol < 0:
            raise ValueError('withdraw amount must be finite and nonnegative')
        field = self.concentrations.get(species)
        if field is None or requested_mol == 0:
            return 0.
        available = float(field[cell]) * self.cell_volume_m3
        taken = min(requested_mol, available)
        if taken <= 0:
            return 0.
        # Assign rather than in-place subtract to avoid negative roundoff.
        field[cell] = max(0., (available - taken) / self.cell_volume_m3)
        return taken

    def _diffuse(self, field, seconds):
        if self.diffusion_m2_s == 0 or not np.any(field):
            return field, 0
        alpha = self.diffusion_m2_s * seconds / self.dx**2
        n = max(1, int(math.ceil(6 * alpha / .9)))
        if n > 100_000:
            raise ValueError('gas diffusion needs excessive substeps')
        factor = alpha / n
        for _ in range(n):
            delta = np.zeros_like(field)
            for axis in range(3):
                left = [slice(None)] * 3
                right = [slice(None)] * 3
                left[axis] = slice(None, -1)
                right[axis] = slice(1, None)
                left, right = tuple(left), tuple(right)
                exchange = factor * (field[left] - field[right])
                delta[left] -= exchange
                delta[right] += exchange
            field += delta
        if np.any(field < -1e-12 * max(1., float(np.max(field)))):
            raise FloatingPointError('negative gas concentration after diffusion')
        return field, n

    def step(self, flow: IncompressibleMAC3D, seconds):
        """Atomically move all species in a prescribed conservative MAC flow.

        Donor-cell 3D advection and explicit Fickian diffusion are performed
        against private arrays; no species is committed if another species
        fails to conserve or violates the finite/positivity constraints.
        Flow velocity is read-only. This is passive one-way flow coupling.
        """
        if (not isinstance(flow,IncompressibleMAC3D) or
            flow.shape!=self.shape or
            not np.isclose(flow.dx,self.dx,atol=0,rtol=1e-12)):
            raise ValueError('gas field must share MAC flow shape and pitch')
        if isinstance(seconds,(bool,np.bool_)) or not np.isfinite(seconds) or seconds<=0:
            raise ValueError('gas transport time must be positive')
        total_substeps=0
        staged={}
        for name,field in sorted(self.concentrations.items()):
            initial=float(np.sum(field)*self.cell_volume_m3)
            advected,advection_steps=flow.advect_density(field,seconds)
            mixed,diffusion_steps=self._diffuse(advected,seconds)
            final=float(np.sum(mixed)*self.cell_volume_m3)
            if (not np.isfinite(mixed).all() or np.any(mixed<0) or
                not np.isfinite(initial) or not np.isfinite(final) or
                not math.isclose(initial,final,rel_tol=2e-12,abs_tol=1e-11)):
                raise ArithmeticError('3D passive gas advection/diffusion violated molecular conservation or positivity')
            staged[name]=mixed
            total_substeps+=advection_steps+diffusion_steps
        self.concentrations.update(staged)
        return total_substeps

    def to_dict(self):
        record=dict(
            shape=list(self.shape),dx=self.dx,diffusion_m2_s=self.diffusion_m2_s,
            concentrations={name:field.tolist()
                            for name,field in self.concentrations.items()})
        if self.flow is not None:
            record['flow']=self.flow.to_dict()
        return record

    @classmethod
    def from_dict(cls, data):
        flow=(None if data.get('flow') is None else
              IncompressibleMAC3D.from_dict(data['flow']))
        return cls(data['shape'],data['dx'],
                   data.get('diffusion_m2_s',1e-5),
                   data.get('concentrations',{}),flow=flow)
