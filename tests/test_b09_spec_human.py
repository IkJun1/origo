"""감각 사양 '사람'(B_REQUIREMENTS BD2·BD6·3절). 기준은 돌리기 전에 적었다:
- 계약: 사람 관측 필드(두 눈 넓은 시야 256² + 가운데 오목 128², 두 귀 32 kHz 47대역, 촉각 384칸 × 압력·미끄러짐·온도·진동, 근육 긴장)에
  정답 이름이 없다. 잡음은 기본과 같다.
- 촉각 칸(A 코어, BD6): 384칸 = 몸통·팔 48칸을 6칸(방위 2 × 높이 3)으로, 손 48칸을 2칸으로 나눈 것이다. 가는 칸의 거친 칸은 문서의 96칸 규칙과
  같고, 한 거친 칸 안에서 나누는 축을 따라 다른 점은 다른 가는 칸이다. 실제 접촉에서 가는 칸을 묶어 더하면 거친 칸(I02 touch)과 같다(rtol 1e-5).
- 진동(100~250 Hz): 몸 부위(7개)마다 닿은 상대 속도(m/s)의 2차 차분 실효값을 그 부위에서 힘이 가장 큰 칸에 둔다. 탁자를 고르게 누르는 손은
  1 cm/s 밑, 그 손등에 1.4 kg 돌을 30 cm에서 떨어뜨리면(닿는 속도 약 2.4 m/s) 0.1 m/s 넘게, 고르게 누를 때 최댓값의 10배 넘게.
  (구현하며 바꾼 측정량. 처음 기준은 '법선 힘의 2차 차분이 누르는 힘의 5% 밑'이었고 두 번 실패했다: 칸마다면 면 접촉의 점 사이 힘 나눔이 스텝마다
  흔들려 칸 힘의 12~35%, 손 합이면 35~50 Hz ±1.5 N 흔들림과 한 스텝 튐으로 12%. 2 ms 스텝 풀이기의 잡음이 재려는 띠에 그대로 들어간다.
  힘 대신 몸의 움직임(속도)은 풀이기 잡음을 적분해 매끄럽다. 새 기준은 돌리기 전에 적었다.)
- 근육 긴장: 탁자를 누르는 손의 구동 힘이 그 손 칸 법선 힘의 합과 10% 안에서 같다(팔 무게는 A가 받친다). 빈손은 2 N 밑.
- 귀(32 kHz + 머리 그림자, Brown·Duda 1998 구형 머리): 왼쪽 2 m 음원의 두 귀 크기 차가 4 kHz에서 8~20 dB, 500 Hz에서 0~5 dB(사람 값의 범위),
  앞 음원은 1 dB 밑. 두 귀 시간차 0.4~0.7 ms(왼쪽이 먼저). 그림자 없이 32 kHz와 16 kHz로 그린 1 kHz 소리 크기가 0.5 dB 안에서 같다.
- 눈: 두 눈 넓은 시야 (2, 256, 256, 3), 오목 (2, 128, 128, 3). 오목은 넓은 시야의 가운데(25 px)를 확대한 것이다(줄인 오목과 가운데의 평균 차가
  25 px 옆 자리와의 차의 절반 밑). 3 m 앞 개체의 오목 두 눈 시차가 6~13 px(기하 9.6 px).
- 세계는 사양과 무관하다(BD3): 같은 시드·같은 행동이면 사람과 기본의 몸 안 신호·고유 감각 원값이 같다."""
import numpy as np
import pytest
from origo.b_body import contract_c as CC
from origo.b_body.bbody import SPECS
from origo.b_body.env import Env
from origo.a_acoustics.acoustics import Renderer, BLOCK
from origo.i_interface import contract, body_spec as bs
from origo.w_world.world import World


def test_human_contract():
    O = CC.obs_dtype('human')
    for n in O.names: assert not any(f in n for f in CC.FORBIDDEN), n
    assert O['vision'].shape == (2, 256, 256, 3) and O['fovea'].shape == (2, 128, 128, 3)
    assert O['hearing'].shape == (2, CC.BANDS_HUMAN) and CC.BANDS_HUMAN == 47 and O['touch'].shape == (384, 4) and O['tension'].shape == (2, 2)
    assert SPECS['human'] == SPECS['basic']


