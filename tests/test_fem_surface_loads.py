"""Surface interpolation preserves applied point force and its moment."""
import numpy as np
import pytest

from systema.s_solids.fem import TetModel


def test_linear_face_weights_preserve_multiple_forces_and_moments():
    mesh=TetModel([[0,0,0],[1,0,0],[0,1,0],[0,0,1]],[[0,1,2,3]])
    points=np.array([[1/3,1/3,1/3],[.2,.3,0.]])
    forces=np.array([[2.,-3.,5.],[-1.,4.,2.]])
    before=mesh.xyz.copy()
    loads=mesh.surface_point_forces(points,forces)
    expected=np.array([[0.,0.,0.],[2.,-3.,5.],[2.,-3.,5.],[2.,-3.,5.]])/3.
    expected[:3]+=np.array([.5,.2,.3])[:,None]*forces[1]
    assert np.allclose(loads,expected,atol=1e-12,rtol=0.)
    assert np.allclose(loads.sum(axis=0),forces.sum(axis=0),atol=1e-12)
    assert np.allclose(np.cross(mesh.xyz,loads).sum(axis=0),
                       np.cross(points,forces).sum(axis=0),atol=1e-12)
    assert np.array_equal(mesh.xyz,before)


def test_internal_face_is_rejected_until_exposed_by_element_deactivation():
    mesh=TetModel([[0,0,0],[1,0,0],[0,1,0],[0,0,1],[1,1,1]],
                  [[0,1,2,3],[1,2,3,4]])
    with pytest.raises(ValueError,match='boundary'):
        mesh.surface_point_forces([[1/3,1/3,1/3]],[[0,0,1]])
    mesh.deactivate([False,True])
    loads=mesh.surface_point_forces([[1/3,1/3,1/3]],[[0,0,1]])
    assert np.allclose(loads[1:4,2],1/3)
    assert np.array_equal(loads[4],[0.,0.,0.])


@pytest.mark.parametrize('points,forces', [
    ([[2,2,2]],[[1,0,0]]), ([[.05,.05,.05]],[[1,0,0]]),
    ([[np.nan,0,0]],[[1,0,0]]), ([[0,0,0]],[[np.inf,0,0]]),
    ([[0,0,0]],[[1,0]]),
])
def test_invalid_surface_load_never_changes_model(points,forces):
    mesh=TetModel.cube(1,1,1)
    before=mesh.xyz.copy()
    active=mesh.active.copy()
    with pytest.raises(ValueError):
        mesh.surface_point_forces(points,forces)
    assert np.array_equal(mesh.xyz,before)
    assert np.array_equal(mesh.active,active)
