"""World-level closed passive-region transport and deterministic persistence."""
import pytest
from systema.w_world.world import World


PARAMS = dict(
    resource='tracer_kg',
    volumes_m3={(1, 1): 10., (2, 1): 10.},
    diffusivity_m2_s=1.,
    interface_area_m2=1.,
    center_spacing_m=1.,
    duration_s=1.,
)


def test_world_transport_stages_then_commits_on_calendar_day():
    world = World(91)
    world.seed_region_resource((1, 1), 'tracer_kg', 10.)
    identity = world.regional_flux
    planned = world.schedule_region_diffusion(**PARAMS)
    assert len(planned) == 1
    assert world.regional_flux is identity
    assert world.regional_flux.total('tracer_kg') == 10.
    assert world.regional_flux.current_day == 0
    world.advance_calendar(1)
    world.get_region(2, 1)
    assert world.regional_flux.current_day == 1
    assert world.regional_flux.balances[(1, 1)]['tracer_kg'] == pytest.approx(9.)
    assert world.regional_flux.balances[(2, 1)]['tracer_kg'] == pytest.approx(1.)
    assert world.regional_flux.total('tracer_kg') == pytest.approx(10.)


def test_world_diffusion_reconciles_earlier_day_before_next_plan():
    world = World(92)
    world.seed_region_resource((1, 1), 'tracer_kg', 10.)
    world.schedule_region_diffusion(**PARAMS)
    world.advance_calendar(1)
    new = world.schedule_region_diffusion(**PARAMS)
    assert world.regional_flux.current_day == 1
    assert len(new) == 1
    assert new[0].day == 1
    assert new[0].quantity == pytest.approx(.8)
    assert world.regional_flux.balances[(1, 1)]['tracer_kg'] == pytest.approx(9.)
    world.advance_calendar(1)
    world.get_region(1, 1)
    assert world.regional_flux.balances[(1, 1)]['tracer_kg'] == pytest.approx(8.2)
    assert world.regional_flux.balances[(2, 1)]['tracer_kg'] == pytest.approx(1.8)
    assert world.regional_flux.total('tracer_kg') == pytest.approx(10.)


def test_world_transport_failure_does_not_advance_or_mutate_ledger():
    world = World(93)
    world.seed_region_resource((1, 1), 'tracer_kg', 10.)
    world.schedule_region_transfer((1, 1), (2, 1), 'tracer_kg', 11., 0, 'overdraw')
    world.advance_calendar(1)
    old = world.to_dict()
    with pytest.raises(ValueError, match='insufficient'):
        world.schedule_region_diffusion(**PARAMS)
    assert world.to_dict() == old


def test_world_transport_cfl_failure_is_transactional():
    world = World(94)
    world.seed_region_resource((1, 1), 'tracer_kg', 10.)
    old = world.to_dict()
    with pytest.raises(ValueError, match='CFL'):
        world.schedule_region_diffusion(**{**PARAMS, 'duration_s': 20.})
    assert world.to_dict() == old


def test_checkpoint_replay_and_observer_visit_order_leave_flux_identical():
    world = World(95)
    world.seed_region_resource((1, 1), 'tracer_kg', 10.)
    world.schedule_region_diffusion(**PARAMS)
    world.advance_calendar(1)
    saved = world.to_dict()
    first = World.from_dict(saved)
    second = World.from_dict(saved)
    first.get_region(1, 1)
    first.get_region(2, 1)
    second.get_region(2, 1)
    second.get_region(1, 1)
    assert first.regional_flux.to_dict() == second.regional_flux.to_dict()
    assert first.regional_flux.to_dict() == World.from_dict(first.to_dict()).regional_flux.to_dict()
