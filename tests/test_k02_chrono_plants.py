"""K02: plant colliders grow on Chrono without rebuilding it for mass-only edits (criteria fixed before the run)."""
import pytest

pytest.importorskip('pychrono')

from systema.connections.coupling import CoupledSimulator
from systema.g_ecology.plant_colliders import DRY_BIOMASS_CARBON_FRACTION
from systema.w_world.world import World


def test_growing_plant_keeps_carbon_mass_and_rebuilds_only_for_shape_changes():
    w = World(11)
    w.enable_terrain(amplitude_m=.2)
    sim = CoupledSimulator(w)
    sim.register_terrain_water((60., 60.), (6, 6), 2., initial_depth_m=.1)
    sim.register_terrain_soil()
    sim.register_local_plants(30.)
    sim.add_local_plant('tree', 'tree', (2, 2), 2.)
    sim.bind_plant_collider('tree', pitch_m=.1)
    w.use_native_mechanics('chrono')
    carbon = sim.local_plants.total_carbon_kg
    for _ in range(10):
        shape = w.geometry['plant:tree'].cells.shape
        rebuilds = w._native_runtime.rebuild_count
        sim.step(5.)
        if w.geometry['plant:tree'].cells.shape == shape:
            assert w._native_runtime.rebuild_count == rebuilds
    plant = sim.local_plants.plants['tree']
    assert w.mechanics.bodies['plant:tree'].mass == pytest.approx(plant.carbon_kg/DRY_BIOMASS_CARBON_FRACTION, rel=1e-12)
    assert abs(sim.local_plants.total_carbon_kg - carbon) <= 1e-11
