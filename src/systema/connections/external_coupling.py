"""Adapters for optional scientific libraries (not required by CPU baseline).

API signatures are taken from the official package documentation and injected
interfaces are unit-tested with fakes. Native engine calls require a separate
integration smoke test on the actual installed versions. Import is lazy.
"""
from __future__ import annotations
from dataclasses import dataclass
import importlib
import numpy as np


class BackendUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class CouplingMesh:
    name:str
    coordinates:np.ndarray
    def __post_init__(self):
        x=np.asarray(self.coordinates,dtype=np.float64)
        if x.ndim!=2 or x.shape[1] not in (2,3) or len(x)==0 or not np.isfinite(x).all():
            raise ValueError('mesh requires finite Nx2 or Nx3 coordinates')
        object.__setattr__(self,'coordinates',x)


class PreciceCoupler:
    """Finite data-exchange participant with implicit-step rollback support.

    Each callback receives (dt, {data_name: ndarray}) and returns named write
    arrays.  ``checkpoint`` must return a deep/immutable simulation state and
    ``restore`` must undo ALL local state changes on a rejected iteration.
    """
    def __init__(self,participant_name,config_xml,mesh:CouplingMesh,
                 read_fields=(),write_fields=(),participant=None):
        if participant is None:
            try:precice=importlib.import_module('precice')
            except ImportError as exc:raise BackendUnavailable('install pyprecice; preCICE C++ library also needed') from exc
            participant=precice.Participant(participant_name,str(config_xml),0,1)
        self.participant=participant;self.mesh=mesh
        self.vertex_ids=np.asarray(participant.set_mesh_vertices(mesh.name,mesh.coordinates))
        self.read_fields=tuple(read_fields);self.write_fields=tuple(write_fields)
        self.initialized=False
    def initialize(self):
        if self.initialized:raise RuntimeError('already initialized')
        self.participant.initialize();self.initialized=True
    def step_window(self,target_dt,advance_local,checkpoint,restore,max_iterations=30):
        if not self.initialized:raise RuntimeError('initialize first')
        p=self.participant
        iterations=0;accepted=0
        saved=None
        remaining=float(target_dt)
        while remaining>1e-12 and p.is_coupling_ongoing():
            iterations+=1
            if iterations>max_iterations:raise RuntimeError('coupling did not converge in iteration limit')
            dt=min(remaining,float(p.get_max_time_step_size()))
            if dt<=0:raise RuntimeError('invalid external dt')
            if p.requires_writing_checkpoint():saved=checkpoint()
            reads={k:np.asarray(p.read_data(self.mesh.name,k,self.vertex_ids,dt)) for k in self.read_fields}
            writes=advance_local(dt,reads)
            for k in self.write_fields:
                if k not in writes:raise ValueError(f'missing coupled field {k}')
                data=np.asarray(writes[k],dtype=np.float64)
                if data.shape[0]!=len(self.vertex_ids):raise ValueError('coupling data vertex mismatch')
                p.write_data(self.mesh.name,k,self.vertex_ids,data)
            p.advance(dt)
            if p.requires_reading_checkpoint():
                if saved is None:raise RuntimeError('external implicit iteration requested checkpoint without save')
                restore(saved)
                continue
            # Explicit/accepted step only. In implicit coupling, a complete
            # time window implies accepted iteration; partial subcycling also
            # advances local physical time by dt.
            accepted+=dt
            remaining-=dt
        return dict(accepted_seconds=accepted,iterations=iterations)
    def close(self):
        if self.initialized:self.participant.finalize();self.initialized=False


class CanteraClosedGas:
    """Ideal-gas constant-volume closed reactor using Cantera kinetics.

    Native package/model files are required.  This intentionally does NOT
    model heterogeneous solid chemistry (wood, silicates, slag, ore, etc.).
    The mechanism must contain every requested species.  Mechanism generation
    via RMG-Py is an offline workflow and is NOT substituted at runtime.
    """
    def __init__(self,mechanism='gri30.yaml',temperature_k=900.,pressure_pa=101325.,
                 composition='CH4:1,O2:2,N2:7.52',volume_m3=1.,ct_module=None):
        if ct_module is None:
            try:ct_module=importlib.import_module('cantera')
            except ImportError as exc:raise BackendUnavailable('install Cantera, e.g. conda-forge::cantera') from exc
        if volume_m3<=0:raise ValueError('reactor volume must be positive')
        self.ct=ct_module
        gas=ct_module.Solution(mechanism)
        gas.TPX=temperature_k,pressure_pa,composition
        self.reactor=ct_module.IdealGasReactor(gas,energy='on',volume=volume_m3)
        self.network=ct_module.ReactorNet([self.reactor])
        self.start_mass=float(self.reactor.mass)
    def advance(self,seconds):
        if seconds<0:raise ValueError('negative time')
        self.network.advance(self.network.time+seconds)
        gas=self.reactor.thermo
        return dict(time_s=float(self.network.time),temperature_k=float(gas.T),
                    pressure_pa=float(gas.P),mass_kg=float(self.reactor.mass),
                    relative_mass_error=abs(self.reactor.mass-self.start_mass)/max(self.start_mass,1e-30),
                    species_mole_fractions={k:float(v) for k,v in zip(gas.species_names,gas.X) if v>1e-10})
