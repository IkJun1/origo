"""T03: measured mechanical loss heats physically collocated 3D thermal cells."""
import copy
import math
import numpy as np
import pytest

from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.k_mechanics.mechanics import Body
from systema.connections.transaction import TransactionFailure
from systema.w_world.world import World


def scene(*,body_share=None,grid_share=.5,origin=(63.,63.,-1.)):
    w=World(981)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=0.
    w.add_body(Body('ball',(64.,64.,.105),velocity=(0.,0.,-3.),
                    mass=2.,radius=.1,material='iron'))
    sim=CoupledSimulator(w)
    sim.register_thermal('ball',area=0.)
    if body_share is not None:
        sim.register_contact_heat('ball',body_share)
    field=HeatField3D(np.full((3,3,3),300.),np.ones((3,3,3)),
                      np.full((3,3,3),1000.),
                      np.full((3,3,3),1e-9),dx=1.)
    sim.heat_fields['ground']=field
    sim.register_contact_grid_heat('ball','ground',origin,grid_share)
    return sim


def test_measured_loss_is_deposited_only_in_physically_containing_grid_cell():
    sim=scene(grid_share=.5)
    m=sim.world.mechanics
    before_heat=sim.heat_fields['ground'].energy_j
    before_k=m.kinetic_energy()
    sim.step(.01,mechanics_substeps=1)
    loss=m.contact_dissipation_j
    received=sim.heat_fields['ground'].energy_j-before_heat
    assert loss>0
    assert received==pytest.approx(.5*loss,abs=1e-8)
    assert m.contact_thermalized_j==pytest.approx(received,abs=1e-8)
    assert m.unresolved_contact_dissipation_j==pytest.approx(.5*loss)
    assert m.kinetic_energy()+received+m.unresolved_contact_dissipation_j==pytest.approx(
        before_k,abs=1e-7)
    changed=sim.heat_fields['ground'].temperature-300.
    assert np.count_nonzero(changed>1e-10)==1
    assert changed[1,1,1]==pytest.approx(.5*loss/1000.,abs=1e-10)
    events=[x for x in sim.world.log
            if x.get('target_kind')=='3d_heat_field_cell']
    assert len(events)==1
    assert events[0]['heat_field_id']=='ground'
    assert events[0]['heat_cell']==[1,1,1]
    assert events[0]['quantity_j']==pytest.approx(received,abs=1e-8)


def test_body_heat_and_3d_grid_heat_share_exactly_one_dissipated_budget():
    sim=scene(body_share=.3,grid_share=.5)
    m=sim.world.mechanics
    heat0=sim.thermal['ball'].energy_j
    grid0=sim.heat_fields['ground'].energy_j
    k0=m.kinetic_energy()
    sim.step(.01,mechanics_substeps=1)
    loss=m.contact_dissipation_j
    body_heat=sim.thermal['ball'].energy_j-heat0
    field_heat=sim.heat_fields['ground'].energy_j-grid0
    assert body_heat==pytest.approx(.3*loss,abs=1e-8)
    assert field_heat==pytest.approx(.5*loss,abs=1e-8)
    assert m.contact_thermalized_j==pytest.approx(.8*loss,abs=1e-8)
    assert m.unresolved_contact_dissipation_j==pytest.approx(.2*loss,abs=1e-8)
    assert m.kinetic_energy()+body_heat+field_heat+m.unresolved_contact_dissipation_j==pytest.approx(
        k0,abs=1e-7)
    assert len([e for e in sim.world.log
                if e.get('type')=='contact_heat_transfer'])==2


def test_distant_spatial_heat_field_cannot_absorb_unrelated_contact_energy():
    sim=scene(grid_share=1.,origin=(100.,100.,100.))
    initial=sim.heat_fields['ground'].energy_j
    sim.step(.01,mechanics_substeps=1)
    m=sim.world.mechanics
    assert m.contact_dissipation_j>0
    assert m.contact_thermalized_j==0
    assert sim.heat_fields['ground'].energy_j==pytest.approx(initial,abs=1e-9)
    assert m.unresolved_contact_dissipation_j==pytest.approx(m.contact_dissipation_j)
    assert not any(e.get('target_kind')=='3d_heat_field_cell'
                   for e in sim.world.log)


def test_oversubscribed_body_plus_grid_heat_preserves_original_transaction():
    sim=scene(body_share=.7,grid_share=.6)
    before=copy.deepcopy(sim.to_dict())
    with pytest.raises(TransactionFailure,match='fractions exceed'):
        sim.transactional_step(.01,mechanics_substeps=1)
    assert sim.to_dict()==before


@pytest.mark.parametrize('fraction',[-1.,0.,1.1,math.inf,math.nan,True])
def test_invalid_spatial_heat_fraction_is_never_registered(fraction):
    sim=scene()
    before=sim.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        sim.register_contact_grid_heat('ball','ground',(63.,63.,-1.),fraction)
    assert sim.to_dict()==before
    del sim.contact_grid_heat_links['ball']
    before=sim.to_dict()
    with pytest.raises(ValueError,match='fraction'):
        sim.register_contact_grid_heat('ball','ground',(63.,63.,-1.),fraction)
    assert sim.to_dict()==before


def test_missing_field_invalid_world_origin_and_duplicate_registration():
    sim=scene()
    state=sim.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        sim.register_contact_grid_heat('ball','ground',(63,63,-1),.2)
    with pytest.raises(ValueError,match='registered heat field'):
        sim.register_contact_grid_heat('ball','does-not-exist',(63,63,-1),.2)
    assert sim.to_dict()==state
    # The invalid-origin case requires an unlinked body; otherwise a correct
    # duplicate-ID guard refuses the request before looking at coordinates.
    sim.contact_grid_heat_links.pop('ball')
    unlinked=sim.to_dict()
    with pytest.raises(ValueError,match='finite XYZ'):
        sim.register_contact_grid_heat('ball','ground',(math.nan,0.,0.),.2)
    assert sim.to_dict()==unlinked


def test_snapshot_reload_then_future_steps_match_without_duplicate_heat():
    sim=scene(body_share=.25,grid_share=.5)
    sim.world.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    before=sim.to_dict()
    candidate=sim.transactional_step(.01,mechanics_substeps=1)
    assert sim.to_dict()==before
    reconstructed=CoupledSimulator.from_dict(candidate.to_dict())
    assert reconstructed.to_dict()==candidate.to_dict()
    for _ in range(3):
        a=candidate.transactional_step(.01,mechanics_substeps=1)
        b=reconstructed.transactional_step(.01,mechanics_substeps=1)
        assert a.to_dict()==b.to_dict()
        candidate,reconstructed=a,b


def test_corrupted_grid_link_rejected_on_cold_snapshot_load():
    sim=scene()
    record=sim.to_dict()
    record['contact_grid_heat_links'][0][1]='unregistered'
    with pytest.raises(ValueError,match='registered heat field'):
        CoupledSimulator.from_dict(record)
