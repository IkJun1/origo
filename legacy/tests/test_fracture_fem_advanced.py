import numpy as np
import pytest
from systema.s_solids.fem import TetModel
from systema.s_solids.fracture_fem import DamageableTetMesh

def setup():
    mesh=TetModel.cube(2,1,1,pitch=.1)
    model=DamageableTetMesh(mesh,1e6,.25,100.,2000.,damage_rate_per_s=2.,regularization=0)
    fixed=np.where(mesh.xyz[:,0]==0)[0]
    f=np.zeros_like(mesh.xyz);f[mesh.xyz[:,0]==.2,0]=1e4
    return model,fixed,f

def test_damage_appears_and_is_irreversible():
    d,fixed,loads=setup()
    report=d.advance(fixed,loads,.01)
    assert report.strain_energy_j>0
    assert report.damage.max()>0
    before=report.damage.copy()
    d.advance(fixed,loads*.01,.01)
    assert np.all(d.damage>=before)

def test_mass_accounting_when_elements_deactivate():
    d,fixed,loads=setup()
    for _ in range(5):
        try:r=d.advance(fixed,loads,.3,break_damage=.5)
        except ValueError:break  # isolated nodes become underconstrained after complete failure
        if not d.mesh.active.any():break
    assert np.isclose(d.intact_mass_kg+d.debris_mass_kg,d.initial_mass_kg)
    assert sum(f.volume() for f in d.fragments())==pytest.approx(d.intact_mass_kg/d.density)

def test_damage_snapshot_round_trip():
    d,fixed,f=setup();d.advance(fixed,f,.01)
    copy=DamageableTetMesh.from_dict(d.to_dict())
    assert np.allclose(copy.damage,d.damage)
    assert np.array_equal(copy.mesh.active,d.mesh.active)
    assert copy.initial_mass_kg==pytest.approx(d.initial_mass_kg)
