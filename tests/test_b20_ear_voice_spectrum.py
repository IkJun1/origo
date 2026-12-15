"""귀 대역과 발성 스펙트럼(A151, human-mind 보고). 기준은 돌리기 전에 적었다:
- 귀(기본·사람 사양): 흰 잡음을 1,000틱 들으면(처음 30틱으로 적었는데 창 약 25개 평균이라 무작위 퍼짐만 ±38%였다) 모든 대역의 평균 세기가 0보다 크고, 대역 너비로 나눈 밀도가 중앙값의 ±20% 안이다(흰 잡음은 평평하다).
  고치기 전에는 500 Hz 밑 대역 6개가 늘 0이었다.
- 귀: 150·250·350 Hz 순음의 밀도가 가장 큰 대역이 그 주파수를 담은 대역에서 2대역 안이다(칸을 나눌 때 주파수가 밀리지 않는다).
- 발성: 가운데 모음(f0 110 Hz, F1·F2·F3 500·1,500·2,500 Hz)의 옥타브 대역 세기(500 Hz 대역 기준)가 손실 있는 고른 관(공명 무한 개,
  같은 원천·방사·대역폭)과 250 Hz~4 kHz 옥타브와 4.8~7 kHz에서 ±3 dB 안이다. 고치기 전에는 4 kHz 옥타브가 수십 dB 작았다.
- 귀(human-mind 후속 11-3, A161): 150 Hz 순음(진폭 0.02·1·20 Pa)을 0.6초 들어도 모든 틱·대역의 세기가 0 이상이다.
  고치기 전에는 float32 누적합의 빼기에서 대역의 2.5~12 %가 음수였다(가장 작은 값 −1.5e−5 Pa²)."""
import numpy as np
import pytest
from scipy.signal import freqz
from origo.b_body.bbody import BBody
from origo.b_body import contract_c as CC
from origo.b_body.voice import Voice, FS, BW
from origo.i_interface import contract


def hear(spec, x):
    """파형 x (두 귀 같은 소리, 틱마다 한 블록) → 틱마다 청각 (틱, 대역) 귀 0."""
    b = BBody(1, 0, spec=spec); S = np.zeros(1, contract.sense_dtype(spec)); S['body'][:, 6:8] = 1; blk = S['audio'].shape[2]; out = []
    for t in range(len(x) // blk):
        S['tick'] = t; S['audio'][0] = x[t * blk:(t + 1) * blk]; out.append(b.sense(S)['hearing'][0, 0].copy())
    return np.array(out)


def edges_hz(spec):
    return np.geomspace(100, 7000, CC.BANDS + 1) if spec == 'basic' else CC.EDGES_HUMAN


@pytest.mark.parametrize('spec', ['basic', 'human'])
def test_ear_bands_never_empty_and_flat_for_white_noise(spec):
    fs = 16000 if spec == 'basic' else 32000; e = edges_hz(spec)
    H = hear(spec, np.random.default_rng(0).standard_normal(fs // 100 * 1000).astype(np.float32))[5:].mean(0)
    assert (H > 0).all(), np.flatnonzero(H <= 0)
    d = H / np.diff(e); assert np.abs(d / np.median(d) - 1).max() <= 0.2, np.round(d / np.median(d), 2)


@pytest.mark.parametrize('f', [150.0, 250.0, 350.0])
def test_ear_tone_lands_in_its_band(f):
    t = np.arange(16000 // 100 * 10) / 16000; H = hear('basic', (np.sin(2 * np.pi * f * t)).astype(np.float32))[5:].mean(0)
    e = edges_hz('basic'); want = np.searchsorted(e, f) - 1
    assert abs(int(np.argmax(H / np.diff(e))) - want) <= 2, (np.argmax(H / np.diff(e)), want)


@pytest.mark.parametrize('spec', ['basic', 'human'])
def test_ear_bands_never_negative(spec):
    fs = 16000 if spec == 'basic' else 32000; t = np.arange(fs // 100 * 60) / fs
    for A in (0.02, 1.0, 20.0):
        H = hear(spec, (A * np.sin(2 * np.pi * 150 * t)).astype(np.float32))
        assert H.min() >= 0, (A, H.min())


def tube(f, poles):
    """손실 있는 아날로그 공명(직류 이득 1)의 곱 |H(f)|."""
    s = 2j * np.pi * f; H = np.ones_like(f, complex)
    for F, B in poles: sg, W = np.pi * B, 2 * np.pi * F; H *= (sg * sg + W * W) / ((s + sg) ** 2 + W * W)
    return np.abs(H)


def test_neutral_vowel_matches_uniform_tube():
    f0 = 110.0; v = Voice(1, seed=0); p = np.array([[f0, 70.0, 1.0, 500.0, 1500.0, 2500.0, 4000.0]])
    x = np.concatenate([v.synth(p, t) for t in range(100)], 1)[0].astype(float)
    n = int(round(FS / f0 * 50)); seg = x[4000:4000 + n]                         # 0.25초 뒤 약 50주기
    P = np.abs(np.fft.rfft(seg * np.hanning(n))) ** 2; fr = np.fft.rfftfreq(n, 1 / FS)
    k = np.arange(1, int(7000 / f0) + 1); fk = k * f0
    a = np.exp(-2 * np.pi * 100.0 / FS); src = np.abs(freqz([1 - a], [1, -a], worN=fk, fs=FS)[1]) ** 2 * np.abs(1 - np.exp(-2j * np.pi * fk / FS))
    poles = list(zip((500.0, 1500.0, 2500.0), BW)) + [(F, 0.07 * F) for F in np.arange(3500.0, 400000.0, 1000.0)]
    ref = (src * tube(fk, poles)) ** 2
    syn = np.array([P[np.abs(fr - h) <= f0 / 2].sum() for h in fk])              # 고조파 하나의 세기(창으로 번진 것까지)
    bands = [(177, 354), (354, 707), (707, 1414), (1414, 2828), (2828, 5657), (4800, 7000)]
    def lv(E): return np.array([10 * np.log10(E[(fk >= lo) & (fk < hi)].sum()) for lo, hi in bands])
    d = lv(syn) - lv(ref); d -= d[1]
    assert np.abs(d).max() <= 3.0, np.round(d, 1)
