"""I02: A↔B 계약 v0. 고정 필드, 정답 차단(물체 ID·전역 좌표·재료 이름 없음), 비정상 입력 거부, 별도 프로세스 잠금 걸음의 결정론(7.1절)."""
import numpy as np
import pytest
from conftest import run
from origo.i_interface import contract as C, scripted
from origo.w_world.world import World
from origo.w_world.runner import Runner

SENSE_FIELDS = ('version', 'tick', 'frame_tick', 'torso_vel', 'posture', 'gaze', 'gaze_yaw', 'shoulder_q', 'elbow', 'wrist_q', 'hand_pos', 'hand_q', 'hand_vel', 'grip', 'saturated',
                'grip_force', 'grip_torque', 'touch', 'audio', 'smell', 'smoke', 'oxygen', 'eaten', 'taste', 'air_temp', 'mouth_touch', 'water', 'body')
CMD_FIELDS = ('version', 'tick', 'torso', 'hand_x', 'hand_q', 'hand_v', 'stiff', 'ff', 'grip', 'wrap', 'eat', 'voice', 'gaze', 'posture', 'gaze_yaw', 'throw')


def test_fields_fixed_and_no_ground_truth_names():
    assert C.SENSE.names == SENSE_FIELDS and C.CMD.names == CMD_FIELDS
    for n in C.SENSE.names + C.CMD.names:
        assert not any(f in n for f in C.FORBIDDEN), n


def world_at(x, y, yaw):
    w = World(seed=0, threads=1); w.add_agent(x, y, yaw); return w


def test_sense_is_body_relative():
    """같은 몸 상태를 다른 전역 위치·방향에 두면 감각 묶음이 같다(전역 좌표가 새지 않는다)."""
    a, b = world_at(0, 0, 0.0), world_at(5, -3, 1.0)
    for w in (a, b):
        for c in range(30): w.control_tick(np.stack([scripted.command(0, c * 0.01)[0]]))
    Sa, Sb = C.build_senses(a, 0, 0), C.build_senses(b, 0, 0)
    # 어깨·손목 q는 뺀다: 위팔 축 둘레 비틀림은 수동 공 관절의 자유도라(A11) 두 실행에서 다르게 흐른다
    for f in ('torso_vel', 'hand_pos', 'hand_q', 'hand_vel', 'elbow'):
        assert np.allclose(Sa[f], Sb[f], atol=1e-2), f              # 누출이면 m 단위로 다르다. 1e-2는 단정밀도 풀이 잡음(위치 ≤ 2 mm, 속도 ≤ 4 mm/s) 몫


def test_proprio_matches_numpy_reference(small_world):
    w = small_world; run(w, 40)
    S = C.build_senses(w, w.clock.tick, 0)
    ids = np.array([[a['torso'], *a['upper'], *a['fore'], *a['hand']] for a in w.agents], np.uint32)
    X = w.core.poses64(ids.ravel()).reshape(len(w.agents), 7, 13); p, q, v = X[..., 0:3], X[..., 3:7], X[..., 7:10]
    qti = C.qconj(q[:, :1])
    assert np.allclose(S['hand_pos'], C.qrot(qti, p[:, 5:7] - p[:, :1]), atol=1e-5)
    assert np.allclose(S['hand_vel'], C.qrot(qti, v[:, 5:7] - v[:, :1]), atol=1e-4)
    assert np.allclose(np.abs(np.einsum('nhi,nhi->nh', S['hand_q'], C.qmul(qti, q[:, 5:7]))), 1, atol=1e-5)
    assert (S['grip'][:, 1] == 1).all()


def cmd_bytes(**over):
    row, g = scripted.command(0, 0.3); b = bytearray(C.pack_cmd(row, g, 50))
    c = np.frombuffer(b, C.CMD)[0].copy()
    for k, v in over.items(): c[k] = v
    return c.tobytes()


@pytest.mark.parametrize('bad,why', [(dict(version=9), 'version'), (dict(tick=51), 'tick'), (dict(stiff=[2, 1]), 'range'), (dict(grip=[7, 0]), 'range'),
                                     (dict(voice=np.full(160, 1e5)), 'range'), (dict(hand_x=np.full((2, 3), np.nan)), 'nonfinite'), (dict(torso=[50, 0, 0]), 'range')])
def test_bad_commands_rejected(bad, why):
    row, g, reason = C.unpack_cmd(cmd_bytes(**bad), 50)
    assert reason == why and np.array_equal(row, C.zero_row()) and g == (0, 0)


def test_good_command_round_trip_and_size():
    row, g = scripted.command(0, 0.3)
    r2, g2, reason = C.unpack_cmd(C.pack_cmd(row, g, 50), 50)
    assert reason is None and np.array_equal(r2, row) and g2 == g
    assert C.unpack_cmd(b'xx', 50)[2] == 'size'


def lockstep(n, corrupt=0):
    from conftest import small_world
    w = small_world.__wrapped__(); r = Runner(w, render=False, sound=False, b_procs=True, fake=None, corrupt_every=corrupt)
    try:
        for _ in range(n): r.control_tick()
        return w.state_hash(), r.rejected
    finally:
        r.close()


def test_separate_process_lockstep_deterministic_and_rejects():
    h1, rej1 = lockstep(150); h2, rej2 = lockstep(150)
    assert h1 == h2 and rej1 == rej2 == 0
    h3, rej3 = lockstep(150, corrupt=10)
    assert rej3 > 0 and h3 != h1                                  # 비정상 명령은 거부되고 영 명령이 들어간다(기록됨)


def test_gaze_yaw_command_range():
    """고개 좌우 돌리기(A125): ±1.3 rad 안이면 통과해 그대로 나오고, 범위 밖·유한하지 않으면 명령 전체를 거부한다."""
    row = C.zero_row()
    for y, ok in ((1.2, True), (-1.3, True), (1.4, False), (float('nan'), False)):
        b = C.pack_cmd(row, (0, 0), 50, gaze_yaw=y); rows, G, wraps, V, why = C.unpack_cmds(np.frombuffer(b, C.CMD).copy(), 50)
        assert (why[0] is None) == ok, (y, why)
        if ok: assert abs(C.unpack_gaze_yaw(np.frombuffer(b, C.CMD))[0] - y) < 1e-6


def test_gaze_command_range():
    """고개 숙임(A62): 범위 안이면 통과해 그대로 나오고, 범위 밖·유한하지 않으면 명령 전체를 거부한다."""
    row = C.zero_row()
    for g, ok in ((0.7, True), (-0.6, True), (1.5, False), (float('nan'), False)):
        b = C.pack_cmd(row, (0, 0), 50, gaze=g); rows, G, wraps, V, why = C.unpack_cmds(np.frombuffer(b, C.CMD).copy(), 50)
        assert (why[0] is None) == ok, (g, why)
        if ok: assert abs(C.unpack_gaze(np.frombuffer(b, C.CMD))[0] - g) < 1e-6
