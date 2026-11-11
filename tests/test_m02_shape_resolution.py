"""M02: free-shape voxelization, resolution change and mesh/voxel agreement (NUMERICS 7: M2-*)."""
from collections import Counter
import math

import numpy as np
import pytest

from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import get_material

AXES = np.array([.12, .08, .05])
CENTRE = np.array([.013, -.007, .004])


def ellipsoid(points):
    return np.sum(((points - CENTRE)/AXES)**2, axis=1) <= 1.


def flint_ellipsoid(pitch):
    return VoxelSolid.from_shape(ellipsoid, CENTRE - AXES - pitch, CENTRE + AXES + pitch, pitch, 'flint')


def analytic():
    volume = 4/3*math.pi*np.prod(AXES)
    mass = get_material('flint').density*volume
    a2 = AXES**2
    return volume, mass, mass/5*np.array([a2[1] + a2[2], a2[0] + a2[2], a2[0] + a2[1]])


def test_free_shape_volume_centre_and_inertia_converge_with_pitch():
    volume, mass, inertia = analytic()
    errors = {}
    for pitch in (.02, .01, .005):
        solid = flint_ellipsoid(pitch)
        m, com, tensor = solid.mass_properties()
        assert np.abs(com - CENTRE).max() <= pitch/2, pitch
        errors[pitch] = (abs(solid.occupied*solid.cell_volume/volume - 1),
                         float(np.abs(np.diag(tensor)/inertia - 1).max()))
        assert m == pytest.approx(get_material('flint').density*solid.occupied*solid.cell_volume, rel=1e-12)
    assert errors[.005][0] <= .01 and errors[.005][1] <= .02
    assert errors[.005][0] < errors[.02][0] and errors[.005][1] < errors[.02][1]


@pytest.mark.parametrize('pitch', [.005, .02])
def test_resampling_keeps_total_mass_and_frame(pitch):
    source = VoxelSolid.from_shape(ellipsoid, CENTRE - AXES - .01, CENTRE + AXES + .01, .01, 'flint',
                                   material_at=lambda p: np.where(p[:, 0] < CENTRE[0], 'flint', 'oak'))
    mass, com, _ = source.mass_properties()
    copy = source.resampled(pitch)
    new_mass, new_com, _ = copy.mass_properties()
    assert copy.pitch == pitch and abs(new_mass/mass - 1) <= 1e-12
    assert np.linalg.norm(new_com - com) <= pitch
    assert set(copy.material_palette) == {'flint', 'oak'}


def mesh_checks(solid):
    vertices, triangles = solid.to_surface_mesh()
    directed = Counter((int(a), int(b)) for tri in triangles for a, b in zip(tri, np.roll(tri, -1)))
    unbalanced = sum(1 for (a, b), n in directed.items() if directed.get((b, a), 0) != n)
    v = vertices[triangles]
    enclosed = float(np.einsum('ij,ij->i', v[:, 0], np.cross(v[:, 1], v[:, 2])).sum()/6)
    return unbalanced, enclosed/(solid.occupied*solid.cell_volume) - 1


def test_two_material_machining_keeps_mesh_closed_and_material_masses_exact():
    pitch = .005
    tool = VoxelSolid.from_shape(lambda p: np.all(np.abs(p) <= [.075, .02, .01], axis=1),
                                 [-.075, -.02, -.01], [.075, .02, .01], pitch, 'flint',
                                 material_at=lambda p: np.where(p[:, 0] < -.025, 'oak', 'flint'))
    density = {m: get_material(m).density for m in ('flint', 'oak')}
    for step, centre in enumerate([(.075, 0, .01), (.04, .02, 0), (0., -.02, .01), (-.03, .02, -.01), (-.075, 0, 0)]):
        before = tool.mass
        removed = tool.removed_volume_ball(centre, .02, 1e12, 1e12)
        assert removed > 0, step
        assert abs(sum(tool.last_removed_material_masses.values()) - (before - tool.mass)) <= 1e-12*before
        unbalanced, volume_error = mesh_checks(tool)
        assert unbalanced == 0 and abs(volume_error) <= 1e-12, step
        for name, mass in tool.mass_by_material().items():
            cells = np.count_nonzero(tool.cells & (tool.material_labels == tool.material_palette.index(name)))
            assert abs(mass - density[name]*cells*tool.cell_volume) <= 1e-12*mass, (step, name)
    assert set(tool.mass_by_material()) == {'flint', 'oak'}
