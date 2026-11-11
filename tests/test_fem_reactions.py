"""Static support forces balance applied force and torque, including fixed loads."""
import numpy as np
import pytest

from systema.s_solids.fem import TetModel
from systema.s_solids.fracture_fem import DamageableTetMesh


@pytest.mark.parametrize('damaged', [False,True])
def test_support_reactions_balance_offset_load_and_moment_without_mutation(damaged):
    mesh=TetModel.cube(4,2,2,.1)
    mesh.xyz+=np.array([3.,-2.,5.])
    fixed=np.flatnonzero(np.isclose(mesh.xyz[:,0],3.))
    loads=np.zeros_like(mesh.xyz)
    loads[-1]=[2.,-3.,-10.]
    loads[fixed[0]]=[7.,4.,1.]
    before=mesh.xyz.copy()
    if damaged:
        model=DamageableTetMesh(mesh,1e9,.2,1e6,1000.)
        model.damage[:]=.3
        result=model._elastic_solve(fixed,loads)
        assert np.array_equal(model.damage,np.full(len(mesh.tets),.3))
    else:
        result=mesh.solve(1e9,.2,fixed,loads)
    free=np.setdiff1d(np.arange(len(mesh.xyz)),fixed)
    assert np.array_equal(result.reaction_forces[free],np.zeros((len(free),3)))
    balance=loads+result.reaction_forces
    assert np.linalg.norm(balance.sum(axis=0))<1e-9
    assert np.linalg.norm(np.cross(mesh.xyz,balance).sum(axis=0))<1e-9
    assert np.array_equal(mesh.xyz,before)


def test_fully_fixed_body_reactions_cancel_load_without_creating_energy():
    mesh=TetModel.cube(1,1,1,.1)
    loads=np.zeros_like(mesh.xyz);loads[0]=[2.,3.,4.]
    result=mesh.solve(1e9,0.,range(len(mesh.xyz)),loads)
    assert np.array_equal(result.reaction_forces,-loads)
    assert result.strain_energy_j==0.
    assert np.array_equal(result.displacement,np.zeros_like(mesh.xyz))


@pytest.mark.parametrize('damaged', [False,True])
def test_nonfinite_load_at_fixed_node_cannot_produce_nan_reaction(damaged):
    mesh=TetModel.cube(1,1,1,.1)
    loads=np.zeros_like(mesh.xyz);loads[0,0]=np.nan
    fixed=range(len(mesh.xyz))
    with pytest.raises(ValueError,match='finite'):
        if damaged:
            DamageableTetMesh(mesh,1e9,.2,1e6,1000.)._elastic_solve(fixed,loads)
        else:
            mesh.solve(1e9,.2,fixed,loads)


def test_nonfinite_stiffness_is_rejected_even_when_every_node_is_fixed():
    mesh=TetModel.cube(1,1,1,.1)
    with pytest.raises(ValueError,match='elastic'):
        mesh.solve(np.nan,0.,range(len(mesh.xyz)),np.zeros_like(mesh.xyz))
