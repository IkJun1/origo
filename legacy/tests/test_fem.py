import numpy as np
import pytest
from systema.s_solids.fem import TetModel

def test_cube_has_positive_volume_and_symmetric_stiffness():
    m=TetModel.cube(2,2,2,.1)
    assert len(m.tets)==48
    assert m.volume()==pytest.approx(.2**3)
    K=m.assemble(1e8,.3)
    assert np.allclose((K-K.T).toarray(),0,atol=1e-7)

def test_small_load_elastic_and_large_load_tensile_failure():
    m=TetModel.cube(2,2,2,.1)
    fixed=np.where(m.xyz[:,2]==0)[0]
    top=np.where(m.xyz[:,2]==.2)[0]
    small=np.zeros_like(m.xyz);small[top,2]=1e3/len(top)
    r=m.solve(1e9,.25,fixed,small)
    assert r.displacement[top,2].mean()>0
    assert r.strain_energy_j>0
    assert not m.failure_mask(r,35e6).any()
    large=small*1000
    r2=m.solve(1e9,.25,fixed,large)
    assert m.failure_mask(r2,35e6).any()
    before=m.volume()
    m.deactivate(m.failure_mask(r2,35e6))
    assert m.volume()<before

def test_rigid_translation_zero_strain_fem():
    m=TetModel.cube(1,1,1,.1)
    result=m.solve(1e8,.2,list(range(len(m.xyz))),np.zeros_like(m.xyz))
    assert result.strain_energy_j==pytest.approx(0)
    assert np.allclose(result.stress,0)
