"""Atomic dual-domain groundwater/surface transfers use only real owners."""
import numpy as np
import pytest

from systema.w_world.active_region_water import exchange_active_region_water as exchange
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.f_fluids.fluids import SurfaceWater


def pair(soil_left=.9, soil_right=.1, surface_left=1., surface_right=0.,
         *, soil_d=.1, surface_coeff=.1):
    surface = {
        (0, 0): SurfaceWater.flat(1, 1),
        (1, 0): SurfaceWater.flat(1, 1),
    }
    surface[(0, 0)].depth[0, 0] = surface_left
    surface[(1, 0)].depth[0, 0] = surface_right
    for tile in surface.values():
        tile.flow_coeff = surface_coeff
    soil = {
        (0, 0): SoilWaterGrid(
            np.array([[soil_left]]), np.ones((1,1)),
            hydraulic_diffusivity_m2_s=soil_d,
            atmospheric_water_m3=.4),
        (1, 0): SoilWaterGrid(
            np.array([[soil_right]]), np.ones((1,1)),
            hydraulic_diffusivity_m2_s=soil_d,
            atmospheric_water_m3=.6),
    }
    return surface, soil


def total(surface, soil):
    return sum(
        surface[k].volume_m3 + soil[k].stored_water_m3 +
        soil[k].atmospheric_water_m3 for k in surface
    )


def test_atomic_two_domain_real_water_budget_and_unchanged_atmosphere():
    surface, soil = pair()
    before = total(surface, soil)
    original = [(surface[k],soil[k]) for k in sorted(surface)]
    r=exchange(surface,soil,duration_s=.2)
    assert r['total_before_m3'] == pytest.approx(before)
    assert r['total_after_m3'] == pytest.approx(before)
    assert r['surface']['transferred_m3'] > 0.
    assert r['soil']['transferred_m3'] > 0.
    assert surface[(0,0)].depth[0,0] < 1.
    assert soil[(0,0)].water_m3[0,0] < .9
    assert soil[(0,0)].atmospheric_water_m3 == .4
    assert soil[(1,0)].atmospheric_water_m3 == .6
    assert all(s is surface[k] and t is soil[k]
               for k,(s,t) in zip(sorted(surface),original))


def test_failure_in_surface_domain_rolls_back_soil_too():
    surface, soil = pair()
    surface[(1,0)].terrain[0,0]=float('nan')
    before={k:g.water_m3.copy() for k,g in soil.items()}
    old_depth={k:g.depth.copy() for k,g in surface.items()}
    with pytest.raises(ValueError):
        exchange(surface,soil,duration_s=.2)
    for k in soil:
        assert np.array_equal(soil[k].water_m3,before[k])
        assert np.array_equal(surface[k].depth,old_depth[k])


def test_failure_in_soil_domain_rolls_back_surface_too():
    surface, soil = pair(soil_d=10.)
    before={k:g.depth.copy() for k,g in surface.items()}
    with pytest.raises(ValueError,match='CFL'):
        exchange(surface,soil,duration_s=1.)
    for k in surface:
        assert np.array_equal(surface[k].depth,before[k])


def test_mismatched_tile_owners_are_rejected_without_mutation():
    surface, soil = pair()
    before=total(surface,soil)
    with pytest.raises(ValueError,match='identical'):
        exchange(surface,{(0,0):soil[(0,0)]},duration_s=.2)
    assert total(surface,soil) == before


def test_dual_owner_replay_across_snapshot():
    surface,soil = pair()
    restored_surface={k:SurfaceWater(g.depth.copy(),g.terrain.copy(),g.dx,g.flow_coeff)
                      for k,g in surface.items()}
    restored_soil={k:SoilWaterGrid.from_dict(g.to_dict()) for k,g in soil.items()}
    assert exchange(surface,soil,duration_s=.2) == exchange(restored_surface,restored_soil,duration_s=.2)
    assert all(np.array_equal(surface[k].depth,restored_surface[k].depth)
               for k in surface)
    assert all(np.array_equal(soil[k].water_m3,restored_soil[k].water_m3)
               for k in soil)


def test_repeated_exchange_retains_mass_and_capacity():
    surface,soil=pair()
    original=total(surface,soil)
    for _ in range(40):
        exchange(surface,soil,duration_s=.01)
        assert total(surface,soil) == pytest.approx(original,rel=2e-12)
        assert all((g.water_m3>=0).all() and (g.water_m3<=g.capacity_m3).all()
                   for g in soil.values())
        assert all((g.depth>=0).all() for g in surface.values())


def test_duplicate_original_soil_or_surface_owners_rejected_before_clone():
    surface,soil=pair()
    saved=total(surface,soil)
    alias_surface=dict(surface)
    alias_surface[(1,0)]=alias_surface[(0,0)]
    with pytest.raises(ValueError,match='multiple active regions'):
        exchange(alias_surface,soil,duration_s=.2)
    alias_soil=dict(soil)
    alias_soil[(1,0)]=alias_soil[(0,0)]
    with pytest.raises(ValueError,match='multiple active regions'):
        exchange(surface,alias_soil,duration_s=.2)
    assert total(surface,soil) == saved
