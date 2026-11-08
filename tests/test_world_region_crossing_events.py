"""W04: authority-based, replayable substep-bracketed CPU body region events."""
import math

import pytest

from systema.mechanics import Body
from systema.world import REGION_SIZE, World


def one_body(seed=701):
    w=World(seed)
    w.add_body(Body('probe',(REGION_SIZE-.5,2.,10.),(20.,0.,0.)))
    return w


def crossings(world):
    return [e for e in world.log if e.get('type')=='body_region_transition']


def test_actual_cpu_body_crossing_is_logged_with_correct_substep_bracket():
    w=one_body()
    w.advance(.05,physics_step=.01)
    events=crossings(w)
    assert len(events)==1
    e=events[0]
    assert e['body_id']=='probe'
    assert e['from_region']==[0,0]
    assert e['to_region']==[1,0]
    assert e['time_precision']=='physics_substep_bracket'
    assert 0. <= e['observed_interval_start_s'] < e['observed_interval_end_s'] <= .05+1e-12
    assert e['observed_interval_end_s']-e['observed_interval_start_s']==pytest.approx(.01)
    assert w.time==pytest.approx(.05)


def test_no_crossing_produces_no_region_event():
    w=World(702)
    w.add_body(Body('stationary',(20.,20.,10.)))
    w.advance(.05)
    assert crossings(w)==[]
    w.advance(0.)
    assert crossings(w)==[]


def test_diagonal_body_transition_reports_single_authoritative_destination():
    w=World(703)
    w.add_body(Body('diagonal',(REGION_SIZE-.5,REGION_SIZE-.5,10.),
                    (20.,20.,0.)))
    w.advance(.05,physics_step=.01)
    assert [(x['from_region'],x['to_region']) for x in crossings(w)]==[
        ([0,0],[1,1])]


def test_two_independent_body_registration_orders_yield_identical_journal():
    def simulate(order):
        w=World(704)
        bodies={
            'a':Body('a',(REGION_SIZE-.4,10.,20.),(20.,0.,0.)),
            'z':Body('z',(2*REGION_SIZE-.4,REGION_SIZE+10.,20.),
                     (20.,0.,0.)),
        }
        for name in order:
            w.add_body(bodies[name])
        w.advance(.05,physics_step=.01)
        return crossings(w)
    first=simulate(('a','z'))
    second=simulate(('z','a'))
    assert first==second
    assert [e['body_id'] for e in first]==['a','z']


def test_world_snapshot_and_continuation_preserves_crossing_history():
    world=one_body(705)
    world.advance(.05,physics_step=.01)
    checkpoint=world.to_dict()
    loaded=World.from_dict(checkpoint)
    assert loaded.to_dict()==checkpoint
    for _ in range(4):
        world.advance(.02,physics_step=.01)
        loaded.advance(.02,physics_step=.01)
        assert world.to_dict()==loaded.to_dict()
    assert len(crossings(world))==1


def test_rejected_invalid_duration_does_not_create_ghost_events():
    world=one_body(706)
    old=world.to_dict()
    for invalid in (math.nan,math.inf,-1.,True):
        with pytest.raises(ValueError):
            world.advance(invalid)
        assert world.to_dict()==old


def test_fast_background_rejection_cannot_fake_crossing_event():
    world=one_body(707)
    original=world.to_dict()
    with pytest.raises(ValueError,match='fast background'):
        world.advance(.05,fast_background=True)
    assert world.to_dict()==original
