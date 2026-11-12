import pytest
from systema.i_integration.experiments import run_all

def test_all_ten_scenarios():
    r=run_all()
    assert len(r)==10
    assert r['stone_knapping']['pieces']==2
    assert r['stone_knapping']['mass_error_kg']<1e-9
    assert r['fire']['reactions']>0
    assert r['fire']['mass_error_kg']<1e-5
    assert r['building']['joint_model']=='compliant_spring'
    assert r['building']['joint_extension_m']==pytest.approx(
        r['building']['distance_m']-r['building']['joint_length_m'])
    assert r['pottery']['material']=='ceramic'
    assert r['hunting']['damage']>0
    assert r['riding']['mounted']
    assert r['vocal_signal']['heard']
    assert r['inscription']['mass_removed_kg']>0
