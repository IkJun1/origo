"""발성 합성(B_REQUIREMENTS BD5): 조음 매개변수 7개 → 입 1 m 앞 음압 파형(16 kHz, 제어 틱마다 160 표본). 원천-필터 모형(Klatt 꼴, 직렬 공명).
  매개변수: [음높이 f0 Hz, 크기 dB SPL(입 1 m 앞, 0이면 소리 없음), 유성 몫 0~1, F1, F2, F3 Hz, 마찰 대역 가운데 Hz]
- 유성: 성대 펄스열(f0) → 두 번의 1극 저역(100 Hz, 성대 원천의 −12 dB/옥타브) → 공명 F1·F2·F3(대역폭 60·90·150 Hz, 직류 이득 1)
  → 고정 높은 공명 F4~F8(A151: 17.5 cm 고른 관의 3.5·4.5·5.5·6.5·7.5 kHz, F3이 3 kHz를 넘으면 그만큼 올린다, 대역폭 0.07 F, 직류 이득 1) → 입술 방사(1차 차분, +6 dB/옥타브).
  높은 공명이 없으면 F3 위가 공명마다 −12 dB/옥타브로 꺾여 고른 관보다 2.5 kHz에서 18 dB, 5 kHz에서 62 dB 작았다.
- 무성: 잡음(계수기 난수: 시드, 개체, 틱) → 마찰 대역 통과(가운데 주파수, Q 3).
- 섞음 = 유성 몫 × 유성 + (1 − 유성 몫) × 무성. 크기: 섞은 신호의 평균 제곱을 시상수 30 ms로 따라가며 목표 RMS(20 µPa × 10^(dB/20))가 되게 이득을 곱한다.
- 같은 매개변수 열 → 같은 파형(결정론). 필터 상태·위상·평균 제곱은 틱을 넘어 이어진다(state/load).
shortcut: 매개변수는 틱(10 ms) 안에서 일정하다(틱 경계에서 계수가 바뀐다). 콧소리·떨림·성대 펄스 모양은 없다. 비음 공명이 없다.
  기식 잡음(유성음에 섞이는 숨소리)이 없다: 섞을 양을 정할 매개변수가 없어서다. 사람 녹음 판별에 모자라면 매개변수를 하나 더해 넣는다(A151)."""
import numpy as np
from scipy.signal import lfilter

FS, N = 16000, 160
RANGES = np.array([[50, 500], [0, 100], [0, 1], [150, 1200], [500, 3500], [1200, 4500], [500, 7900]], float)
BW = (60.0, 90.0, 150.0)
HIGH = np.array([3500.0, 4500.0, 5500.0, 6500.0, 7500.0])   # 고른 관(17.5 cm)의 넷째~여덟째 공명, A151
TAU_MS = 0.03
P0 = 20e-6


def valid(p):
    """매개변수 (n, 7)가 범위 안인가(크기 0이면 소리 없음으로 나머지를 보지 않는다)."""
    p = np.asarray(p, float); ok = np.isfinite(p).all(1)
    inr = ((p >= RANGES[:, 0]) & (p <= RANGES[:, 1])).all(1)
    return ok & ((p[:, 1] <= 0) | inr) & (p[:, 1] >= 0) & (p[:, 1] <= 100)


def resonator(F, B):
    r = np.exp(-np.pi * B / FS); c = 2 * r * np.cos(2 * np.pi * F / FS); a = np.array([1.0, -c, r * r]); return np.array([a.sum()]), a   # 직류 이득 1


class Voice:
    def __init__(self, n, seed=0):
        self.n, self.seed = n, int(seed); self.reset()

    def reset(self):
        n = self.n; self.phase = np.zeros(n); self.z = np.zeros((n, 6 + len(HIGH), 2)); self.prev = np.zeros(n); self.ms = np.zeros(n)

    def synth(self, params, tick):
        """params (n, 7) → 파형 (n, 160) float32. 크기 0이면 0(상태를 비운다)."""
        params = np.asarray(params, float); out = np.zeros((self.n, N), np.float32)
        for k in range(self.n):
            f0, L, v, F1, F2, F3, Ff = params[k]
            if L <= 0: self.phase[k] = 0; self.z[k] = 0; self.prev[k] = 0; self.ms[k] = 0; continue
            ph = self.phase[k] + f0 / FS * np.arange(1, N + 1); pulse = np.diff(np.floor(np.concatenate([[self.phase[k]], ph]))) * 1.0   # 주기를 넘는 표본에 1
            self.phase[k] = ph[-1] % 1.0
            x = pulse; zk = self.z[k]
            a_lp = np.exp(-2 * np.pi * 100.0 / FS)
            for i in range(2): x, zk[i, :1] = lfilter([1 - a_lp], [1, -a_lp], x, zi=zk[i, :1])
            for i, (F, B) in enumerate(zip((F1, F2, F3), BW)):
                b, a = resonator(F, B); x, zk[2 + i] = lfilter(b, a, x, zi=zk[2 + i])
            for i, F in enumerate(HIGH + max(0.0, F3 - 3000.0)):              # F3이 높은(짧은 성도) 목소리는 높은 공명도 올린다
                if F < FS / 2 - 100: b, a = resonator(F, 0.07 * F); x, zk[6 + i] = lfilter(b, a, x, zi=zk[6 + i])
            voiced = np.diff(np.concatenate([[self.prev[k]], x])); self.prev[k] = x[-1]
            g = np.random.Generator(np.random.Philox(key=[self.seed, 200 + k], counter=[0, int(tick), 0, 0]))
            w0 = 2 * np.pi * Ff / FS; r = np.exp(-w0 / 6.0)                     # Q 3: 대역폭 = Ff / 3
            b, a = np.array([1 - r]), np.array([1, -2 * r * np.cos(w0), r * r])
            noise, zk[5] = lfilter(b, a, g.standard_normal(N), zi=zk[5])
            mix = v * voiced / max(np.std(voiced), 1e-12) + (1 - v) * noise / max(np.std(noise), 1e-12) if v < 1 else voiced
            alpha = np.exp(-1.0 / (TAU_MS * FS)); m2 = float(np.mean(mix * mix)); ms = m2 if self.ms[k] == 0 else self.ms[k] * alpha ** N + (1 - alpha ** N) * m2   # 첫 틱은 그 틱 값에서
            self.ms[k] = ms
            out[k] = (mix * (P0 * 10 ** (L / 20) / np.sqrt(max(ms, 1e-30)))).astype(np.float32)
        return out

    def state(self): return dict(phase=self.phase.copy(), z=self.z.copy(), prev=self.prev.copy(), ms=self.ms.copy())
    def load(self, st): self.phase, self.z, self.prev, self.ms = (np.asarray(st[f], float).copy() for f in ('phase', 'z', 'prev', 'ms'))
