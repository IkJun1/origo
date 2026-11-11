"""World checkpoint metadata must be snapshot-isolated across failed trials."""
import copy
from systema.w_world.world import World


def seeded_world():
    w=World(731)
    w.log.append({'type':'regional_flux_transfer',
                  'source_region':[0,0],'target_region':[1,0],
                  'quantity':.4,'data':{'species':['O2']}})
    # Region events must include authoritative x/y/day coordinates.
    # Register the region first, then add an upcoming correctly typed event.
    region=w.get_region(0,0)
    w.region_events.append({'x':0,'y':0,'day':1,
                            'kind':'rain','targets':[[0,0]]})
    w.debris['rock']={'sizes':[.1,.2],'owner':{'region':[0,0]}}
    region.events.append({'kind':'fire','intensity':[.2,.3]})
    return w


def test_world_snapshot_unchanged_by_mutation_of_original():
    w=seeded_world()
    snapshot=w.to_dict()
    frozen=copy.deepcopy(snapshot)
    w.log[0]['data']['species'].append('CO2')
    w.region_events[0]['targets'][0][0]=12
    w.debris['rock']['sizes'].append(99.)
    w.get_region(0,0).events[0]['intensity'].append(9.)
    assert snapshot==frozen
    assert w.to_dict()!=snapshot


def test_snapshot_and_authority_untouched_by_mutation_of_candidate():
    w=seeded_world()
    source=w.to_dict()
    frozen=copy.deepcopy(source)
    candidate=World.from_dict(source)
    candidate.log.append({'type':'uncommitted'})
    candidate.log[0]['data']['species'].append('CO2')
    candidate.region_events[0]['targets'][0][0]=51
    candidate.debris['rock']['sizes'].append(9.)
    candidate.get_region(0,0).events[0]['intensity'].append(9.)
    assert w.to_dict()==frozen
    assert source==frozen
    assert len(w.log)==1
    assert len(candidate.log)==2


def test_failed_and_successful_candidates_do_not_share_nested_state():
    w=seeded_world()
    before=w.to_dict()
    failed=World.from_dict(before)
    accepted=World.from_dict(before)
    failed.log.append({'type':'failed-CFL-attempt'})
    failed.region_events.append({'x':0,'y':0,'day':1,'kind':'uncommitted'})
    failed.debris['rock']['sizes'][0]=111.
    failed.get_region(0,0).events.append({'kind':'failed'})
    accepted.log.append({'type':'accepted'})
    assert len(failed.log)==2 and len(accepted.log)==2
    assert failed.log[-1]['type']=='failed-CFL-attempt'
    assert accepted.log[-1]['type']=='accepted'
    assert len(accepted.region_events)==len(w.region_events)
    assert accepted.debris==w.debris
    assert accepted.get_region(0,0).events==w.get_region(0,0).events
    assert w.to_dict()==before
