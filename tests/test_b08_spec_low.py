"""감각 사양 '낮음'(B_REQUIREMENTS BD2·3절). 기준은 돌리기 전에 적었다:
- 계약: 낮음 관측 필드(시각 64², 청각 한 귀, 촉각 24칸, 냄새·맛 없음)에 정답 이름이 없다. '사람' 사양은 아직 없다고 분명히 거부한다.
- 변환: 시각 = 원본 영상의 2×2 평균(잡음 ±6 + 내림 1 안)이고 두 프레임에 한 번만 바뀐다(15.6 Hz). 청각 = 두 귀 평균의 4 kHz 밑 대역. 촉각 = 손 면마다 두 칸의 압력 평균.
- 잡음: 고유 감각 잡음 표준편차가 기본의 2배 ±20%.
- 세계는 사양과 무관하다(BD3): 같은 시드·같은 행동이면 기본과 낮음의 몸 안 신호·고유 감각 원값이 같다(잡음 전 값: 몸 안 신호는 잡음이 없다). Env(spec='low')가 20스텝 돈다."""
import numpy as np
import pytest
from wsim.b_body import contract_c as CC
from wsim.b_body.bbody import BBody
from wsim.b_body.env import Env
from wsim.i_interface import contract
from wsim.w_world.world import World


def test_low_contract():
    assert CC.OBS_LOW.names == ('version', 'tick', 'rejected', 'vision', 'hearing', 'touch', 'proprio', 'body', 'air', 'mouth')
    for n in CC.OBS_LOW.names: assert not any(f in n for f in CC.FORBIDDEN), n
    assert CC.OBS_LOW['vision'].shape == (64, 64, 3) and CC.OBS_LOW['hearing'].shape == (1, CC.BANDS_LOW) and CC.OBS_LOW['touch'].shape == (24, 1)
    with pytest.raises(ValueError): CC.obs_dtype('human')


def senses():
    w = World(seed=0, threads=2); w.add_agent(0.0, 0.0, 0.0)
    for _ in range(20): w.control_tick(contract.zero_row()[None])
    S = contract.build_senses(w, w.clock.tick, 0); S['audio'] = np.random.default_rng(0).standard_normal((1, 2, 160)).astype(np.float32) * 0.1
    S['touch'][0, 48:, 0] = np.arange(48, dtype=np.float32); return S


def test_low_transform():
    S = senses(); img = np.random.default_rng(1).integers(0, 255, (1, 128, 128, 3), dtype=np.uint8)
    b, lo = BBody(1, 5), BBody(1, 5, spec='low')
    O, L = b.sense(S, img), lo.sense(S, img)
    v = img.astype(np.int32); want = (v[:, 0::2, 0::2] + v[:, 1::2, 0::2] + v[:, 0::2, 1::2] + v[:, 1::2, 1::2]) / 4   # 잡음 없는 원본의 2×2 평균
    lo2 = BBody(1, 5, spec='low'); assert np.array_equal(lo2.sense(S, img)['vision'], lo2._low_img)
    assert L['vision'].shape == (1, 64, 64, 3) and np.abs(L['vision'] - want).max() <= 7   # 낮음 잡음 ±6 + 정수 내림
    S2 = S.copy(); S2['frame_tick'] = 16; img2 = np.zeros_like(img)
    assert np.array_equal(lo.sense(S2, img2)['vision'], L['vision'])                    # 홀수 프레임은 앞 영상 그대로
    assert np.allclose(L['hearing'][0, 0], O['hearing'][0, :, :CC.BANDS_LOW].mean(0), rtol=1e-6)
    P = np.asarray(S['touch'][0, 48:, 0], float).reshape(12, 2, 2).mean(2).ravel()
    assert np.allclose(L['touch'][0, :, 0], P, rtol=0.5, atol=1.0)                       # 압력 잡음(낮음 14%) 안


def test_low_noise_doubled():
    S = senses(); raw = np.asarray(S['hand_pos'], np.float32).reshape(1, 6); d = {}
    for spec in ('basic', 'low'):
        b = BBody(1, 9, spec=spec); e = []
        for t in range(300):
            S['tick'] = t; e.append(b.sense(S)['proprio'][0, 6:12] - raw[0])   # 손 위치: 몸통 속도 3 + 자세 1 + 팔꿈치 2 다음
        d[spec] = np.std(e)
    assert abs(d['low'] / d['basic'] / 2 - 1) <= 0.2, d


def test_world_independent_of_spec_and_env_runs():
    outs = {}
    for spec in ('basic', 'low'):
        env = Env(seed=2, n_agents=1, spec=spec, render=False, sound=False)
        try:
            o = env.reset()
            for t in range(20):
                a = CC.still(1); a['torso'][0, 0] = 0.8; o = env.step(a)
            outs[spec] = o
        finally:
            env.close()
    assert outs['low']['vision'].shape == (1, 64, 64, 3) and outs['low']['tick'][0] == outs['basic']['tick'][0]
    assert np.array_equal(outs['low']['body'], outs['basic']['body'])
