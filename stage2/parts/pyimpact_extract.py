"""PyImpact 충돌음 합성부 발췌(버리는 코드).
출처: ThreeDWorld 1.13.0.0, tdw/add_ons/py_impact.py(_get_object_modes, get_impact_sound의 진폭 처리, _synth_impact_modes, get_size)와
tdw/physics_audio/modes.py(Modes). Copyright 2020 Massachusetts Institute of Technology, BSD-2-Clause(pyimpact_data/TDW_LICENSE.txt).
바꾼 것: TDW·pydub 의존 제거, 난수 생성기를 인자로 받음, 재료 자료를 이 폴더에서 읽음. 계산은 원문 그대로 옮겼다."""
import json, math, os
import numpy as np
import scipy.signal as sg

DATA = os.path.join(os.path.dirname(__file__), 'pyimpact_data')
FS = 44100


class Modes:
    def __init__(self, frequencies, powers, decay_times):
        self.frequencies, self.powers, self.decay_times = frequencies, powers, decay_times

    def sum_modes(self, fs=FS, resonance=1.0):
        synth_sound = np.empty
        for i in range(len(self.frequencies)):
            H_dB = 80 + self.powers[i]
            L_ms = self.decay_times[i] * H_dB / 60
            mLen = math.ceil(L_ms / 1e3 * fs)
            tt = np.arange(0, mLen) / fs
            mode = np.cos(2 * math.pi * self.frequencies[i] * tt) * (10 ** (self.powers[i] / 20))
            env = 10 ** (-(tt * (60 / (self.decay_times[i] * resonance / 1e3))) / 20)
            mode = mode * env
            synth_sound = mode if i == 0 else Modes.mode_add(synth_sound, mode)
        return synth_sound

    @staticmethod
    def mode_add(a, b):
        if len(a) < len(b):
            c = b.copy(); c[:len(a)] += a
        else:
            c = a.copy(); c[:len(b)] += b
        return c


def get_size(extents_sum):
    """원문 그대로. 두 번째 분기(s <= 0.02)는 첫 분기(s <= 0.1)에 가려 닿지 않는다(원문의 결함)."""
    s = extents_sum
    if s <= 0.1: return 0
    elif s <= 0.02: return 1
    elif s <= 0.5: return 2
    elif s <= 1: return 3
    elif s <= 3: return 4
    elif s <= 10: return 5
    return 6


def material_data(name, size):
    with open(os.path.join(DATA, f'{name}_{size}_mm.json')) as f:
        return json.load(f)


def object_modes(data, rng):
    """원문 _get_object_modes: 재료 자료의 중심값에 정규 잡음을 더해 모드 10개를 뽑는다."""
    f = p = t = None
    for jm in range(10):
        jf = 0
        while jf < 20: jf = data['cf'][jm] + rng.normal(0, data['cf'][jm] / 10)
        jp = data['op'][jm] + rng.normal(0, 10)
        jt = 0
        while jt < 0.001: jt = data['rt'][jm] + rng.normal(0, data['rt'][jm] / 10)
        f = np.array([jf]) if f is None else np.append(f, jf)
        p = np.array([jp]) if p is None else np.append(p, jp)
        t = np.array([jt * 1e3]) if t is None else np.append(t, jt * 1e3)
    return Modes(f, p, t)


def synth_impact_modes(m1, m2, mass, r1, r2):
    h = Modes.mode_add(m1.sum_modes(resonance=r1), m2.sum_modes(resonance=r2))
    if len(h) == 0: return None
    max_t = min(0.001 * mass, 2e-3)                       # 접촉 시간을 질량으로 정한다(원문)
    frc = np.sin(np.linspace(0, np.pi, int(np.ceil(max_t * FS))))
    x = sg.fftconvolve(h, frc)
    return x / abs(np.max(x))


class PairState:
    """원문 CollisionAudioInfo에 해당: 물체 쌍마다 첫 충돌의 모드·속도를 기억한다."""
    def __init__(self):
        self.count, self.m1, self.m2, self.init_speed = 0, None, None, None


def impact_sound(state, rng, velocity, normals, mat1, size1, amp1, mass1, mat2, size2, amp2, mass2, r1=0.5, r2=0.5, initial_amp=0.5, prevent_distortion=True):
    """원문 get_impact_sound의 계산 순서. 첫 충돌의 진폭은 속도와 무관하고(amp1 * initial_amp), 그 뒤 충돌만 첫 충돌 속도에 비례한다."""
    speed = math.sqrt(float(np.sum(np.square(velocity)))); nvel = velocity / np.linalg.norm(velocity)
    normal_speed = float(np.mean([speed * np.cos(np.arccos(np.clip(np.dot(n / np.linalg.norm(n), nvel), -1, 1))) for n in normals]))
    mass = min(mass1, mass2)
    if state.count == 0:
        # 원문 그대로: obj1_modes = secondary 재료(먼저 뽑음), obj2_modes = primary 재료. 그런데 합성에서 obj1은 primary 공명과,
        # obj2는 secondary 공명과 짝지어지고 진폭 비(amp2/amp1)는 obj2(= primary 재료)에 걸린다. 이름과 짝이 뒤바뀐 원문의 혼동이다
        state.m1 = object_modes(material_data(mat2, size2), rng)
        state.m2 = object_modes(material_data(mat1, size1), rng)
        state.amp = amp1 * initial_amp
        state.m2.decay_times = state.m2.decay_times + 20 * np.log10(amp2 / amp1)
        sound = synth_impact_modes(state.m1, state.m2, mass, r1, r2)
        amp = state.amp; state.init_speed = normal_speed
    else:
        amp = state.amp * normal_speed / state.init_speed
        state.m1.powers = state.m1.powers + rng.normal(0, 2, len(state.m1.powers))
        state.m2.powers = state.m2.powers + rng.normal(0, 2, len(state.m2.powers))
        sound = synth_impact_modes(state.m1, state.m2, mass, r1, r2)
    if sound is None: return None
    state.count += 1
    if prevent_distortion and abs(amp) > 0.99: amp = 0.99
    return amp * sound / np.max(np.abs(sound))
