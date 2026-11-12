"""Reject invalid physical inputs before any owner or diagnostic is changed."""
import copy
import math

import numpy as np
import pytest

from systema.c_chemistry.chemistry import Mixture, Reactor
from systema.f_fluids.fluids import SurfaceWater
from systema.i_integration.scene import create_demo


@pytest.mark.parametrize('dt', [math.nan, math.inf, -math.inf, -1., 0., True, np.bool_(False)])
def test_coupled_step_invalid_duration_preserves_all_owners(dt):
    sim=create_demo()
    sim.enable_stage_trace()
    before=sim.to_dict()
    trace=sim.stage_trace()
    with pytest.raises(ValueError):
        sim.step(dt)
    assert sim.to_dict()==before
    assert sim.stage_trace()==trace


@pytest.mark.parametrize('substeps', [0, -1, 1.5, math.nan, math.inf, True, np.bool_(True)])
def test_coupled_step_invalid_substeps_cannot_advance_other_fields(substeps):
    sim=create_demo()
    before=sim.to_dict()
    with pytest.raises(ValueError):
        sim.step(.01,mechanics_substeps=substeps)
    assert sim.to_dict()==before


@pytest.mark.parametrize('kwargs', [
    {'seconds': x} for x in (math.nan, math.inf, -math.inf, -1., True)
]+[{'seconds': .01, 'dt': x} for x in (math.nan, math.inf, -1., 0., True, 1e-320)])
def test_coupled_advance_invalid_horizon_preserves_state(kwargs):
    sim=create_demo()
    before=sim.to_dict()
    with pytest.raises(ValueError):
        sim.advance(**kwargs)
    assert sim.to_dict()==before


@pytest.mark.parametrize('method', ['step', 'advance'])
def test_coupled_world_clock_overflow_precedes_field_mutation(method):
    sim=create_demo()
    sim.world.time=1e308
    before=sim.to_dict()
    with pytest.raises(ValueError,match='clock'):
        getattr(sim,method)(1e308)
    assert sim.to_dict()==before


@pytest.mark.parametrize('kwargs', [{'seconds': True}, {'seconds': .01, 'dt': np.bool_(True)}])
def test_transactional_batch_rejects_boolean_durations(kwargs):
    sim=create_demo()
    before=sim.to_dict()
    with pytest.raises(ValueError):
        sim.transactional_advance(**kwargs)
    assert sim.to_dict()==before


@pytest.mark.parametrize('dt', [math.nan, math.inf, -math.inf, -1., True])
def test_water_invalid_duration_never_changes_depth(dt):
    water=SurfaceWater([[1.,0.]],[[0.,0.]])
    before=water.depth.copy()
    with pytest.raises(ValueError):
        water.step(dt)
    assert np.array_equal(water.depth,before)


@pytest.mark.parametrize('rate,dt', [(math.nan,1.),(math.inf,1.),(-1.,1.),(.1,-1.),(.1,math.nan),(.1,math.inf)])
def test_invalid_rain_preserves_inventory(rate,dt):
    water=SurfaceWater.flat(2,2)
    with pytest.raises(ValueError):
        water.rain(rate,dt)
    assert water.volume_m3==0.


def test_rain_overflow_is_rejected_before_mutation():
    water=SurfaceWater.flat(2,2)
    with pytest.raises(ValueError,match='overflow'):
        water.rain(1e308,1e308)
    assert water.volume_m3==0.


@pytest.mark.parametrize('changes', [
    {'depth': [[math.nan]]}, {'terrain': [[math.inf]]},
    {'dx': math.nan}, {'flow_coeff': math.nan}, {'flow_coeff': -1.},
])
def test_invalid_water_grid_is_rejected_at_construction(changes):
    values=dict(depth=[[0.]],terrain=[[0.]],dx=1.,flow_coeff=.45)
    values.update(changes)
    with pytest.raises(ValueError):
        SurfaceWater(**values)


@pytest.mark.parametrize('temp,dt', [
    (t,1.) for t in (math.nan,math.inf,-math.inf,0.,-1.,True)
]+[(800.,t) for t in (math.nan,math.inf,-math.inf,-1.,True)])
def test_invalid_reactor_input_cannot_consume_matter_or_create_heat(temp,dt):
    mixture=Mixture({'C':1.,'O2':1.})
    before=copy.deepcopy(mixture)
    with pytest.raises(ValueError):
        Reactor().step(mixture,temp,dt)
    assert mixture==before


def test_zero_duration_and_valid_restart_keep_existing_semantics():
    sim=create_demo()
    before=sim.to_dict()
    sim.advance(0.)
    assert sim.to_dict()==before
    sim.water.step(0.)
    assert sim.to_dict()==before
    mixture=Mixture({'C':1.,'O2':1.})
    assert Reactor().step(mixture,800.,0.)==[]
    assert mixture.moles=={'C':1.,'O2':1.}
    restored=type(sim).from_dict(before)
    sim.advance(.02,dt=.01)
    restored.advance(.02,dt=.01)
    assert sim.to_dict()==restored.to_dict()
