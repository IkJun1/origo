"""Finite-volume wetting/drying: zero-flux horizontal soil moisture diffusion."""
import copy
import numpy as np
import pytest
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator


def test_point_source_spreads_without_water_or_capacity_loss():
    soil=SoilWaterGrid.uniform((9,9),1.,saturation=0.,
                               hydraulic_diffusivity_m2_s=.4)
    soil.water_m3[4,4]=soil.capacity_m3[4,4]
    before=soil.stored_water_m3
    for _ in range(60):
        assert soil.lateral_diffusion(.05,1.)==1
    assert soil.stored_water_m3==pytest.approx(before,abs=1e-12)
    assert soil.water_m3[4,4]<before
    assert soil.water_m3[4,3]>0
    assert soil.water_m3.min()>=0
    assert np.all(soil.water_m3<=soil.capacity_m3+1e-12)


def test_heterogeneous_pore_capacity_preserves_normalized_saturation_bounds():
    cap=np.array([[.1,.3,.5],[.2,.5,.9],[.1,.2,.6]],dtype=float)
    w=cap*np.array([[1.,.5,0.],[.8,0.,.7],[0.,1.,.25]])
    soil=SoilWaterGrid(w,cap,hydraulic_diffusivity_m2_s=1.)
    before=soil.stored_water_m3
    n=soil.lateral_diffusion(2.,1.)
    assert n==10
    assert soil.stored_water_m3==pytest.approx(before,abs=1e-12)
    assert np.all(soil.water_m3>=0)
    assert np.all(soil.water_m3<=cap+1e-12)


def test_diffusion_overflow_refused_without_mutating_owners():
    soil=SoilWaterGrid.uniform((4,4),1.,hydraulic_diffusivity_m2_s=100.)
    before=soil.to_dict()
    with pytest.raises(RuntimeError,match='substeps'):
        soil.lateral_diffusion(1e8,1.)
    assert soil.to_dict()==before
    with pytest.raises(ValueError):soil.lateral_diffusion(.1,0)
    assert soil.to_dict()==before


def test_zero_transport_legacy_default_no_phantom_flux():
    soil=SoilWaterGrid.uniform((5,5),2.,saturation=.5)
    before=soil.to_dict()
    assert soil.lateral_diffusion(100.,2.)==0
    assert soil.to_dict()==before
    old=copy.deepcopy(before)
    del old['hydraulic_diffusivity_m2_s']
    restored=SoilWaterGrid.from_dict(old)
    assert restored.hydraulic_diffusivity_m2_s==0.


def test_world_plant_and_closed_rainfall_budget_with_soil_transport():
    w=World(35);w.enable_terrain(amplitude_m=.1)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.05)
    soil=sim.register_terrain_soil(saturation=.05,
                                   hydraulic_diffusivity_m2_s=.5)
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=.5)
    sim.register_local_plants(4.)
    sim.add_local_plant('plant','grain',(3,3),.2)
    soil.water_m3[3,3]=soil.capacity_m3[3,3]
    initial=soil.total_water_m3(sim.water)
    for _ in range(40):sim.step(.1)
    assert sim.soil_water.total_water_m3(sim.water)==pytest.approx(initial,abs=1e-10)
    assert sim.diagnostics.soil_diffusion_substeps>=40
    snap=sim.to_dict()
    restored=CoupledSimulator.from_dict(snap)
    assert restored.to_dict()==snap
    candidate=sim.transactional_step(.1)
    assert sim.to_dict()==snap
    assert candidate.soil_water.total_water_m3(candidate.water)==pytest.approx(initial,abs=1e-10)
