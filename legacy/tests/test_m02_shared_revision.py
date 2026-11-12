"""M02: render, collision, inertia, sensors and observer read one geometry revision."""
import numpy as np
import pytest

from systema.connections.coupling import CoupledSimulator
from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.s_solids.fem import TetModel
from systema.m_matter.geometry import VoxelSolid
from systema.i_integration.interfaces import BodyPort
from systema.k_mechanics.mechanics import Body
from systema.i_integration.observer_scene import observer_scene
from systema.o_optics.optics import Camera
from systema.w_world.world import World


def plank_world():
    world = World(5)
    world.mechanics.ground_z = 0.
    solid = VoxelSolid.block((.4, .1, .1), .1, 'oak')
    world.add_body(Body('plank', (64., 64., .05), material='oak'), solid)
    world.add_body(Body('ear', (64., 62., .5), radius=.05))
    return world, solid


def test_voxel_cells_and_labels_change_only_through_edit():
    solid = VoxelSolid.block((.2, .1, .1), .1, 'oak')
    with pytest.raises(ValueError, match='read-only'):
        solid.cells[0, 0, 0] = False
    revision = solid.revision
    cells = solid.cells.copy()
    cells[0, 0, 0] = False
    solid.edit(cells=cells)
    assert solid.revision == revision + 1 and solid.occupied == 1
    with pytest.raises(ValueError):
        solid.edit(cells=np.ones((3, 3, 3), bool))
    with pytest.raises(ValueError):
        solid.edit(cells=np.zeros_like(solid.cells), effective_mass_kg=1.)
    assert solid.revision == revision + 1                 # rejected edits change nothing
    solid.edit(effective_mass_kg=.5)
    assert solid.revision == revision + 2 and solid.mass == pytest.approx(.5)


def test_every_consumer_refuses_a_shape_its_body_has_not_caught_up_with():
    world, solid = plank_world()
    sim = CoupledSimulator(world)
    cells = solid.cells.copy()
    cells[3] = False
    solid.edit(cells=cells)
    before = world.to_dict()
    camera = Camera((64., 62., .5), (64., 64., .05), width=16, height=12)
    port = BodyPort(world, 'ear')
    bodies = list(world.mechanics.bodies.values())
    for consume in (lambda: world.step_mechanics(1e-3), lambda: port.observe(camera),
                    lambda: observer_scene(sim, center=(64., 64.)),
                    lambda: world.acoustics.occlusion((64., 66., .05), (64., 62., .05), bodies,
                                                      geometry=world.geometry)):
        with pytest.raises(RuntimeError, match='stale geometry'):
            consume()
    assert world.to_dict() == before
    world.refresh_body_geometry('plank')
    body = world.mechanics.bodies['plank']
    mass, _, inertia = solid.mass_properties()
    assert body.geometry_revision == solid.revision
    assert body.mass == pytest.approx(mass) and np.allclose(body.inertia_local, inertia)
    world.step_mechanics(1e-3)
    port.observe(camera)
    observer_scene(sim, center=(64., 64.))


def test_surface_engraving_keeps_body_and_solid_revisions_equal():
    world, solid = plank_world()
    before = world.mechanics.bodies['plank'].mass
    removed = world.engrave_surface('plank', 0., 0., .05, 1e10, 'iron')
    body = world.mechanics.bodies['plank']
    assert removed > 0 and body.geometry_revision == solid.revision
    assert body.mass == pytest.approx(before - removed)
    world.step_mechanics(1e-3)


def test_deformable_boundary_is_shared_by_acoustics_and_observer():
    world = World(6, mechanics='cpu')   # CPU deformable owner without a contact material
    world.mechanics.ground_z = -100.
    world.add_deformable('wall', DynamicTetSolid(TetModel.cube(2, 2, 2, .1), 1e6, .2, 1000.), [64., 64.9, 0.])
    source, ear = (64.1, 66., .1), (64.1, 64., .1)
    assert world.acoustics.occlusion(source, ear, [], surfaces=world.deformable_surfaces()) == pytest.approx(.3)
    assert world.acoustics.occlusion(source, ear, []) == 1.
    (entry,) = observer_scene(CoupledSimulator(world), center=(64., 64.))['deformables']
    surface = world.deformable_surface('wall')
    assert entry['id'] == 'wall' and entry['revision'] == surface.revision
    assert np.array_equal(entry['vertices'], surface.vertices_m)
