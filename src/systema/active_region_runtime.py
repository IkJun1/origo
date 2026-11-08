"""CPU World-clock integration for persistent active regional 2D/3D fields.

This is a small, strict owner of World+active field snapshots. It keeps ONE
authoritative World.time and atomically commits a shared boundary exchange
and a real CPU World.advance. The separate regional grid owners are saved in
the same archive as the World, avoiding an untracked second persistence path.

This does not synchronize dormant regions, native-engine internal states,
global ecology groundwater_m or full high-fidelity multiphysics.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Mapping

from .active_region_fields import exchange_active_region_fields
from .ecohydrology import SoilWaterGrid
from .field_solvers import HeatField3D
from .fluids import SurfaceWater
from .gas_transport import GasSpeciesField3D
from .world import World


class ActiveRegionFieldWorld:
    """A candidate-committed CPU World with explicitly owned active region fields."""

    def __init__(self, world: World,
                 surface_tiles: Mapping[tuple[int, int], SurfaceWater],
                 soil_tiles: Mapping[tuple[int, int], SoilWaterGrid],
                 heat_tiles: Mapping[tuple[int, int], HeatField3D],
                 gas_tiles: Mapping[tuple[int, int], GasSpeciesField3D] | None = None):
        if not isinstance(world, World):
            raise ValueError('expected World as authoritative clock/physics owner')
        if world._native_runtime is not None:
            raise ValueError('native mechanics state is not snapshot-capable in this runtime')
        if world._topology_guards or world._geometry_edit_guards:
            raise ValueError('World contains live external ownership guards that cannot be snapshotted')
        if (not isinstance(surface_tiles, Mapping) or
            not isinstance(soil_tiles, Mapping) or
            not isinstance(heat_tiles, Mapping) or
            not surface_tiles or
            not (set(surface_tiles)==set(soil_tiles)==set(heat_tiles))):
            raise ValueError('active region field ownership sets must match')
        self.world=world
        self.surface_tiles=dict(surface_tiles)
        self.soil_tiles=dict(soil_tiles)
        self.heat_tiles=dict(heat_tiles)
        if gas_tiles is not None and (not isinstance(gas_tiles, Mapping) or
                                      set(gas_tiles) != set(surface_tiles)):
            raise ValueError('gas tiles must share the exact active region keys')
        self.gas_tiles=None if gas_tiles is None else dict(gas_tiles)

    def advance(self, seconds: float, *, physics_step: float = 1./120.,
                local_transport: bool = False) -> dict:
        """Step active region fields and World under ONE all-or-nothing commit.

        Caller must not advance this World instance independently between
        steps. When a move or arithmetic error is found, the wrapper retains
        its exact previous World, tiles and authoritative clock. CPU body
        mechanics still advances through the real World.advance path.
        """
        if self.world._native_runtime is not None:
            raise RuntimeError('native engine internals cannot be cloned atomically')
        if self.world._topology_guards or self.world._geometry_edit_guards:
            raise RuntimeError('live external ownership guards cannot be cloned atomically')
        if type(local_transport) is not bool:
            raise ValueError('local transport switch must be boolean')
        candidate=type(self).from_dict(self.to_dict())
        first_local=second_local=None
        if local_transport and seconds>0:
            from .local_region_fields import integrate_local_region_fields
            first_local=integrate_local_region_fields(
                candidate.surface_tiles,candidate.soil_tiles,
                candidate.heat_tiles,duration_s=seconds/2.,
                gas=candidate.gas_tiles)
        report=exchange_active_region_fields(
            candidate.surface_tiles,candidate.soil_tiles,candidate.heat_tiles,
            duration_s=seconds,gas_grids=candidate.gas_tiles)
        if local_transport and seconds>0:
            second_local=integrate_local_region_fields(
                candidate.surface_tiles,candidate.soil_tiles,
                candidate.heat_tiles,duration_s=seconds/2.,
                gas=candidate.gas_tiles)
        before=self.world.time
        candidate.world.advance(seconds,physics_step=physics_step)
        # One commit after both domain exchange and CPU mechanics succeeded.
        self.world=candidate.world
        self.surface_tiles=candidate.surface_tiles
        self.soil_tiles=candidate.soil_tiles
        self.heat_tiles=candidate.heat_tiles
        self.gas_tiles=candidate.gas_tiles
        result=dict(world_time_before_s=before,
                    world_time_after_s=self.world.time,
                    boundary=report)
        if local_transport:
            result['local_half_steps']=(first_local,second_local)
            result['operator_split']='local-half / region-face / local-half'
        return result

    def to_dict(self) -> dict:
        tiles=[]
        for x,y in sorted(self.surface_tiles):
            s=self.surface_tiles[(x,y)]
            tiles.append(dict(
                x=x,y=y,
                surface=dict(depth=s.depth.tolist(),
                             terrain=s.terrain.tolist(),
                             dx=s.dx,flow_coeff=s.flow_coeff),
                soil=self.soil_tiles[(x,y)].to_dict(),
                heat=self.heat_tiles[(x,y)].to_dict(),
                **({} if self.gas_tiles is None else
                   {'gas':self.gas_tiles[(x,y)].to_dict()})))
        return dict(version=1 if self.gas_tiles is None else 2,
                    world=self.world.to_dict(),active_tiles=tiles)

    @classmethod
    def from_dict(cls, record: dict) -> ActiveRegionFieldWorld:
        if not isinstance(record,dict) or record.get('version') not in (1,2):
            raise ValueError('unsupported active-region snapshot version')
        world=World.from_dict(record['world'])
        surface={}
        soil={}
        heat={}
        gas={}
        for tile in record['active_tiles']:
            key=(tile['x'],tile['y'])
            if key in surface:
                raise ValueError('duplicate active region in snapshot')
            s=tile['surface']
            surface[key]=SurfaceWater(s['depth'],s['terrain'],s['dx'],s['flow_coeff'])
            soil[key]=SoilWaterGrid.from_dict(tile['soil'])
            heat[key]=HeatField3D.from_dict(tile['heat'])
            if record['version']==2:
                gas[key]=GasSpeciesField3D.from_dict(tile['gas'])
        return cls(world,surface,soil,heat,
                   None if record['version']==1 else gas)

    def save(self, path: str | Path) -> str:
        target=Path(path)
        target.parent.mkdir(parents=True,exist_ok=True)
        stage=target.with_suffix(target.suffix+'.tmp')
        stage.write_text(json.dumps(self.to_dict(),separators=(',',':')),
                         encoding='utf-8')
        stage.replace(target)
        return str(target)

    @classmethod
    def load(cls, path: str | Path) -> ActiveRegionFieldWorld:
        return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))
