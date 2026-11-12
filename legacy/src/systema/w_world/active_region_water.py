"""Atomic active-tile surface + pore-water boundary exchange.

Unlike two sequential in-place calls, both independent domain solvers run
against cloned candidate owners. All physical water is then committed in one
operation after a paired closed-mass check; if either solver rejects the
step, no authoritative owner is modified.

The caller must schedule this operation with local rain/infiltration/plant
exchange and the global simulation clock. This is NOT a complete World
tile activation controller or Darcy/Richards groundwater model.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.f_fluids.fluids import SurfaceWater
from systema.w_world.soil_boundary_transport import exchange_soil_region_boundaries
from systema.w_world.surface_boundary_transport import exchange_surface_region_boundaries


def exchange_active_region_water(
    surface_grids: Mapping[tuple[int, int], SurfaceWater],
    soil_grids: Mapping[tuple[int, int], SoilWaterGrid],
    *, duration_s: float, trace_faces: bool = False,
) -> dict:
    """Move only existing water, with atomic commit across both tile owners.

    This operation preserves each owner's atmosphere stock (unchanged),
    limits each soil cell to finite pore capacity, and leaves local plant
    carbon, snow and runoff routing for the owner of the global timestep.
    """
    if type(trace_faces) is not bool:
        raise ValueError('trace_faces must be boolean')
    if (not isinstance(surface_grids, Mapping) or
            not isinstance(soil_grids, Mapping) or not surface_grids or
            set(surface_grids) != set(soil_grids)):
        raise ValueError('surface and soil tile ownership must have identical region keys')

    candidate_surface = {}
    candidate_soil = {}
    seen_surface = set()
    seen_soil = set()
    pitch = None
    for key in surface_grids:
        surface = surface_grids[key]
        soil = soil_grids[key]
        if not isinstance(surface, SurfaceWater) or not isinstance(soil, SoilWaterGrid):
            raise ValueError('wrong regional surface/soil owner type')
        if id(surface) in seen_surface or id(soil) in seen_soil:
            raise ValueError('a water owner cannot be assigned to multiple active regions')
        seen_surface.add(id(surface))
        seen_soil.add(id(soil))
        if soil.water_m3.shape != surface.depth.shape:
            raise ValueError('incompatible soil and surface-water grid shapes')
        candidate_surface[key] = SurfaceWater(
            surface.depth.copy(), surface.terrain.copy(), surface.dx,
            surface.flow_coeff)
        candidate_soil[key] = SoilWaterGrid.from_dict(soil.to_dict())
        if pitch is None:
            pitch = float(surface.dx)

    assert pitch is not None
    initial_water = math.fsum(
        surface_grids[k].volume_m3 + soil_grids[k].stored_water_m3 +
        soil_grids[k].atmospheric_water_m3 for k in surface_grids
    )
    # Keep both sets of changes private until every domain succeeds.
    soil_report = exchange_soil_region_boundaries(
        candidate_soil, cell_pitch_m=pitch, duration_s=duration_s,
        trace_faces=trace_faces)
    surface_report = exchange_surface_region_boundaries(
        candidate_surface, duration_s=duration_s,trace_faces=trace_faces)

    final_water = math.fsum(
        candidate_surface[k].volume_m3 + candidate_soil[k].stored_water_m3 +
        candidate_soil[k].atmospheric_water_m3 for k in candidate_surface
    )
    if (not math.isfinite(initial_water) or not math.isfinite(final_water) or
            not math.isclose(initial_water, final_water, rel_tol=2e-12,
                             abs_tol=1e-11)):
        raise ArithmeticError('cross-region combined water budget failed')

    # No changes to tile object identity or separate local atmospheric stock.
    for key in candidate_surface:
        surface_grids[key].depth = candidate_surface[key].depth
        soil_grids[key].water_m3 = candidate_soil[key].water_m3
    return dict(total_before_m3=initial_water,
                total_after_m3=final_water,
                surface=surface_report, soil=soil_report)
