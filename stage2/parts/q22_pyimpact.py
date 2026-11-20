"""질문 22: 발췌한 PyImpact 합성부. 기준(1.3절): TDW 없이 돈다. 같은 입력 + 같은 시드에서 비트 동일. 재료가 다르면 스펙트럼 최대 주파수가 다르다.
합성 파형의 모드 주파수가 입력 모드의 +-0.5%. 같은 쌍의 두 번째 충돌 속도를 2배로 하면 레벨 +6.02 dB +-2 dB. 충돌 하나 <= 5 ms."""
from common import *
import pyimpact_extract as pi

rows = []
V, N = np.array([0, 0, -2.0]), [np.array([0, 0, 1.0])]


def one(seed, mat1='stone', mat2='stone', size=2, v=V, state=None):
    rng = np.random.RandomState(seed); st = state or pi.PairState()
    return pi.impact_sound(st, rng, v, N, mat1, size, 1.0, 0.5, mat2, 4, 1.0, 50.0), st, rng


# 재현
a, _, _ = one(1); b, _, _ = one(1); c, _, _ = one(2)
rows.append(dict(test='repro', same_seed_bitwise=bool(np.array_equal(a, b)), diff_seed_differs=bool(not np.array_equal(a, c)), samples=len(a)))
# 재료별 스펙트럼 최대 주파수(시드 10개 중앙값)
peaks = {}
for mat in ['stone', 'wood_hard', 'metal', 'glass', 'ceramic']:
    pk = []
    for sd in range(10):
        x, st, _ = one(sd, mat, mat)
        X = np.abs(np.fft.rfft(x)); f = np.fft.rfftfreq(len(x), 1 / pi.FS)
        pk.append(float(f[np.argmax(X)]))
    peaks[mat] = float(np.median(pk))
rows.append(dict(test='material_peak_hz', peaks=peaks, all_distinct=bool(len(set(round(v, -1) for v in peaks.values())) == len(peaks))))
# 모드 주파수 재현: 합성 파형 스펙트럼의 국소 최대가 뽑힌 모드 주파수와 맞는가(강한 모드 5개)
x, st, _ = one(3)
X = np.abs(np.fft.rfft(x, n=1 << 20)); f = np.fft.rfftfreq(1 << 20, 1 / pi.FS)
modes = np.concatenate([st.m1.frequencies, st.m2.frequencies]); powers = np.concatenate([st.m1.powers, st.m2.powers])
errs = []
for fm in modes[np.argsort(-powers)][:5]:
    w = (f > fm * 0.97) & (f < fm * 1.03)
    errs.append(float(f[w][np.argmax(X[w])] / fm - 1))
rows.append(dict(test='mode_freq', rel_errs=errs, max_abs_rel_err=float(np.max(np.abs(errs))), ok=bool(np.max(np.abs(errs)) <= 0.005)))
# 레벨: 첫 충돌 속도 v, 두 번째 충돌 속도 2v. 그리고 첫 충돌만 v와 2v로 따로
def rms_db(x): return 20 * np.log10(np.sqrt(np.mean(x ** 2)))
x1, st, rng = one(4, v=np.array([0, 0, -1.0]))
x2 = pi.impact_sound(st, rng, np.array([0, 0, -2.0]), N, 'stone', 2, 1.0, 0.5, 'stone', 4, 1.0, 50.0)
f1, _, _ = one(4, v=np.array([0, 0, -1.0])); f2, _, _ = one(4, v=np.array([0, 0, -2.0]))
pk_db = lambda x: 20 * np.log10(np.max(np.abs(x)))
rows.append(dict(test='level', second_impact_2x_speed_peak_db=pk_db(x2) - pk_db(x1), second_impact_rms_db=rms_db(x2) - rms_db(x1),
                 first_impact_v_vs_2v_peak_db=pk_db(f2) - pk_db(f1), ok=bool(abs(pk_db(x2) - pk_db(x1) - 6.02) <= 2.0),
                 note='first impact of a pair is normalized to a fixed amplitude regardless of speed'))
# 비용
t0 = time.perf_counter(); n = 0
while time.perf_counter() - t0 < 2.0: one(n); n += 1
ms = (time.perf_counter() - t0) / n * 1e3
rows.append(dict(test='cost', ms_per_impact=ms, ok=bool(ms <= 5.0)))
# 크기 등급 분기
rows.append(dict(test='get_size', sizes={s: pi.get_size(s) for s in [0.01, 0.015, 0.05, 0.3, 0.8, 2.0]}))
rows[0]['ok'] = bool(rows[0]['same_seed_bitwise']); rows[1]['ok'] = rows[1]['all_distinct']
save('q22_pyimpact', rows, criteria='repro bitwise, materials distinct, mode freq +-0.5%, 2x speed +6.02+-2 dB, <=5 ms')
