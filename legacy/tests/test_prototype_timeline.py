"""Physical interaction action journal replay and fail-safe ownership."""
import pytest
from systema.i_integration.prototype_timeline import PrototypeTimeline, fingerprint
from systema.i_integration.prototype import create_living_prototype


def test_action_journal_replays_identical_bounded_living_world():
    t=PrototypeTimeline(create_living_prototype(16))
    t.apply('goal',{'animal_id':'deer_1','target_xy':[66.,66.]})
    t.apply('step',{'seconds':.05})
    t.apply('force',{'id':'stone','force':[0.,40.,30.]})
    t.apply('engrave',{'id':'log','energy_j':1e8})
    t.apply('sound',{'frequency':440.})
    t.apply('step',{'seconds':.05})
    verification=t.replay()
    assert verification['ok'] and verification['steps']==6
    assert len(t.history)==6
    assert t.sim.world.time==pytest.approx(.10)
    assert t.sim.world.debris['wood']['mass_kg']>0
    assert t.history[-1]['after_hash']==verification['final_hash']


def test_invalid_action_and_failed_physic_step_preserve_original_world():
    t=PrototypeTimeline(create_living_prototype(8))
    original=fingerprint(t.sim.to_dict())
    with pytest.raises(ValueError,match='finite'):
        t.apply('force',{'id':'stone','force':[float('nan'),0,0]})
    assert fingerprint(t.sim.to_dict())==original
    assert len(t.history)==0
    assert t.last_failure['action']=='force'
    with pytest.raises(RuntimeError,match='carbon-aware'):
        t.apply('engrave',{'id':'plant:young_tree','energy_j':1e8})
    assert fingerprint(t.sim.to_dict())==original
    assert len(t.history)==0


def test_replay_does_not_modify_authoritative_world():
    t=PrototypeTimeline(create_living_prototype(9))
    t.apply('step',{'seconds':.02})
    source=fingerprint(t.sim.to_dict())
    assert t.replay()['ok']
    assert fingerprint(t.sim.to_dict())==source


def test_action_history_fails_closed_at_capacity():
    t=PrototypeTimeline(create_living_prototype(10),max_actions=1)
    t.apply('step',{'seconds':.01})
    before=fingerprint(t.sim.to_dict())
    with pytest.raises(RuntimeError,match='full'):
        t.apply('step',{'seconds':.01})
    assert fingerprint(t.sim.to_dict())==before


def test_tampered_receipt_fails_at_exact_action_index():
    t=PrototypeTimeline(create_living_prototype(14))
    t.apply('step',{'seconds':.01})
    t.history[0]['after_hash']='00'*32
    with pytest.raises(AssertionError,match='index 0'):
        t.replay()


def test_prototype_fingerprints_are_canonical_across_key_order():
    assert fingerprint({'a':1,'b':2})==fingerprint({'b':2,'a':1})
