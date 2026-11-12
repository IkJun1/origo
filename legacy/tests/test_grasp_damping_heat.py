"""T03: true CPU gripper dashpot damping heats real body nodes once."""
import copy
import math
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import TransactionFailure


def pair(*,damping=15.,shares=(.3,.6)):
    w=World(996)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=-100.
    w.add_body(Body('actor',(64.,64.,4.),mass=10.,radius=.2))
    b=w.add_body(Body('target',(64.,64.4,4.),mass=2.,radius=.15))
    w.attach_grasp('actor','target',
        actor_anchor_local=(0,.2,0),target_anchor_local=(0,-.15,0),
        stiffness_n_m=100.,damping_n_s_m=damping,
        maximum_force_n=300.,release_force_n=500.,
        release_gap_m=.3,initial_gap_m=.1)
    b.velocity[1]=.25
    sim=CoupledSimulator(w)
    for name in ('actor','target'):
        sim.register_thermal(name,area=0.)
    if shares is not None:
        sim.register_grasp_heat('grasp:actor',*shares)
    return sim


def energies(sim):
    return {k:sim.thermal[k].energy_j for k in ('actor','target')}


def test_real_spring_dashpot_loss_heats_two_physical_bodies_and_tracks_remaining():
    sim=pair()
    before=energies(sim)
    sim.step(.001,mechanics_substeps=2)
    m=sim.world.mechanics
    source=m.grasp_damping_heat_j
    assert source>0.
    a=sim.thermal['actor'].energy_j-before['actor']
    b=sim.thermal['target'].energy_j-before['target']
    assert a==pytest.approx(.3*source,abs=1e-8)
    assert b==pytest.approx(.6*source,abs=1e-8)
    assert m.grasp_thermalized_j==pytest.approx(.9*source,abs=1e-8)
    assert m.unresolved_grasp_damping_j==pytest.approx(.1*source,abs=1e-8)
    assert m.grasp_damping_processed
    assert sim.world.mechanics.bodies['actor'].temperature==sim.thermal['actor'].temp_k
    events=[e for e in sim.world.log if e.get('type')=='grasp_damping_heat_transfer']
    assert len(events)==2
    assert all(e['grasp_id']=='grasp:actor' and
               e['derived_from']=='cpu_grasp_dashpot_work_integral'
               for e in events)
    assert sum(e['quantity_j'] for e in events)==pytest.approx(.9*source)


def test_no_links_keeps_damping_unresolved_not_invented_thermal_heat():
    sim=pair(shares=None)
    state=energies(sim)
    sim.step(.001,mechanics_substeps=2)
    m=sim.world.mechanics
    assert m.grasp_damping_heat_j>0
    assert m.grasp_thermalized_j==0
    assert m.unresolved_grasp_damping_j==pytest.approx(m.grasp_damping_heat_j)
    assert energies(sim)==state


def test_zero_damping_produces_zero_body_heat():
    sim=pair(damping=0.)
    state=energies(sim)
    sim.step(.001,mechanics_substeps=2)
    assert sim.world.mechanics.grasp_damping_heat_j==0
    assert sim.world.mechanics.grasp_thermalized_j==0
    assert energies(sim)==state


@pytest.mark.parametrize('shares',[(0,0),(1,1),(-.1,.5),(math.nan,.4),
                                   (True,.4),(math.inf,.4)])
def test_invalid_shares_do_not_register_grasp_heat(shares):
    sim=pair(shares=None)
    source=sim.to_dict()
    with pytest.raises(ValueError,match='fractions'):
        sim.register_grasp_heat('grasp:actor',*shares)
    assert sim.to_dict()==source


def test_unknown_duplicate_and_missing_thermal_recipient_reject():
    sim=pair()
    state=sim.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        sim.register_grasp_heat('grasp:actor',.5,.4)
    with pytest.raises(ValueError,match='live physical grasp'):
        sim.register_grasp_heat('missing',.5,.4)
    assert sim.to_dict()==state
    sim=pair(shares=None)
    del sim.thermal['target']
    state=sim.to_dict()
    with pytest.raises(ValueError,match='ThermalNode'):
        sim.register_grasp_heat('grasp:actor',.5,.5)
    assert sim.to_dict()==state


def test_double_heat_application_fails_without_modifying_checkpoint():
    sim=pair()
    sim.step(.001,mechanics_substeps=2)
    snap=sim.to_dict()
    with pytest.raises(ValueError,match='already processed'):
        sim._grasp_heat_step(.001)
    assert sim.to_dict()==snap


def test_cold_restart_and_two_more_steps_reproduce_exact_thermal_history():
    sim=pair()
    sim.world.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    initial=sim.to_dict()
    a=sim.transactional_step(.001,mechanics_substeps=2)
    assert sim.to_dict()==initial
    b=CoupledSimulator.from_dict(a.to_dict())
    assert b.to_dict()==a.to_dict()
    for _ in range(2):
        a=a.transactional_step(.001,mechanics_substeps=2)
        b=b.transactional_step(.001,mechanics_substeps=2)
        assert a.to_dict()==b.to_dict()


def test_grasp_release_retains_paid_heat_and_retire_stale_link():
    sim=pair()
    sim.step(.001,mechanics_substeps=2)
    before=sim.world.mechanics.grasp_thermalized_j
    sim.world.release_grasp('grasp:actor')
    snap=sim.to_dict()
    assert CoupledSimulator.from_dict(snap).to_dict()==snap
    sim.step(.001,mechanics_substeps=2)
    assert sim.world.mechanics.grasp_thermalized_j==before
    assert sim.grasp_heat_links=={}
    assert CoupledSimulator.from_dict(sim.to_dict()).to_dict()==sim.to_dict()


def test_saved_thermalized_damper_cannot_exceed_recorded_physical_source():
    sim=pair()
    sim.step(.001,mechanics_substeps=2)
    record=sim.to_dict()
    record['world']['mechanics']['grasp_thermalized_j']=1e6
    with pytest.raises(ValueError,match='thermalized grasp'):
        CoupledSimulator.from_dict(record)


def test_ballistic_solver_heat_link_rejected_prior_to_physics_change():
    sim=pair()
    before=sim.to_dict()
    with pytest.raises(RuntimeError,match='CPU spring'):
        sim.step(.001,ballistic_ccd=True)
    assert sim.to_dict()==before
