"""K02: cited cross-material contact rows reach Chrono SMC (NUMERICS 7, K2-pair)."""
import math

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import contact_coefficients
from systema.k_mechanics.mechanics import Body
from systema.units import G
from systema.w_world.world import World

THETA = math.radians(35)


def sliding(solid, material, ground):
    world = World(5)
    world.mechanics.ground_z = 0.
    world.mechanics.ground_material = ground
    world.mechanics.gravity[:] = [G*math.sin(THETA), 0., -G*math.cos(THETA)]
    height = solid.cells.shape[2]*solid.pitch
    box = world.add_body(Body('box', (64., 64., height/2), material=material), solid)
    world.use_native_mechanics('chrono')
    for _ in range(1000):
        world.step_mechanics(1e-3)
    return world, box.velocity[0]/1.


def expected(mu):
    return G*(math.sin(THETA) - mu*math.cos(THETA))


def test_oak_on_iron_slides_with_the_cited_wood_metal_friction():
    mu = contact_coefficients('oak', 'iron').friction
    assert mu == .49 and contact_coefficients('oak', 'iron').friction_status == 'reference'
    world, acceleration = sliding(VoxelSolid.block((.1,)*3, .1, 'oak'), 'oak', 'iron')
    assert world._native_runtime.backend._pair_callback is not None       # precondition: callback in use
    assert abs(acceleration/expected(mu) - 1) <= .01


def test_two_material_box_uses_the_material_of_the_touching_layer():
    grid = np.full((4, 4, 2), None, dtype=object)
    grid[:, :, 0], grid[:, :, 1] = 'oak', 'iron'                           # oak bottom, iron top
    world, acceleration = sliding(VoxelSolid.from_material_grid(grid, .05), 'oak', 'iron')
    assert np.abs(world.mechanics.bodies['box'].angular_velocity).max() < .1   # precondition: it did not tip
    assert abs(acceleration/expected(.49) - 1) <= .01


def test_scene_without_cited_cross_pairs_registers_no_callback():
    world, _ = sliding(VoxelSolid.block((.1,)*3, .1, 'granite'), 'granite', 'granite')
    assert world._native_runtime.backend._pair_callback is None


def test_material_tag_does_not_change_contact_physics():
    from systema.k_mechanics import engines

    def first_rebound(tagged):
        original = engines.ChronoCompoundBodies._material
        if not tagged:
            def untagged(self, name):
                material = original(self, name)
                material.SetKn(2e5)                                         # Chrono's own default
                return material
            engines.ChronoCompoundBodies._material = untagged
        try:
            engine = engines.ChronoCompoundBodies([Body('ball', (64., 64., .6), radius=.1, mass=1., material='granite')],
                                                  ground_z=0., ground_material='granite')
            best = prev = 0.
            for _ in range(800):
                engine.step(1e-3)
                vz = engine.states()['ball']['velocity'][2]
                if vz > 0:
                    best = max(best, vz)
                elif best > 0:
                    break
            assert best > 0                                                 # precondition: it bounced
            return best
        finally:
            engines.ChronoCompoundBodies._material = original
    assert first_rebound(True) == first_rebound(False)
