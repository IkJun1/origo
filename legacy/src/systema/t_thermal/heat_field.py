"""Local 3D finite-volume heat conduction field (moved from field_solvers)."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from systema.units import _array3
from systema.f_fluids.mac_fluid import IncompressibleMAC3D   # heat advection by a MAC flow
@dataclass
class HeatField3D:
    """Conservative face-wise heat conduction; optional limited passive heat advection.

    density [kg/m3], cp [J/(kg K)], conductivity [W/(m K)], dx [m].
    Internal energy is sum(rho * cp * dx**3 * T). Radiative and phase terms
    can later be supplied by conservative energy exchange through add_heat_j().
    """
    temperature: np.ndarray
    density: np.ndarray
    cp: np.ndarray
    conductivity: np.ndarray
    dx: float
    def __post_init__(self):
        self.temperature=_array3(self.temperature,'temperature',positive=True)
        self.density=_array3(self.density,'density',positive=True)
        self.cp=_array3(self.cp,'cp',positive=True)
        self.conductivity=_array3(self.conductivity,'conductivity',positive=True)
        if self.dx<=0 or not np.isfinite(self.dx):raise ValueError('invalid cell pitch')
        if any(a.shape!=self.temperature.shape for a in (self.density,self.cp,self.conductivity)):
            raise ValueError('inconsistent field shapes')
    @property
    def capacity(self):return self.density*self.cp*self.dx**3
    @property
    def energy_j(self):return float(np.sum(self.temperature*self.capacity))
    def add_heat_j(self,energy_j):
        e=_array3(energy_j,'heat sources')
        if e.shape!=self.temperature.shape:raise ValueError('heat source shape mismatch')
        self.temperature+=e/self.capacity
        if np.any(self.temperature<=0):raise ValueError('negative absolute temperature')
    def add_cell_heat_j(self, cell, energy_j):
        """Add a localized energy source/sink to a single fixed-volume cell.

        This accounts for *sensible* heat only, not reaction-species enthalpy or
        advection. The transfer must be paired with a caller-owned energy debit
        or an identified external chemical energy source.
        """
        try:
            indices = tuple(cell)
        except TypeError as exc:
            raise ValueError('heat cell requires three integer indices') from exc
        if len(indices) != 3 or any(not isinstance(i, (int, np.integer))
                                    or isinstance(i, (bool, np.bool_))
                                    or i < 0 or i >= n
                                    for i, n in zip(indices, self.temperature.shape)):
            raise ValueError('heat cell outside grid')
        energy_j = float(energy_j)
        if not np.isfinite(energy_j):
            raise ValueError('cell heat must be finite')
        resulting = self.temperature[indices] + energy_j / self.capacity[indices]
        if not np.isfinite(resulting) or resulting <= 0:
            raise ValueError('heat exchange produces invalid absolute temperature')
        self.temperature[indices] = resulting

    def advect_sensible_heat(self, flow, seconds):
        """Conservative passive sensible heat transport in a *uniform-capacity* gas.

        Reuses the MAC donor-cell fluxes to move energy density [J/m3]. Fixed
        rho*cp is required; treating nonuniform fixed cells as advected gas
        would be thermodynamically inconsistent. No pressure work, compressible
        heating, or species-specific enthalpy is modeled. The flow itself is
        unaffected, so this is one-way coupling only.
        """
        if not isinstance(flow, IncompressibleMAC3D) or flow.shape != self.temperature.shape or not np.isclose(flow.dx, self.dx, atol=0, rtol=1e-12):
            raise ValueError('heat advection requires aligned MAC flow grid')
        if not np.isfinite(seconds) or seconds <= 0:
            raise ValueError('heat advection time must be positive')
        capacity_density = self.density * self.cp
        if not np.allclose(capacity_density, capacity_density.flat[0], atol=0., rtol=1e-12):
            raise ValueError('passive heat advection requires uniform volumetric heat capacity')
        if flow.max_divergence > 1e-8:
            raise ValueError('heat advection requires divergence-free MAC velocity')
        energy_density, steps = flow.advect_density(self.temperature * capacity_density, seconds)
        candidate = energy_density / capacity_density
        if not np.isfinite(candidate).all() or np.any(candidate <= 0):
            raise FloatingPointError('heat transport produced invalid temperature')
        self.temperature[:] = candidate
        return steps

    def step(self,seconds:float):
        if seconds<=0:raise ValueError('seconds must be positive')
        # For every face, the exact same transferred energy is subtracted from
        # the donor and added to the receiving cell.  The per-cell outgoing
        # conductance determines an explicit monotonicity/stability time bound.
        edges=[];total_g=np.zeros_like(self.temperature)
        for axis in range(3):
            a=[slice(None)]*3;b=[slice(None)]*3
            a[axis]=slice(None,-1);b[axis]=slice(1,None)
            a=tuple(a);b=tuple(b)
            ka=self.conductivity[a];kb=self.conductivity[b]
            g=2*ka*kb/(ka+kb)*self.dx  # harmonic interface k * A/dx
            edges.append((a,b,g))
            total_g[a]+=g;total_g[b]+=g
        positive=total_g>0
        safe=float(np.min(self.capacity[positive]/total_g[positive])) if np.any(positive) else seconds
        substeps=max(1,int(np.ceil(seconds/(.9*safe))))
        if substeps>1_000_000:raise ValueError('thermal stability requires excessive substeps')
        dt=seconds/substeps
        for _ in range(substeps):
            delta=np.zeros_like(self.temperature)
            for a,b,g in edges:
                q=dt*g*(self.temperature[a]-self.temperature[b])
                delta[a]-=q;delta[b]+=q
            self.temperature+=delta/self.capacity
        return substeps
    def to_dict(self):
        return dict(temperature=self.temperature.tolist(),density=self.density.tolist(),
                    cp=self.cp.tolist(),conductivity=self.conductivity.tolist(),dx=self.dx)
    @classmethod
    def from_dict(cls,data):return cls(**data)
