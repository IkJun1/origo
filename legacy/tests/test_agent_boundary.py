import json
import sys
from pathlib import Path

import numpy as np
import pytest

from systema.i_integration.agent_boundary import (AgentProcess, AgentProtocolError, apply_action,
                                    encode_frame, observe_and_act, validate_action)
from systema.i_integration.interfaces import BodyPort, SensoryFrame
from systema.k_mechanics.mechanics import Body
from systema.o_optics.optics import Camera
from systema.vec import v3
from systema.w_world.world import World


def _action(force=(0, 0, 0), sound=None):
    return {"protocol": 1, "kind": "action", "force_n": list(force), "sound": sound}


def test_reject_hidden_state_queries_and_malformed_force():
    for invalid in [dict(_action(), get_world=True), _action((float('nan'), 0, 0)),
                    _action((3000, 0, 0)), _action((1500, 1500, 0)),
                    dict(_action(), sound={"frequency_hz": 440}),
                    dict(_action(), protocol=2), dict(_action(), protocol=True),
                    dict(_action(), force_n=[True, 0, 0]), _action((10**400, 0, 0))]:
        with pytest.raises(AgentProtocolError):
            validate_action(invalid)


def test_invalid_action_has_no_world_side_effect():
    w = World(); w.add_body(Body('agent', v3(10, 10, 2)))
    port = BodyPort(w, 'agent')
    with pytest.raises(AgentProtocolError):
        apply_action(port, _action((3000, 0, 0)))
    assert np.array_equal(w.mechanics.bodies['agent'].force, v3())


def test_out_of_process_roundtrip_and_no_truth_fields():
    w = World(seed=12345); w.add_body(Body('agent', v3(10, 10, 2)))
    port = BodyPort(w, 'agent')
    camera = Camera((10, 5, 2), (10, 10, 2), width=8, height=6)
    agent_script = Path(__file__).resolve().parents[1] / 'examples' / 'agent_zero.py'
    with AgentProcess([sys.executable, str(agent_script)]) as agent:
        observation = port.observe(camera, audio_duration=.002, audio_sample_rate=1000)
        payload = encode_frame(observation)
        assert not any(k in json.dumps(payload) for k in ('12345', 'entity_ids', 'material_strength', 'world_seed', 'agent'))
        result = observe_and_act(port, camera, agent, audio_duration=.002, audio_sample_rate=1000)
        assert result['force_n'] == [0, 0, 0]


def test_process_rejects_unexpected_fields(tmp_path):
    p = tmp_path / 'bad_agent.py'
    p.write_text('import sys,json\nfor x in sys.stdin:\n print(json.dumps({"protocol":1,"kind":"action","force_n":[0,0,0],"sound":None,"world":True}),flush=True)\n')
    w = World(); w.add_body(Body('agent', v3(10, 10, 2)))
    with AgentProcess([sys.executable, str(p)]) as agent:
        with pytest.raises(AgentProtocolError):
            agent.act(BodyPort(w, 'agent').observe(Camera(width=4, height=3), audio_duration=.001, audio_sample_rate=1000))


def test_agent_timeout_is_bounded(tmp_path):
    p = tmp_path / 'slow_agent.py'
    p.write_text('import sys,time\nfor line in sys.stdin:\n time.sleep(30)\n')
    w = World(); w.add_body(Body('agent', v3(10, 10, 2)))
    frame = BodyPort(w, 'agent').observe(Camera(width=4, height=3), audio_duration=.001, audio_sample_rate=1000)
    with AgentProcess([sys.executable, str(p)], timeout_s=.2) as agent:
        with pytest.raises(AgentProtocolError, match='timed out'):
            agent.act(frame)


def test_agent_timeout_when_child_does_not_read(tmp_path):
    p = tmp_path / 'nonreader.py'
    p.write_text('import time\ntime.sleep(3)\n')
    frame = SensoryFrame(0., np.zeros((512, 256, 3), dtype=np.uint8),
                         np.empty(0), np.empty(0), None)
    with AgentProcess([sys.executable, str(p)], timeout_s=.2) as agent:
        with pytest.raises(AgentProtocolError, match='timed out'):
            agent.act(frame)


def test_agent_force_and_sound_are_validated_before_application():
    w = World(); w.add_body(Body('agent', v3(10, 10, 2)))
    port = BodyPort(w, 'agent')
    apply_action(port, _action((1, 2, 3), {"frequency_hz": 440, "amplitude_pa_m": .1, "duration_s": .1}))
    assert np.array_equal(w.mechanics.bodies['agent'].force, v3(1, 2, 3))
    assert len(w.acoustics.events) == 1


def test_agent_can_continue_after_large_observation(tmp_path):
    """Repeated pipe exchanges must not leave a stalled reader behind."""
    p = tmp_path / 'reader.py'
    p.write_text('import sys,json\nfor line in sys.stdin:\n json.loads(line)\n print(json.dumps({"protocol":1,"kind":"action","force_n":[0,0,0],"sound":None}),flush=True)\n')
    frame = SensoryFrame(0., np.zeros((512, 256, 3), dtype=np.uint8),
                         np.empty(0), np.empty(0), None)
    with AgentProcess([sys.executable, str(p)], timeout_s=3) as agent:
        for _ in range(3):
            assert agent.act(frame)['force_n'] == [0., 0., 0.]
