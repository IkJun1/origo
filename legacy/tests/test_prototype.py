"""Real executable 3D living-world prototype and reproducible artifact checks."""
import os
import json
import numpy as np
import pytest
from PIL import Image

from systema.i_integration.prototype import (create_living_prototype, prototype_camera,
                                prototype_state,run_prototype_experiment)
from systema.connections.transaction import closed_budgets
from systema.connections.coupling import CoupledSimulator


def test_default_prototype_has_one_physically_consistent_living_world():
    sim=create_living_prototype(22)
    world=sim.world
    assert world.terrain is not None
    assert world.mechanics_backend==os.environ.get('SYSTEMA_MECHANICS','chrono')   # the default engine (K02)
    assert sim.water is not None and sim.soil_water is not None
    assert sim.local_plants is not None and sim.hydrologic_cycle is not None
    assert sim.regional_climate is not None
    assert len(sim.physical_animals)==1
    assert len(sim.plant_colliders)==2
    assert 'log' in world.geometry and 'observer' in world.mechanics.bodies
    state=prototype_state(sim)
    assert len(state['plants'])==2 and len(state['animals'])==1
    assert state['budgets']['carbon_kg']==pytest.approx(18)
    assert all(p['rigid_body_id'] in world.mechanics.bodies for p in state['plants'])


def test_simulation_executes_closes_budgets_and_reloads_exact():
    sim=create_living_prototype(17)
    original=sim.to_dict()
    before=closed_budgets(sim)
    candidate=sim.transactional_advance(.1,dt=.02)
    after=closed_budgets(candidate)
    assert after==pytest.approx(before,rel=1e-10,abs=1e-10)
    assert sim.to_dict()==original
    assert candidate.world.time==pytest.approx(.1)
    assert CoupledSimulator.from_dict(candidate.to_dict()).to_dict()==candidate.to_dict()
    assert candidate.diagnostics.steps==5


def test_true_rgb_sensor_depicts_terrain_and_voxels_without_truth_labels():
    sim=create_living_prototype(18)
    cam=prototype_camera(sim,width=48,height=32)
    data=cam.render(sim.world.mechanics.bodies.values(),
                    sim.world.mechanics.ground_z,terrain=sim.world.terrain,
                    geometry=sim.world.geometry)
    assert data.shape==(32,48,3)
    assert data.dtype==np.uint8
    assert len(np.unique(data.reshape(-1,3),axis=0))>3


def test_artifact_run_is_valid_and_deterministic(tmp_path):
    report=run_prototype_experiment(tmp_path,seed=11,steps=5,dt=.02,
                                     render_size=(48,32))
    assert report['deterministic_checkpoint']
    assert abs(report['water_error_m3'])<1e-9
    assert abs(report['carbon_error_kg'])<1e-10
    assert (tmp_path/'report.json').exists()
    assert (tmp_path/'checkpoint.json').exists()
    assert (tmp_path/'before.png').exists() and (tmp_path/'after.png').exists()
    assert Image.open(tmp_path/'after.png').size==(48,32)
    loaded=CoupledSimulator.load(tmp_path/'checkpoint.json')
    assert loaded.world.time==pytest.approx(.10)
    assert json.loads((tmp_path/'report.json').read_text())['kind']=='living_prototype_experiment'


@pytest.mark.parametrize('seed',[-1,2**32,3.5,True])
def test_invalid_prototype_seed_rejected(seed):
    with pytest.raises(ValueError):create_living_prototype(seed)


def test_invalid_experiment_bounds_refuse_before_writing(tmp_path):
    with pytest.raises(ValueError):run_prototype_experiment(tmp_path,steps=0)
    assert not list(tmp_path.iterdir())
