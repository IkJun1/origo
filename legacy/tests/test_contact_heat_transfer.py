"""Measured discrete-contact kinetic losses pay actual body heat, or remain unresolved."""
import copy
import math
import numpy as np
import pytest
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.connections.transaction import TransactionFailure
from systema.w_world.world import World


def ground(share=None):
    w=World(971)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=0.
    w.add_body(Body('impact',(64.,64.,.105),velocity=(0.,0.,-3.),
                    radius=.1,mass=2.,material='iron'))
    sim=CoupledSimulator(w)
    sim.register_thermal('impact',area=0.)
    if share is not None:
        sim.register_contact_heat('impact',share)
    return sim


def pair(share_a=.4,share_b=.6):
    w=World(972)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=-100.
    w.add_body(Body('a',(64.,64.,3.),velocity=(10.,0.,0.),
                    mass=1.,radius=.1,material='iron'))
    w.add_body(Body('b',(64.25,64.,3.),mass=1.,radius=.1,material='iron'))
    sim=CoupledSimulator(w)
    for key in ('a','b'):sim.register_thermal(key,area=0.)
    sim.register_contact_heat('a',share_a)
    sim.register_contact_heat('b',share_b)
    return sim


def test_ground_contact_body_heat_and_unresolved_remainder_close_energy():
    sim=ground(.35)
    k0=sim.world.mechanics.kinetic_energy()
    h0=sim.thermal['impact'].energy_j
    sim.step(.01,mechanics_substeps=1)
    m=sim.world.mechanics
    heat=sim.thermal['impact'].energy_j-h0
    loss=m.contact_dissipation_j
    assert loss>0.
    assert m.last_contacts[0].dissipated_energy_j==pytest.approx(loss,abs=1e-10)
    assert m.last_contacts[0].heat_processed
    assert heat==pytest.approx(.35*loss,abs=1e-9)
    assert m.contact_thermalized_j==pytest.approx(heat,abs=1e-9)
    assert m.unresolved_contact_dissipation_j==pytest.approx(.65*loss,abs=1e-9)
    assert m.kinetic_energy()+heat+m.unresolved_contact_dissipation_j==pytest.approx(
        k0,abs=1e-8)
    assert m.bodies['impact'].temperature==sim.thermal['impact'].temp_k
    events=[e for e in sim.world.log if e.get('type')=='contact_heat_transfer']
    assert len(events)==1
    assert events[0]['quantity_j']==pytest.approx(heat,abs=1e-9)
    assert events[0]['other_body_id'] is None
    assert events[0]['observed_interval_start_s']==0.
    assert events[0]['observed_interval_end_s']==pytest.approx(.01)


def test_two_body_heat_shares_never_double_spend_one_collision():
    sim=pair()
    m=sim.world.mechanics
    initial_k=m.kinetic_energy()
    initial_p=m.momentum().copy()
    initial={name:sim.thermal[name].energy_j for name in ('a','b')}
    sim.step(.01,mechanics_substeps=1)
    loss=m.contact_dissipation_j
    assert loss>0
    a=sim.thermal['a'].energy_j-initial['a']
    b=sim.thermal['b'].energy_j-initial['b']
    assert a==pytest.approx(.4*loss,abs=1e-9)
    assert b==pytest.approx(.6*loss,abs=1e-9)
    assert m.contact_thermalized_j==pytest.approx(loss,abs=1e-9)
    assert m.unresolved_contact_dissipation_j==pytest.approx(0.,abs=1e-9)
    assert m.kinetic_energy()+a+b==pytest.approx(initial_k,abs=1e-8)
    assert np.allclose(m.momentum(),initial_p,atol=1e-9)
    assert len([e for e in sim.world.log
                if e.get('type')=='contact_heat_transfer'])==2


def test_default_without_links_never_invents_contact_heat():
    sim=ground()
    baseline=sim.thermal['impact'].energy_j
    sim.step(.01,mechanics_substeps=1)
    m=sim.world.mechanics
    assert m.contact_dissipation_j>0
    assert m.contact_thermalized_j==0
    assert m.unresolved_contact_dissipation_j==pytest.approx(m.contact_dissipation_j)
    assert sim.thermal['impact'].energy_j==baseline


def test_per_contact_sums_match_actual_mechanics_energy_audit():
    w=pair().world
    contacts=w.step_mechanics(.01,substeps=1)
    assert contacts and any(e.dissipated_energy_j>0 for e in contacts)
    assert sum(e.dissipated_energy_j for e in contacts)==pytest.approx(
        w.mechanics.contact_dissipation_j,abs=1e-10)


@pytest.mark.parametrize('bad',[-.1,0.,1.1,math.nan,math.inf,True,'bad'])
def test_invalid_registration_is_atomic(bad):
    sim=ground()
    before=sim.to_dict()
    with pytest.raises(ValueError,match='fraction'):
        sim.register_contact_heat('impact',bad)
    assert sim.to_dict()==before


def test_duplicate_unknown_and_nonthermal_links_are_rejected():
    sim=ground(.5)
    before=sim.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        sim.register_contact_heat('impact',.5)
    with pytest.raises(ValueError,match='thermal owner'):
        sim.register_contact_heat('missing',.5)
    assert sim.to_dict()==before


def test_overallocated_pair_rolls_back_entire_transaction():
    sim=pair(.8,.8)
    before=sim.to_dict()
    with pytest.raises(TransactionFailure,match='fractions exceed'):
        sim.transactional_step(.01,mechanics_substeps=1)
    assert sim.to_dict()==before


def test_same_contact_cannot_be_thermalized_twice():
    sim=ground(.5)
    sim.step(.01,mechanics_substeps=1)
    before=sim.to_dict()
    with pytest.raises(ValueError,match='already processed'):
        sim._contact_heat_step(sim.world.mechanics.last_contacts,.01)
    assert sim.to_dict()==before


def test_checkpoint_replay_and_future_step_are_identical():
    sim=ground(.5)
    sim.world.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    source=sim.to_dict()
    a=sim.transactional_step(.01,mechanics_substeps=1)
    assert sim.to_dict()==source
    b=CoupledSimulator.from_dict(a.to_dict())
    assert b.to_dict()==a.to_dict()
    for _ in range(3):
        a=a.transactional_step(.01,mechanics_substeps=1)
        b=b.transactional_step(.01,mechanics_substeps=1)
        assert a.to_dict()==b.to_dict()
    assert a.world.mechanics.contact_thermalized_j>0


def test_corrupt_thermalization_ledger_or_link_refuses_restore():
    sim=ground(.5)
    sim.step(.01,mechanics_substeps=1)
    initial=sim.to_dict()
    bad=copy.deepcopy(initial)
    bad['world']['mechanics']['contact_thermalized_j']=1e7
    with pytest.raises(ValueError,match='thermalized contact'):
        CoupledSimulator.from_dict(bad)
    bad=copy.deepcopy(initial)
    bad['contact_heat_fractions']['impact']=1.5
    with pytest.raises(ValueError,match='fraction'):
        CoupledSimulator.from_dict(bad)


def test_explicit_contact_heat_rejects_unsupported_ballistic_solver_before_mutation():
    sim=ground(.3)
    before=sim.to_dict()
    with pytest.raises(RuntimeError,match='CPU discrete'):
        sim.step(.01,ballistic_ccd=True)
    assert sim.to_dict()==before
