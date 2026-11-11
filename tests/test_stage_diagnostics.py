"""Opt-in causal tracing tests with replay and bounded memory."""
import json
import math
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.f_fluids.fluids import SurfaceWater
from systema.connections.stage_diagnostics import CouplingStageError, capture_stage_metrics


def test_trace_has_named_stages_and_finite_distinct_owners():
    sim=CoupledSimulator(World(mechanics='cpu'))   # CPU baseline: exact stage list (Chrono adds native_preflight)
    sim.water=SurfaceWater.flat(2,2,dx=1.)
    sim.water.depth[0,0]=.1
    sim.enable_stage_trace(max_entries=32,capture_replay=True)
    sim.step(.01)
    names=[r['stage'] for r in sim.stage_trace()]
    assert names[:3]==['circuit','water_soil_plants','thermal_first']
    assert 'mechanics' in names and 'contact_wear' in names
    assert all(r['ok'] for r in sim.stage_trace())
    water=[r for r in sim.stage_trace() if r['stage']=='water_soil_plants'][0]
    assert water['before']['surface_water_m3']==pytest.approx(.1)
    assert water['after']['surface_water_m3']==pytest.approx(.1)
    assert sim._stage_last_replay['world']['time']==0


def test_failures_are_labeled_with_original_exception_and_replay(tmp_path):
    sim=CoupledSimulator(World())
    sim.enable_stage_trace(capture_replay=True)
    def broken(_dt):
        raise ValueError('injected water source failure')
    sim._water_step=broken
    with pytest.raises(CouplingStageError,match='water_soil_plants') as caught:
        sim.step(.01)
    assert isinstance(caught.value.original_error,ValueError)
    assert caught.value.stage=='water_soil_plants'
    assert sim.stage_trace()[-1]['exception_type']=='ValueError'
    report=tmp_path/'trace.json'
    sim.export_stage_trace(report)
    data=json.loads(report.read_text())
    assert data['error']['stage']=='water_soil_plants'
    assert data['replay_snapshot']['world']['time']==0
    assert sim.world.time==0


def test_nonfinite_field_detected_at_exact_mutating_stage():
    sim=CoupledSimulator(World())
    sim.water=SurfaceWater.flat(2,2)
    sim.enable_stage_trace()
    def corrupt(_dt):
        sim.water.depth[1,1]=float('nan')
    sim._water_step=corrupt
    with pytest.raises(CouplingStageError) as caught:
        sim.step(.01)
    assert caught.value.stage=='water_soil_plants'
    assert isinstance(caught.value.original_error,FloatingPointError)
    assert sim._stage_last_failure['exception_type']=='FloatingPointError'


def test_ring_limit_caps_long_experiment_traces():
    sim=CoupledSimulator(World())
    sim.enable_stage_trace(max_entries=5)
    for _ in range(4):sim.step(.01)
    assert len(sim.stage_trace())==5
    assert sim.stage_trace()[-1]['stage']=='contact_wear'
    sim.disable_stage_trace()
    previous=sim.stage_trace()
    sim.step(.01)
    assert sim.stage_trace()==previous


def test_tracing_is_opt_in_and_does_not_mutate_output_schema():
    sim=CoupledSimulator(World())
    before=sim.to_dict()
    assert not sim._stage_trace_enabled
    sim.enable_stage_trace()
    assert sim.to_dict()==before
    sim.step(.01)
    assert sim.to_dict()['version']==11
    assert 'stage_trace' not in sim.to_dict()


def test_trace_rejects_invalid_ring_limit():
    sim=CoupledSimulator(World())
    with pytest.raises(ValueError):sim.enable_stage_trace(max_entries=0)
    with pytest.raises(ValueError):sim.enable_stage_trace(max_entries=True)


def test_rigid_state_nonfinite_detected_before_commit():
    from systema.k_mechanics.mechanics import Body
    sim=CoupledSimulator(World())
    b=sim.world.add_body(Body('b',[2,2,2]))
    b.velocity[0]=float('nan')
    with pytest.raises(FloatingPointError,match='nonfinite b.velocity'):
        capture_stage_metrics(sim)
