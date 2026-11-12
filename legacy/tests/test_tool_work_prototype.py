"""World tool interaction changes actual geometry, mass, RGB and audio."""
import pytest
import numpy as np
from systema.i_integration.prototype import create_living_prototype
from systema.i_integration.demos.tool_work_prototype import workpiece_face_point,run_tool_work
from systema.k_mechanics.voxel_contacts import exposed_voxel_surface_point
from systema.connections.coupling import CoupledSimulator


def test_tool_point_is_on_actual_exposed_workpiece_face():
    sim=create_living_prototype()
    solid=sim.world.geometry['log']
    point=workpiece_face_point(solid)
    assert point.shape==(3,)
    assert np.any(np.all(np.isclose(solid.positions(),point),axis=1))
    assert point[1]==pytest.approx(solid.positions()[:,1].min())


def test_carving_changes_real_mass_rgb_audio_and_survives_snapshot(tmp_path):
    report=run_tool_work(tmp_path,seed=17,steps=8,dt=.02)
    assert report['removed_wood_mass_kg']>0
    assert report['original_wood_mass_kg']-report['remaining_wood_mass_kg']==pytest.approx(
        report['removed_wood_mass_kg'],abs=1e-9)
    assert report['debris_wood_mass_kg']>=report['removed_wood_mass_kg']
    assert report['rgb_changed_pixels']>0
    assert report['listener_audio_peak_pa']>0
    assert report['water_balance_error_m3']==pytest.approx(0,abs=1e-9)
    assert report['carbon_balance_error_kg']==pytest.approx(0,abs=1e-10)
    assert (tmp_path/'tool_before.png').exists()
    checkpoint=CoupledSimulator.load(tmp_path/'tool_checkpoint.json')
    assert checkpoint.world.time==pytest.approx(.16)
    assert checkpoint.world.debris['wood']['mass_kg']>0


def test_tool_demo_rejects_invalid_work_before_modifying_files(tmp_path):
    with pytest.raises(ValueError):
        run_tool_work(tmp_path,work_j=float('inf'))
    assert not list(tmp_path.iterdir())
