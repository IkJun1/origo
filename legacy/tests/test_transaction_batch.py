"""Atomically resume many multi-domain steps and test true soil owner mass."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.connections.transaction import closed_budgets,TransactionFailure
from systema.e_electromagnetism.maxwell import PeriodicMaxwell3D


def scene():
    w=World(34);w.enable_terrain(amplitude_m=.2)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(6,6),2.,initial_depth_m=.03)
    sim.register_terrain_soil(hydraulic_diffusivity_m2_s=.2)
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=.5,
                                  rainfall_rate_m_s=1e-5)
    sim.register_local_plants(5.)
    sim.add_local_plant('grain','grain',(2,2),.4)
    sim.bind_plant_collider('grain')
    sim.register_terrain_sediment(initial_bed_depth_m=.08)
    sim.register_snowpack(initial_swe_depth_m=.004)
    return sim


def test_batch_candidate_matches_manual_sequential_world_without_mutation():
    sim=scene()
    before=copy.deepcopy(sim.to_dict())
    candidate=sim.transactional_advance(.3,dt=.03)
    assert sim.to_dict()==before
    manual=CoupledSimulator.from_dict(before)
    for _ in range(10):manual.step(.03)
    assert candidate.to_dict()==manual.to_dict()
    assert candidate.world.time==pytest.approx(.3)
    assert closed_budgets(candidate)==pytest.approx(closed_budgets(sim),abs=1e-10)


def test_sediment_erosion_debris_and_compound_soil_voxels_are_one_ledger():
    sim=scene()
    from systema.m_matter.geometry import VoxelSolid
    rock=VoxelSolid.block((.2,.2,.2),.1,'soil')
    sim.world.add_body(Body('erodible',(68,68,3),material='soil'),rock)
    initial=closed_budgets(sim)['sediment_kg']
    before_body=sim.world.geometry['erodible'].mass
    first=sim.excavate_soil((65,65),1.3,800.)
    assert first>0
    assert closed_budgets(sim)['sediment_kg']==pytest.approx(initial)
    center=sim.world.geometry['erodible'].positions()[0]
    removed=sim.world.engrave('erodible',center,.2,1e8,'iron')
    assert removed>0
    assert sim.world.geometry.get('erodible') is None or (
        sim.world.geometry['erodible'].mass<before_body)
    assert closed_budgets(sim)['sediment_kg']==pytest.approx(initial,abs=1e-8)


def test_true_impact_excavation_can_advance_transactionally():
    w=World(44);w.enable_terrain(amplitude_m=0.)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.01)
    sim.register_terrain_soil()
    sim.register_terrain_sediment(initial_bed_depth_m=.1,erosion_rate_m_s=0.)
    sim.enable_terrain_impact_excavation()
    z=w.terrain.height(65,65)
    w.add_body(Body('hammer',(65,65,z+1.2),
                    velocity=(0,0,-15),radius=.2,mass=2.,material='granite'))
    initial=closed_budgets(sim)
    checkpoint=sim.to_dict()
    candidate=sim.transactional_step(.1)
    assert sim.to_dict()==checkpoint
    assert candidate.diagnostics.terrain_contact_excavations>0
    assert closed_budgets(candidate)==pytest.approx(initial,abs=1e-8)


def test_batch_failure_preserves_original_and_exposes_nested_cause():
    sim=scene()
    wave=PeriodicMaxwell3D.vacuum((4,4,4),1.)
    sim.register_maxwell('rapid',wave)
    before=sim.to_dict()
    with pytest.raises(TransactionFailure,match='candidate simulation rejected') as err:
        sim.transactional_advance(.2,dt=.05)
    assert 'substeps' in str(err.value.original_error)
    assert err.value.replay_snapshot==before
    assert sim.to_dict()==before


def test_batch_preflight_refuses_unbounded_work_before_mutation():
    sim=scene()
    before=sim.to_dict()
    with pytest.raises(ValueError,match='over max_steps'):
        sim.transactional_advance(1e6,dt=.1,max_steps=1000)
    assert sim.to_dict()==before


def test_batch_stage_trace_records_actual_conservation_stage_sequence():
    sim=scene()
    candidate=sim.transactional_advance(.06,dt=.02,trace_entries=128)
    trace=candidate.stage_trace()
    assert trace
    assert any(item['stage']=='water_soil_plants' for item in trace)
    assert all(item['ok'] for item in trace)
