"""Strict v3 body-frame actions and external sensor-only motor prototype."""
from pathlib import Path
import numpy as np
import pytest
from systema.i_integration.agent_boundary import validate_action,apply_action,AgentProtocolError
from systema.i_integration.interfaces import BodyPort
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World
from systema.i_integration.demos.living_agent_demo import run_agent_probe


def sample_action(**updates):
    d=dict(protocol=3,kind='action',force_n_local=[0.,10.,0.],
           force_point_local_m=None,sound=None)
    d.update(updates)
    return d


def test_v3_body_frame_force_transform_and_world_torque():
    w=World(3);w.mechanics.ground_z=-100.
    b=w.add_body(Body('actor',(64.,64.,3.),radius=.5))
    b.orientation[:]=[np.sqrt(.5),0.,0.,np.sqrt(.5)]
    port=BodyPort(w,'actor')
    apply_action(port,sample_action())
    assert np.allclose(b.force,(-10,0,0),atol=1e-12)
    assert np.allclose(b.torque,(0,0,0))
    b.force[:]=0
    apply_action(port,sample_action(force_point_local_m=[.5,0,0]))
    assert np.allclose(b.force,(-10,0,0),atol=1e-12)
    assert b.torque[2]==pytest.approx(5.)


def test_v3_strict_schema_refuses_world_coordinate_leakage():
    malformed=sample_action(force_n=[0,0,0])
    with pytest.raises(AgentProtocolError,match='version-3'):
        validate_action(malformed)
    with pytest.raises(AgentProtocolError,match='force magnitude'):
        validate_action(sample_action(force_n_local=[1800,1800,0]))
    with pytest.raises(AgentProtocolError):
        validate_action(sample_action(force_n_local=[float('nan'),0,0]))


def test_v3_static_body_cannot_be_moved():
    w=World()
    w.add_body(Body('fixed',(64,64,1),static=True))
    before=w.to_dict()
    with pytest.raises(ValueError,match='static'):
        apply_action(BodyPort(w,'fixed'),sample_action())
    assert w.to_dict()==before


def test_actual_external_forward_agent_moves_body_inside_living_world(tmp_path):
    script=Path(__file__).resolve().parents[1]/'examples'/'agent_forward.py'
    result=run_agent_probe(tmp_path/'forward.json',seed=11,steps=10,
                           dt=.02,agent_script=script)
    assert result['process_protocol']==3
    assert not result['zero_action_baseline']
    initial=result['agent_body_initial_m']
    final=result['agent_body_final_m']
    assert final[1]>initial[1]+.002
    assert final[2]<initial[2]
    assert len(result['rgb_unique_colors_per_frame'])==10
