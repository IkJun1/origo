"""W04: authority-based, replayable substep-bracketed CPU body region events."""
import math

import pytest

from systema.k_mechanics.mechanics import Body
from systema.w_world.region_path import trace_region_chord
from systema.w_world.world import REGION_SIZE, World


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


def test_fast_single_substep_records_each_intermediate_chunk_with_full_time_bracket():
    w=World(781)
    w.add_body(Body('fast',(127.5,15.,500.),(1500.,0.,0.)))
    w.advance(.2,physics_step=.2)
    events=crossings(w)
    assert [(e['from_region'],e['to_region']) for e in events]==[
        ([0,0],[1,0]),([1,0],[2,0]),([2,0],[3,0])]
    assert [e['estimated_chord_fraction'] for e in events]==sorted(
        e['estimated_chord_fraction'] for e in events)
    assert all(e['spatial_precision']=='endpoint_straight_chord_estimate'
               and e['time_precision']=='physics_substep_bracket'
               and e['observed_interval_start_s']==pytest.approx(0.)
               and e['observed_interval_end_s']==pytest.approx(.2)
               for e in events)
    assert World.from_dict(w.to_dict()).to_dict()==w.to_dict()


def test_reverse_oblique_and_vertical_routes_contiguous_and_sorted():
    for start,end in [
        ((450.,15.),(127.5,15.)),
        ((300.,80.),(80.,300.)),
        ((15.,15.),(15.,300.)),
    ]:
        a=tuple(int(v//REGION_SIZE) for v in start)
        b=tuple(int(v//REGION_SIZE) for v in end)
        steps=trace_region_chord(start,end,a,b)
        assert steps[0][0]==a and steps[-1][1]==b
        assert all(x[1]==y[0] for x,y in zip(steps,steps[1:]))
        assert all(max(abs(u-v) for u,v in zip(src,dst))==1
                   for src,dst,_ in steps)
        assert [t for _,_,t in steps]==sorted(t for _,_,t in steps)
        assert all(0.<=t<=1. for _,_,t in steps)


def test_exact_corner_skips_fictional_side_tiles():
    result=trace_region_chord((127.5,127.5),(385.,385.),(0,0),(3,3))
    assert [(a,b) for a,b,_ in result]==[
        ((0,0),(1,1)),((1,1),(2,2)),((2,2),(3,3))]
    assert trace_region_chord((128.,128.),(10.,10.),(1,1),(0,0))==[
        ((1,1),(0,0),0.)]


def test_endpoint_exactly_on_boundary_obeys_floor_ownership():
    assert trace_region_chord((10.,10.),(128.,10.),(0,0),(1,0))==[
        ((0,0),(1,0),1.)]
    assert trace_region_chord((300.,10.),(128.,10.),(2,0),(1,0))==[
        ((2,0),(1,0),pytest.approx(44/172))]


def test_long_paths_replay_and_body_registration_order():
    def run(order):
        w=World(782)
        bodies={
            'z':Body('z',(127.5,15.,500.),(1500.,0.,0.)),
            'a':Body('a',(15.,127.5,500.),(0.,1500.,0.)),
        }
        for key in order:w.add_body(bodies[key])
        w.advance(.2,physics_step=.2)
        return w
    a,b=run(('z','a')),run(('a','z'))
    assert crossings(a)==crossings(b)
    assert len(crossings(a))==6

    def by_identity(w):
        snapshot=w.to_dict()
        # Mechanics serializes bodies in registration order. This test checks
        # actual per-body physics, not incidental list insertion order.
        snapshot['mechanics']['bodies'].sort(key=lambda row:row['id'])
        return snapshot

    assert by_identity(a)==by_identity(b)
    for _ in range(2):
        a.advance(.02,physics_step=.01)
        b=World.from_dict(b.to_dict())
        b.advance(.02,physics_step=.01)
        assert by_identity(a)==by_identity(b)


def test_nan_endpoint_fails_closed_instead_of_creating_fabricated_path():
    for xy in ((float('nan'),10.),(float('inf'),10.)):
        with pytest.raises(ValueError,match='nonfinite'):
            trace_region_chord((10.,10.),xy,(0,0),(1,0))


def test_open_world_boundary_exit_and_reentry_are_audited_not_discarded():
    world=World(785)
    world.add_body(Body('exit',(64*REGION_SIZE-1.,45.,500.),(50.,0.,0.)))
    world.advance(.1,physics_step=.1)
    log=[e for e in world.log if e['type']=='body_world_boundary_transition']
    assert len(log)==1
    assert log[0]['boundary_kind']=='exit'
    assert log[0]['from_region']==[63,0]
    assert log[0]['to_region'] is None
    assert log[0]['time_precision']=='physics_substep_bracket'
    assert log[0]['spatial_precision']=='endpoint_only_unresolved_boundary'
    assert log[0]['observed_interval_start_s']==pytest.approx(0.)
    assert log[0]['observed_interval_end_s']==pytest.approx(.1)
    assert crossings(world)==[]
    assert world.mechanics.bodies['exit'].position[0]>64*REGION_SIZE
    # The model currently has OPEN boundaries: the log is an honest event,
    # not a reflection, clamp, synthetic collision or fake in-world owner.
    restored=World.from_dict(world.to_dict())
    for w in (world,restored):
        w.mechanics.bodies['exit'].velocity[0]=-50.
        w.advance(.1,physics_step=.1)
    assert world.to_dict()==restored.to_dict()
    records=[e for e in world.log if e['type']=='body_world_boundary_transition']
    assert [(e['boundary_kind'],e['from_region'],e['to_region'])
            for e in records]==[
        ('exit',[63,0],None),('entry',None,[63,0])]
    assert records[1]['observed_interval_start_s']==pytest.approx(.1)
    assert records[1]['observed_interval_end_s']==pytest.approx(.2)


def test_south_edge_exit_and_reentry_do_not_invent_neighbor_regions():
    world=World(786)
    world.add_body(Body('incoming',(20.,.5,500.),(0.,-50.,0.)))
    world.advance(.1,physics_step=.1)
    world.mechanics.bodies['incoming'].velocity[1]=50.
    world.advance(.1,physics_step=.1)
    boundary=[e for e in world.log if e['type']=='body_world_boundary_transition']
    assert len(boundary)==2
    assert [e['boundary_kind'] for e in boundary]==['exit','entry']
    assert boundary[0]['from_region']==[0,0]
    assert boundary[0]['to_region'] is None
    assert boundary[1]['from_region'] is None
    assert boundary[1]['to_region']==[0,0]
    assert world.chunk_of(world.mechanics.bodies['incoming'].position)==(0,0)


def test_no_boundary_event_for_ordinary_in_bounds_motion():
    world=one_body(787)
    world.advance(.05,physics_step=.01)
    assert all(x.get('type')!='body_world_boundary_transition'
               for x in world.log)
