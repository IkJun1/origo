"""발성 합성(B_REQUIREMENTS BD5). 기준은 돌리기 전에 적었다:
- 모음 /a/(f0 120 Hz, F1 700, F2 1200, F3 2600, 70 dB, 유성 1)을 0.5초 합성하면: 음높이(자기상관)가 120 Hz ±2%, LPC(18차, 16 kHz의 흔한 차수 FS/1000 + 2. 처음 10차였는데 A151로 공명이 8개가 되어 10차로는 F1·F2가 하나로 뭉친다)로 찾은 공명 가운데
  F1·F2에 가장 가까운 것이 ±10%, RMS 음압이 70 dB ±1 dB(20 µPa 기준).
- 마찰음(유성 0, 마찰 대역 4 kHz): 스펙트럼 중심이 4 kHz ±20%, 주기가 없다(자기상관 둘째 봉우리 < 0.3).
- 같은 매개변수 열이면 비트 같은 파형. 크기 0이면 0. 범위 밖(f0 1,000 Hz, 크기 > 0)은 거부하고 조용하다(BI3).
- 세계 안: 2 m 떨어진 개체가 합성한 모음을 내면 다른 개체의 귀에 그 음높이(120 Hz ±3%)가 들린다."""
import numpy as np
from origo.b_body.voice import Voice, FS
from origo.b_body.bbody import BBody
from origo.b_body import contract_c as CC
from origo.i_interface import contract

VOWEL = [120.0, 70.0, 1.0, 700.0, 1200.0, 2600.0, 4000.0]


def run(params, ticks=50, n=1):
    v = Voice(n, seed=3); return np.concatenate([v.synth(np.tile(params, (n, 1)), t) for t in range(ticks)], 1)


def pitch(x):
    x = x - x.mean(); r = np.correlate(x, x, 'full')[len(x) - 1:]; lo, hi = int(FS / 400), int(FS / 60)
    i = lo + int(np.argmax(r[lo:hi])); return FS / i, r[i] / r[0]


def lpc_formants(x, order=18):
    x = np.append(x[0], x[1:] - 0.63 * x[:-1]) * np.hamming(len(x)); r = np.correlate(x, x, 'full')[len(x) - 1:len(x) + order]
    from scipy.linalg import solve_toeplitz
    a = np.concatenate([[1], -solve_toeplitz(r[:order], r[1:order + 1])]); roots = [z for z in np.roots(a) if z.imag > 0]
    return np.sort(np.angle(roots) * FS / (2 * np.pi))


def test_vowel_pitch_formants_level():
    x = run(VOWEL)[0].astype(float)
    f, _ = pitch(x[1600:]); assert abs(f / 120 - 1) <= 0.02, f
    F = lpc_formants(x[1600:4800])
    for want in (700, 1200): assert np.min(np.abs(F / want - 1)) <= 0.10, (want, F)
    spl = 20 * np.log10(np.sqrt(np.mean(x[1600:] ** 2)) / 20e-6); assert abs(spl - 70) <= 1.0, spl


def test_fricative_is_noise_band():
    x = run([120.0, 60.0, 0.0, 700.0, 1200.0, 2600.0, 4000.0])[0].astype(float)
    P = np.abs(np.fft.rfft(x)) ** 2; f = np.fft.rfftfreq(len(x), 1 / FS); cen = (P * f).sum() / P.sum()
    assert abs(cen / 4000 - 1) <= 0.2, cen
    assert pitch(x)[1] < 0.3


def test_deterministic_silent_and_rejects_out_of_range():
    assert np.array_equal(run(VOWEL, 10), run(VOWEL, 10))
    assert not run([0.0, 0.0, 0, 0, 0, 0, 0], 3).any()
    b = BBody(2, seed=1); a = CC.still(2); a['voice'][0] = VOWEL; a['voice'][1] = [1000.0, 60, 1, 700, 1200, 2600, 4000]
    S = np.zeros(2, contract.SENSE); S['version'] = contract.VERSION; S['body'][:, 7] = 1
    C = b.act(a, S)
    assert b.rejected.tolist() == [0, 1] and C['voice'][0].any() and not C['voice'][1].any()


def test_voice_heard_by_other_agent():
    from origo.w_world.world import World
    from origo.i_interface.puppet import Puppet
    w = World(seed=0, threads=2, air=dict(half=8.0, height=6.0)); w.add_agent(0, 0, 0); w.add_agent(2.0, 0, np.pi)
    pa, pb = Puppet(w, 0), Puppet(w, 1); x = run(VOWEL, 60)[0]; ears = []
    for i in range(80):
        pa.voice = x[i * 160:(i + 1) * 160] if i < 60 else np.zeros(160, np.float32)
        w.control_tick(np.stack([pa.apply(), pb.apply()]))
        if w.acoustics.out is not None: ears.append(w.acoustics.out[1, 0].copy())
    y = np.concatenate(ears).astype(float); seg = y[np.argmax(np.abs(y) > 1e-4):][:4000]
    f, _ = pitch(seg); assert abs(f / 120 - 1) <= 0.03, f