# ---- 촉각 칸 ----
def coarse_rule(part, p, half):
    """문서의 96칸 규칙(core hooks.cpp 주석): 몸통 방위 8 × 위아래, 팔 방위 4 × 위아래, 손 6면 × 2 × 2."""
    if part <= 4:
        s = 8 if part == 0 else 4; a = np.arctan2(p[1], p[0]) + np.pi; k = min(s - 1, int(a / (2 * np.pi) * s))
        return [0, 16, 24, 32, 40][part] + 2 * k + int(p[2] > 0)
    r = p / half; ax = int(np.argmax(np.abs(r))); face = 2 * ax + int(r[ax] > 0)
    return (48 if part == 5 else 72) + 4 * face + 2 * int(r[(ax + 1) % 3] > 0) + int(r[(ax + 2) % 3] > 0)


def test_fine_cells_nest_in_coarse():
    w = World(seed=0, threads=2); w.add_agent(0.0, 0.0, 0.0); a = w.agents[0]; rng = np.random.default_rng(0)
    parts = [a['torso'], a['upper'][0], a['upper'][1], a['fore'][0], a['fore'][1], a['hand'][0], a['hand'][1]]
    caps = [(bs.TORSO['half_len'], bs.TORSO['radius'])] + [(bs.UPPER['length'] / 2 - bs.UPPER['radius'], bs.UPPER['radius'])] * 2 + [(bs.FORE['length'] / 2 - bs.FORE['radius'], bs.FORE['radius'])] * 2
    half = np.array(bs.HAND['half']); seen = set()
    for part, b in enumerate(parts):
        for _ in range(2000):
            if part <= 4:
                hl, r = caps[part]; t = rng.uniform(0, 2 * np.pi); z = rng.uniform(-hl - r, hl + r); p = np.array([r * np.cos(t), r * np.sin(t), z]); nl = [np.cos(t), np.sin(t), 0.0]
            else:
                p = rng.uniform(-1, 1, 3) * half; ax = rng.integers(3); p[ax] = half[ax] * rng.choice([-1, 1]); nl = np.eye(3)[ax] * np.sign(p[ax])
            f = int(w.core.touch_cell(b, *p, *nl)); seen.add(f)
            assert bs.FINE_TO_COARSE[f] == coarse_rule(part, p, half), (part, p, f)
    assert seen == set(range(384))                                       # 모든 가는 칸이 몸 겉의 어딘가다


def press_world():
    """오른손이 탁자(윗면 0.95 m)를 1 cm 더 눌러 약 30 N으로 민다."""
    w = World(seed=0, threads=2); w.add_agent(0.0, 0.0, 0.0)
    w.add_object('granite', 'box', [0.08, 0.08, 0.475], [0.44, -0.25, 0.475], static=True)
    r = contract.zero_row()[None].copy(); r[0, 3:6] = [0.30, 0.25, 0.0]; r[0, 6:9] = [0.44, -0.25, 0.95 + bs.HAND['half'][2] - 0.01 - bs.TORSO['z']]; r[0, 23:25] = 1.0
    return w, r


HAND_R = slice(288 + 48, 384)


def test_fine_touch_vibration_and_tension():
    w, r = press_world(); steady = []
    for t in range(100):
        w.control_tick(r)
        if t >= 80: steady.append((w.last_touch_fine[0].copy(), w.last_tension[0].copy(), w.last_touch[0].copy()))
    F, Tn, C = steady[-1]
    assert np.allclose(np.add.reduceat(F[:, :3], bs.FINE_STARTS, axis=0), C, rtol=1e-5, atol=1e-6)
    Fn = F[HAND_R, 0]; assert 20 < Fn.sum() < 45, Fn.sum()
    assert abs(Tn[1, 0] / Fn.sum() - 1) <= 0.10 and Tn[0, 0] < 2.0, (Tn, Fn.sum())
    vmax = 0.0
    for Fs, _, _ in steady:
        assert Fs[HAND_R, 3].max() < 0.01, Fs[HAND_R, 3].max()
        vmax = max(vmax, Fs[HAND_R, 3].max())
    hand = w.core.poses64(np.array([w.agents[0]['hand'][1]], np.uint32))[0, :3]
    w.add_object('granite', 'box', [0.04] * 3, hand + [0, 0, bs.HAND['half'][2] + 0.04 + 0.30], sleep_allowed=False)
    hit = 0.0
    for _ in range(40):
        w.control_tick(r); hit = max(hit, w.last_touch_fine[0, HAND_R, 3].max())
    assert hit > 0.1 and hit > 10 * vmax, (hit, vmax)


