"""EXP09 소리(REQUIREMENTS 4절)와 그 요구 A01·A02·A04·I02. 기준은 돌리기 전에 적었다(ACCURACY_TARGET P 표):
- A02 지연: 듣는 귀에 소리가 닿는 시각 = 발성 시각 + 거리/음속 + 출력 지연(20 ms, A50) ±1 표본(62.5 µs). 사건 시각 지연 ≤ 50 ms(2 m).
- A02 거리: 2 m → 4 m에서 레벨이 −6.0 dB ±2 dB.
- A02 가림: 같은 거리에서 벽(2 m 높이)이 가리면 5 dB 넘게 작아지고, 높은 소리(2 kHz)가 낮은 소리(300 Hz)보다 3 dB 넘게 더 줄어든다.
- A04 두 귀: 옆에서 오는 소리는 가까운 귀에 먼저 닿는다. 두 귀 시간차 = 귀 간격(0.18 m)/음속 ±2 표본.
- A01: 사건 없는 소리는 없다(가만히 선 두 개체의 귀는 0). 돌과 나무 충돌음의 스펙트럼 중심이 20% 넘게 다르다. 충격량이 2배면 +6.0 dB ±0.5 dB.
- I02(A04): 별도 프로세스 B의 발성 파형이 계약으로 들어가 다른 개체의 청각 묶음에 도착하고, 두 번 돌리면 같다(결정론)."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet
from origo.a_acoustics import acoustics as A

FS = A.FS


def world2(d, yaw_b=np.pi, wall=False):
    w = World(seed=0, threads=2, air=dict(half=8.0, height=6.0))
    w.add_agent(0, 0, 0); w.add_agent(d, 0, yaw_b)
    if wall: w.add_object('granite', 'box', [0.05, 1.0, 1.0], [d / 2, 0, 1.0], static=True)
    return w, Puppet(w, 0), Puppet(w, 1)


def speak(w, pa, pb, wave, ticks=40):
    """개체 0이 wave(16 kHz, 1 m 음압)를 내고, 개체 1의 두 귀 신호를 모은다."""
    out = []; n = len(wave) // 160
    for i in range(ticks):
        pa.voice = wave[i * 160:(i + 1) * 160].astype(np.float32) if i < n else np.zeros(160, np.float32)
        w.control_tick(np.stack([pa.apply(), pb.apply()])); out.append(w.acoustics.out[1].copy())
    pa.voice = np.zeros(160, np.float32)
    return np.concatenate(out, axis=1), w.clock.tick


def tone(fs=(300.0, 2000.0), dur=0.2):
    t = np.arange(int(dur * FS)) / FS; return sum(np.sin(2 * np.pi * f * t) for f in fs) / len(fs)


def onset(x, thr=1e-3): return int(np.nonzero(np.abs(x) > thr)[0][0])


def db(x): return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-30)


def band(x, f):
    X = np.abs(np.fft.rfft(x)); fr = np.fft.rfftfreq(len(x), 1 / FS); return 20 * np.log10(X[np.argmin(np.abs(fr - f))] + 1e-30)


def test_a02_delay_and_distance():
    res = {}
    for d in (2.0, 4.0):
        w, pa, pb = world2(d); t0 = w.clock.tick
        ears, _ = speak(w, pa, pb, tone())
        mouth, E = w.acoustics.heads(); r = np.linalg.norm(E[1, 0] - mouth[0]); c = 331.3 * np.sqrt(w.air.T_at(mouth[0]) / 273.15)
        expect = (r / c + A.LAG / FS) * FS                                 # 첫 블록 시작(t0)부터의 표본
        assert abs(onset(ears[0]) - expect) <= 1.5, (d, onset(ears[0]), expect)
        assert (r / c + A.LAG / FS) <= 0.050
        res[d] = db(ears[0])
    assert abs((res[4.0] - res[2.0]) + 6.0) <= 2.0, res


def test_a02_occlusion_level_and_spectrum():
    w0, a0, b0 = world2(3.0); open_, _ = speak(w0, a0, b0, tone())
    w1, a1, b1 = world2(3.0, wall=True); hid, _ = speak(w1, a1, b1, tone())
    assert db(open_[0]) - db(hid[0]) > 5.0
    lo = band(open_[0], 300) - band(hid[0], 300); hi = band(open_[0], 2000) - band(hid[0], 2000)
    assert hi - lo > 3.0, (lo, hi)


def test_a04_interaural_time_difference():
    w, pa, pb = world2(3.0, yaw_b=np.pi / 2)                               # 듣는 개체가 옆으로 섰다: 오른귀(−y 몸 기준)가 말하는 쪽
    ears, _ = speak(w, pa, pb, tone())
    _, E = w.acoustics.heads(); mouth = w.acoustics.heads()[0][0]
    near = int(np.argmin(np.linalg.norm(E[1] - mouth, axis=1)))
    itd = onset(ears[1 - near]) - onset(ears[near])
    expect = (np.linalg.norm(E[1, 1 - near] - mouth) - np.linalg.norm(E[1, near] - mouth)) / 343.0 * FS
    assert itd > 0 and abs(itd - expect) <= 2 and abs(expect - 0.18 / 343 * FS) < 2


def test_a01_no_event_no_sound():
    w, pa, pb = world2(2.0)
    for _ in range(50): w.control_tick(np.stack([pa.apply(), pb.apply()]))
    assert not np.any(w.acoustics.out)


def test_a01_material_spectrum_and_impulse_level():
    def centroid(x):
        X = np.abs(np.fft.rfft(x)); f = np.fft.rfftfreq(len(x), 1 / FS); return (X * f).sum() / X.sum()
    st = A.impact_wave((0, 1, 2, 3), ['stone', 'stone'], [0, 0], 0.2, 0.1); wd = A.impact_wave((0, 1, 2, 3), ['wood_hard', 'wood_hard'], [0, 0], 0.2, 0.1)
    assert abs(centroid(st) - centroid(wd)) > 0.2 * min(centroid(st), centroid(wd))
    x1 = A.impact_wave((0, 1, 2, 3), ['stone', None], [1, 5], 0.2, 0.05); x2 = A.impact_wave((0, 1, 2, 3), ['stone', None], [1, 5], 0.2, 0.10)
    assert abs(20 * np.log10(np.abs(x2).max() / np.abs(x1).max()) - 6.02) <= 0.5
    w, pa, pb = world2(2.0)                                                # 실제 충돌 사건: 떨어진 돌이 개체 1 앞에서 울린다
    o = w.add_object('granite', 'box', [0.03, 0.03, 0.03], [1.5, 0.3, 0.5])
    got = []
    for _ in range(60): w.control_tick(np.stack([pa.apply(), pb.apply()])); got.append(np.abs(w.acoustics.out[1]).max())
    assert max(got) > A.P_MIN and w.acoustics.log


def test_i02_voice_through_contract_deterministic():
    from origo.w_world.runner import Runner
    outs = []
    for _ in range(2):
        w = World(seed=0, threads=2, air=dict(half=8.0, height=6.0)); w.add_agent(0, 0, 0); w.add_agent(2.0, 0, np.pi)
        r = Runner(w, render=False, sound=True, b_procs=True, fake=None, b_voice=(0,))
        try:
            r.run(0.5); outs.append(r.S['audio'].copy())
        finally:
            r.close()
    assert np.abs(outs[0][1]).max() > 0.05                                # 1 Pa 발성이 2 m에서 약 0.5 Pa로 들린다
    assert np.array_equal(outs[0], outs[1])
