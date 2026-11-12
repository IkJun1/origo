"""Actual hot body transfers paid Joules into finite local snowmelt."""
import copy
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.connections.transaction import closed_budgets
from systema.t_thermal.snow_thermal import MELT_J_PER_M3

def scene():
    w=World(51);w.enable_terrain(amplitude_m=0.)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60.,60.),(6,6),2.,initial_depth_m=.005)
    sim.register_terrain_soil(infiltration_m_s=0.)
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=0.)
    snow=sim.register_snowpack(initial_swe_depth_m=.03,melt_rate_m_s_k=0.)
    z=w.terrain.height(65.,65.)
    w.add_body(Body('hot',(65.,65.,z+.2),radius=.2,static=True,
                    temperature=330.,material='iron',mass=4.))
    node=sim.register_thermal('hot',area=.02)
    sim.link_snow_thermal_melt('hot',(2,2),conductance_w_k=200.,reach_m=.01)
    return sim,snow,node

def test_body_energy_loss_exactly_matches_fusion_and_liquid_volume():
    sim,snow,node=scene()
    total_water=closed_budgets(sim)['water_m3']
    initial_e=node.energy_j
    initial_s=snow.total_water_m3
    initial_liquid=sim.water.volume_m3
    sim._snow_heat_step(1.)
    lost=initial_e-node.energy_j
    melted=initial_s-snow.total_water_m3
    assert lost>0 and melted>0
    assert lost==pytest.approx(melted*MELT_J_PER_M3,rel=1e-10)
    assert snow.linked_thermal_melt_j==pytest.approx(lost,rel=1e-10)
    assert sim.water.volume_m3-initial_liquid==pytest.approx(melted,abs=1e-12)
    assert closed_budgets(sim)['water_m3']==pytest.approx(total_water,abs=1e-12)
    assert sim.world.mechanics.bodies['hot'].temperature==node.temp_k

def test_multiple_sources_must_not_double_spend_same_snow():
    sim,snow,node=scene()
    z=sim.world.terrain.height(65.,65.)
    sim.world.add_body(Body('second',(65.,65.,z+.2),radius=.2,static=True,
                             temperature=335.,material='iron',mass=4.))
    sim.register_thermal('second',area=.02)
    sim.link_snow_thermal_melt('second',(2,2),conductance_w_k=2e8,reach_m=.01)
    before=closed_budgets(sim)['water_m3']
    sim._snow_heat_step(10.)
    assert snow.swe_m3[2,2]>=0
    assert snow.linked_thermal_melt_j==pytest.approx(
        sim.diagnostics.snow_linked_thermal_melt_j)
    assert closed_budgets(sim)['water_m3']==pytest.approx(before,abs=1e-12)

def test_distant_body_cannot_melt_snow():
    sim,snow,node=scene()
    sim.world.mechanics.bodies['hot'].position[0]+=10
    initial=sim.to_dict()
    sim._snow_heat_step(.1)
    assert sim.to_dict()==initial

def test_step_and_candidate_snapshot_keep_finite_heat_link():
    sim,snow,node=scene()
    baseline=closed_budgets(sim)['water_m3']
    sim.step(.05)
    assert snow.linked_thermal_melt_j>0
    assert closed_budgets(sim)['water_m3']==pytest.approx(baseline,abs=1e-12)
    snap=copy.deepcopy(sim.to_dict())
    restored=CoupledSimulator.from_dict(snap)
    assert restored.to_dict()==snap
    candidate=sim.transactional_step(.05)
    assert sim.to_dict()==snap
    assert closed_budgets(candidate)['water_m3']==pytest.approx(baseline,abs=1e-12)

def test_bad_and_duplicate_links_do_not_change_world():
    sim,snow,node=scene()
    before=sim.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        sim.link_snow_thermal_melt('hot',(2,2))
    with pytest.raises(ValueError,match='thermal body'):
        sim.link_snow_thermal_melt('missing',(2,2))
    with pytest.raises(ValueError):
        sim.link_snow_thermal_melt('hot',(20,2))
    assert sim.to_dict()==before
    broken=copy.deepcopy(before)
    broken['snow_heat_links'][0]['body_id']='missing'
    with pytest.raises(ValueError,match='snow thermal link'):
        CoupledSimulator.from_dict(broken)

def test_old_snapshot_without_heat_journal_still_restores():
    sim,snow,node=scene()
    old=snow.to_dict()
    del old['linked_thermal_melt_j']
    from systema.f_fluids.snowpack import Snowpack2D
    assert Snowpack2D.from_dict(old).linked_thermal_melt_j==0.