# ---- 귀 ----
def ears(src_xy, freq=None, fs=32000, shadow=True, ticks=30, noise=False):
    """듣는 개체 0(원점, 앞 +x)과 말하는 개체 1. 발성 파형(16 kHz)을 이어 붙여 A 소리 작업으로 그린 듣는 쪽 두 귀(마지막 15틱)."""
    w = World(seed=0, threads=2); w.add_agent(0.0, 0.0, 0.0); w.add_agent(*src_xy, 0.0)
    rd = Renderer(2, fs=fs, shadow=shadow); out = []; g = np.random.default_rng(1)
    for t in range(ticks):
        tick = (t + 1) * 5; s = np.arange(t * 160, (t + 1) * 160) / 16000
        v = np.zeros((2, 160), np.float32); v[1] = g.standard_normal(160) * 0.5 if noise else 0.5 * np.sin(2 * np.pi * freq * s)
        out.append(rd.render(w.acoustics.plan(tick, v))[0].copy())
    return np.concatenate(out[-15:], axis=1)


def ild(x): return 20 * np.log10(np.sqrt((x[0] ** 2).mean()) / np.sqrt((x[1] ** 2).mean()))


def test_head_shadow_ild_itd_and_rate():
    assert ears((0.0, 2.0), 4000).shape == (2, 15 * 2 * BLOCK)
    assert 8 <= ild(ears((0.0, 2.0), 4000)) <= 20
    assert 0 <= ild(ears((0.0, 2.0), 500)) <= 5
    assert abs(ild(ears((2.0, 0.0), 4000))) < 1
    x = ears((0.0, 2.0), noise=True); L = 32
    cc = [np.dot(x[0, L:-L], x[1, L + d:len(x[1]) - L + d]) for d in range(-L, L + 1)]
    lag = (np.argmax(cc) - L) / 32000                                    # 오른귀가 늦으면 양수
    assert 0.4e-3 <= lag <= 0.7e-3, lag
    a = ears((0.0, 2.0), 1000, fs=32000, shadow=False); b = ears((0.0, 2.0), 1000, fs=16000, shadow=False)
    assert abs(20 * np.log10(np.sqrt((a ** 2).mean()) / np.sqrt((b ** 2).mean()))) < 0.5


# ---- 눈 ----
def shift(L, R, maxd=20):
    """L(c) ≈ R(c − d)인 d(가로 줄의 평균 차가 가장 작은 것)."""
    L = L.astype(float).mean(2); R = R.astype(float).mean(2)
    err = [np.abs(L[:, maxd:-maxd] - R[:, maxd - d:R.shape[1] - maxd - d]).mean() for d in range(-maxd, maxd + 1)]
    return int(np.argmin(err)) - maxd


def test_eyes_fovea_and_stereo():
    import cv2
    env = Env(seed=0, n_agents=2, spec='human', render=True, sound=False)
    try:
        o = env.reset()
        for _ in range(8): o = env.step(CC.still(2))
    finally:
        env.close()
    V, Fv = o['vision'][0], o['fovea'][0]
    assert V.shape == (2, 256, 256, 3) and Fv.shape == (2, 128, 128, 3) and V.any() and Fv.any()
    c = 128; h = 12; crop = lambda dx, dy=0: V[0, c - h + dy:c + h + 1 + dy, c - h + dx:c + h + 1 + dx].astype(float)
    small = cv2.resize(Fv[0], (2 * h + 1, 2 * h + 1), interpolation=cv2.INTER_AREA).astype(float); err = lambda *d: np.abs(small - crop(*d)).mean()
    # 장면 구조는 지평선(위아래)뿐이다: 2배 기준은 위아래로 잰다. 좌우 구조(다른 개체)는 해 방향 고침(A114) 뒤 땅과 밝기가 비슷해져 가운데가 가장 잘 맞는지만 본다
    assert err(0) < 0.5 * min(err(0, 25), err(0, -25)) and err(0) < min(err(25), err(-25)), [err(0), err(25), err(-25), err(0, 25), err(0, -25)]
    d = shift(Fv[0], Fv[1]); assert 6 <= abs(d) <= 13, d


def test_world_independent_of_spec():
    outs = {}
    for spec in ('basic', 'human'):
        env = Env(seed=2, n_agents=1, spec=spec, render=False, sound=False)
        try:
            o = env.reset()
            for t in range(20):
                a = CC.still(1); a['torso'][0, 0] = 0.8; o = env.step(a)
            outs[spec] = o
        finally:
            env.close()
    assert outs['human']['tick'][0] == outs['basic']['tick'][0] and outs['human']['touch'].shape == (1, 384, 4)
    assert np.array_equal(outs['human']['body'], outs['basic']['body']) and np.array_equal(outs['human']['proprio'], outs['basic']['proprio'])
