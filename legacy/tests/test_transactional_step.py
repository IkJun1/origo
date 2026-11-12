"""Copy-on-write cross-domain stage simulation with explicit commit ownership."""
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import TransactionFailure
from systema.k_mechanics.mechanics import Body


def make_system():
    w=World(22);w.enable_terrain(amplitude_m=.5)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(6,6),2.,initial_depth_m=.02)
    sim.register_terrain_soil()
    sim.register_local_plants(10.)
    sim.add_local_plant('plant','shrub',(2,2),.5)
    return sim


def test_successful_step_candidate_preserves_original_and_matches_direct_step():
    sim=make_system()
    before=sim.to_dict()
    candidate=sim.transactional_step(2.)
    assert sim.to_dict()==before
    assert candidate is not sim and candidate.world is not sim.world
    assert candidate.world.time==pytest.approx(2.)
    assert candidate.diagnostics.steps==1
    assert candidate.stage_trace()[-1]['stage']=='contact_wear'
    reference=CoupledSimulator.from_dict(before)
    reference.step(2.)
    assert candidate.to_dict()==reference.to_dict()


def test_failed_thermal_stage_keeps_all_original_world_inventory():
    sim=make_system()
    sim.thermal_edges.append(('unknown','missing',100.))
    before=sim.to_dict()
    with pytest.raises(TransactionFailure) as ex:
        sim.transactional_step(1.)
    failure=ex.value
    assert failure.stage=='thermal_first'
    assert failure.trace[-1]['stage']=='thermal_first'
    assert failure.replay_snapshot==before
    assert sim.to_dict()==before


def test_candidate_can_be_chained_without_original_mutation():
    original=make_system()
    snapshot=original.to_dict()
    candidate=original.transactional_step(.01)
    next_candidate=candidate.transactional_step(.01)
    assert original.to_dict()==snapshot
    assert candidate.world.time==pytest.approx(.01)
    assert next_candidate.world.time==pytest.approx(.02)


def test_invalid_preflight_does_not_modify_original():
    sim=make_system()
    before=sim.to_dict()
    with pytest.raises(ValueError):
        sim.transactional_step(.01,trace_entries=0)
    assert sim.to_dict()==before


def test_native_runtime_is_not_silently_replayed():
    sim=make_system()
    sim.world._native_runtime=object()
    with pytest.raises(RuntimeError,match='native'):
        sim.transactional_step(.01)


def test_custom_native_runtime_rejected_without_cloning():
    from types import SimpleNamespace
    sim=make_system()
    sim.world._native_runtime=SimpleNamespace(_default_chrono=False)
    with pytest.raises(RuntimeError,match='custom native'):
        sim.transactional_step(.01,native_contact_mode='observe_only')
