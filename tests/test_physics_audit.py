"""Measured independent physics acceptance artifacts have SI bounds."""
import json
import pytest
from systema.i_integration.physics_audit import run_physics_audit


def test_independent_consistency_report_includes_real_residuals(tmp_path):
    dest=tmp_path/'audit.json'
    result=run_physics_audit(dest,seed=7,include_subprocess=False)
    assert result['passed']
    assert result['scenario_count']==len(result['measurements'])
    assert result['scenario_count']>=6
    assert all(x['passed'] and x['measured']<=x['maximum']
               and x['units'] for x in result['measurements'])
    assert result['living']['plants']==2
    assert result['living']['animals']==1
    assert json.loads(dest.read_text())==result


def test_two_external_agents_pass_measured_impulse_audit(tmp_path):
    report=run_physics_audit(tmp_path/'agents.json',seed=42)
    assert report['cooperative_grip']['process_count']==2
    assert report['cooperative_grip']['grasp_count']==2
    assert report['measurements'][-1]['name']=='two_agent_world_impulse'
    assert report['measurements'][-1]['measured']<1e-6


@pytest.mark.parametrize('invalid_seed',(-1,True,1.25,2**32))
def test_invalid_seed_fails_before_file_creation(tmp_path,invalid_seed):
    dest=tmp_path/'bad.json'
    with pytest.raises(ValueError):
        run_physics_audit(dest,seed=invalid_seed)
    assert not dest.exists()
