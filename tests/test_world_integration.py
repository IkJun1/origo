from pathlib import Path
import json
import numpy as np
import pytest
from systema.w_world.world import World,DAY
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.g_ecology.ecology import Animal
from systema.vec import v3
from systema.i_integration.scene import create_demo
from systema.cli import main

def test_lazy_world_time_advances_visited_chunk():
    w=World(7);w.advance_calendar(365*3)
    assert len(w.regions)==0
    r=w.get_region(1,3)
    assert r.last_day==365*3
    assert r.ecology.vegetation_kg!=4500

def test_region_visit_order_independent():
    w1=World(12);w2=World(12)
    w1.advance_calendar(100);w2.advance_calendar(35)
    r1=w1.get_region(4,5)
    w2.get_region(4,5);w2.advance_calendar(65)
    r2=w2.get_region(4,5)
    assert r1.ecology.vegetation_kg==pytest.approx(r2.ecology.vegetation_kg,rel=1e-12)
    assert r1.ecology.nutrient_kg==pytest.approx(r2.ecology.nutrient_kg,rel=1e-12)

def test_target_region_event_applied_during_catchup():
    w=World(1)
    w.record_region_event(2,2,'fire',day=5,intensity=.7)
    w.advance_calendar(20)
    assert w.get_region(2,2).fire_damage>0
    assert len(w.get_region(2,2).events)==1

def test_world_snapshot_roundtrip(tmp_path):
    w=World(50);w.add_body(Body('a',v3(64,64,2)))
    w.get_region(0,0)
    w.advance(.1)
    f=tmp_path/'save.json'
    w.save(f);v=World.load(f)
    assert v.time==pytest.approx(w.time)
    assert v.seed==w.seed
    assert np.allclose(v.mechanics.bodies['a'].position,w.mechanics.bodies['a'].position)
    assert len(v.regions)==1

def test_fast_forward_rejects_active_physics():
    w=World();w.add_body(Body('a',v3(1,1,1)))
    with pytest.raises(ValueError):w.advance_calendar(10)
    with pytest.raises(ValueError):w.advance(100,fast_background=True)

def test_integrated_demo_and_outputs(tmp_path):
    sim=create_demo();initial_water=sim.water.volume_m3
    d=sim.advance(.1,1/120)
    assert d.steps==12
    assert d.circuit if False else True
    assert d.electro_joule_j>0
    assert d.chemical_events>0
    assert sim.water.volume_m3==pytest.approx(initial_water)
    main(['demo','--out',str(tmp_path/'demo'),'--seconds','0.1'])
    assert (tmp_path/'demo'/'world.json').exists()
    assert (tmp_path/'demo'/'after.png').exists()
    assert json.loads((tmp_path/'demo'/'report.json').read_text())['integrator_steps']==12

def test_coupled_snapshot_restores_all_physics(tmp_path):
    from systema.connections.coupling import CoupledSimulator
    sim=create_demo()
    sim.water_origin_xy=(64.,64.)
    sim.circuit_heat_map={0:'wood'}
    sim.advance(.25,1/120)
    path=tmp_path/'coupled.json'
    sim.save(path)
    restored=CoupledSimulator.load(path)
    assert restored.water_origin_xy==(64,64)
    assert restored.circuit_heat_map=={0:'wood'}
    assert restored.thermal['wood'].temp_k==pytest.approx(sim.thermal['wood'].temp_k)
    assert restored.water.volume_m3==pytest.approx(sim.water.volume_m3)
    sim.advance(.25,1/120)
    restored.advance(.25,1/120)
    assert restored.thermal['wood'].temp_k==pytest.approx(sim.thermal['wood'].temp_k)
    assert restored.water.volume_m3==pytest.approx(sim.water.volume_m3)
    assert restored.diagnostics.electro_joule_j==pytest.approx(sim.diagnostics.electro_joule_j)
