"""Actual contact impulse does bounded earthwork on finite loose soil only."""
import copy
import numpy as np
import pytest
from systema.world import World
from systema.coupling import CoupledSimulator
from systema.mechanics import Body,Contact
from systema.materials import get_material


def make():
    w=World(7)
    w.enable_terrain(amplitude_m=0.)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.01)
    sim.register_terrain_soil()
    sim.register_terrain_sediment(initial_bed_depth_m=.1,
                                  erosion_rate_m_s=0.)
    sim.enable_terrain_impact_excavation()
    return sim


def test_quasistatic_work_density_uses_soil_yield_strength_not_abrasion():
    sim=make()
    old=sim.mobile_soil_and_debris_mass_kg()
    work=60.
    mass=sim.excavate_soil((65,65),1.2,work,'iron') if False else sim.excavate_soil(
        (65,65),1.2,work,tool_material='iron')
    expected=work/(2*get_material('soil').yield_strength)*1600.
    assert mass==pytest.approx(expected,rel=1e-10)
    assert sim.mobile_soil_and_debris_mass_kg()==pytest.approx(old,rel=1e-12)


def test_dynamic_ground_contact_directly_cuts_loose_soil_and_tracks_debris():
    sim=make()
    z=sim.world.terrain.height(65,65)
    sim.world.add_body(Body('rock',(65,65,z+1.2),
                            velocity=(0,0,-15),radius=.2,mass=2.))
    before=sim.mobile_soil_and_debris_mass_kg()
    sim.step(.1,mechanics_substeps=2)
    assert sim.diagnostics.terrain_contact_excavations>0
    assert sim.world.debris['soil']['mass_kg']>0
    assert sim.mobile_soil_and_debris_mass_kg()==pytest.approx(before,rel=1e-12)


def test_resting_ground_impulses_never_create_persistent_soil_wear():
    sim=make()
    point=np.array([65,65,sim.world.terrain.height(65,65)])
    body=sim.world.add_body(Body('static_tool',(65,65,point[2]+.2),
                                  radius=.2,mass=2.))
    c=Contact('static_tool',None,10000.,point,np.array([0,0,1]),0.,
              'iron','soil')
    initial=sim.to_dict()
    sim._terrain_contact_excavation([c]*100)
    assert sim.to_dict()==initial


def test_snow_surface_refuses_automatic_soil_excavation():
    sim=make()
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=.5,
                                  rainfall_rate_m_s=.01)
    sim.register_snowpack(snow_density_kg_m3=300.)
    sim.ambient_k=260.
    sim.step(.1)
    point=np.array([65,65,sim.world.terrain.height(65,65)])
    body=sim.world.add_body(Body('rock',(65,65,point[2]+.2),radius=.2,mass=2.))
    c=Contact('rock',None,200.,point,np.array([0,0,1]),10.,'granite','snow')
    before=sim.mobile_soil_and_debris_mass_kg()
    sim._terrain_contact_excavation([c])
    assert sim.mobile_soil_and_debris_mass_kg()==before


def test_snapshot_and_transaction_preserve_contact_excavation_configuration():
    sim=make()
    snap=copy.deepcopy(sim.to_dict())
    twin=CoupledSimulator.from_dict(snap)
    assert twin.to_dict()==snap
    candidate=sim.transactional_step(.01)
    assert candidate.terrain_impact_params==sim.terrain_impact_params
    assert sim.to_dict()==snap
    with pytest.raises(ValueError):sim.enable_terrain_impact_excavation(
        dissipated_energy_fraction=2.)
