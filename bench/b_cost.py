"""B 2단계 측정(ARCHITECTURE 15.1): 기본 사양 B 처리의 개체 하나 제어 틱당 비용(ms). 부분별로 잰다.
돌리기: PYTHONPATH=src python bench/b_cost.py [specs](B 4단계: 사양별 실제 BBody 비용)"""
import time
import numpy as np
from scipy.signal import lfilter

FS = 16000


def per_call(f, n=2000):
    for _ in range(50): f()
    t0 = time.perf_counter()
    for _ in range(n): f()
    return (time.perf_counter() - t0) / n * 1e3


def main():
    img = np.random.randint(0, 255, (128, 128, 3), np.uint8); touch = np.random.rand(96, 3).astype(np.float32)
    aud = np.random.randn(2, 160).astype(np.float32); buf = np.random.randn(2, 400).astype(np.float32)
    c = [0]

    def rng():                                       # 계수기 난수: 열쇠 = (시드, 개체), 계수 = 틱(상태 없음)
        c[0] += 1; return np.random.Generator(np.random.Philox(key=[12345, 0], counter=[0, c[0], 0, 0]))
    g = rng()
    win = np.hanning(400); fr = np.fft.rfftfreq(400, 1 / FS); edges = np.searchsorted(fr, np.geomspace(100, 7000, 41))

    def cochlea():                                   # 지난 25 ms 창의 40대역 세기
        S = np.abs(np.fft.rfft(buf * win, axis=1)) ** 2; cs = np.cumsum(S, axis=1); return cs[:, edges[1:]] - cs[:, edges[:-1]]
    b, a = np.array([0.1, 0, -0.1]), np.array([1, -1.8, 0.81]); zi = np.zeros(2)
    r = dict(rng=per_call(rng),
             image_int_noise=per_call(lambda: np.clip(img.astype(np.int16) + g.integers(-3, 4, img.shape, dtype=np.int16), 0, 255).astype(np.uint8)),
             image_f32_noise=per_call(lambda: img + 2 * g.standard_normal(img.shape, np.float32)),
             cochlea_fft=per_call(cochlea),
             cochlea_iir80=per_call(lambda: [lfilter(b, a, aud[0], zi=zi) for _ in range(80)], 300),
             touch_prop_noise=per_call(lambda: (touch * (1 + 0.07 * g.standard_normal(touch.shape, np.float32)), g.standard_normal(40))))
    r['tick_total'] = r['rng'] + r['image_int_noise'] * 32 / 100 + r['cochlea_fft'] + r['touch_prop_noise']   # 영상은 32 ms마다
    for k, v in r.items(): print(f'{k:18s} {v:.4f} ms')


def spec_cost(spec, n=8, ticks=400):
    """B 4단계(ARCHITECTURE 15.6): 실제 BBody의 감각 변환 + 행동(L2 실행기 2개 + 발성 2개)의 개체 하나 제어 틱당 ms(BPF2: 0.3 밑)."""
    import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
    from origo.b_body.bbody import BBody
    from origo.b_body import contract_c as CC
    from origo.i_interface import contract, body_spec as bs
    g = np.random.default_rng(0); S = np.zeros(n, contract.sense_dtype(spec)); S['version'] = contract.VERSION; S['body'][:, 6:8] = 1
    S['hand_q'][..., 0] = 1; S['hand_pos'] = [[0.3, 0.25, 0.0], [0.3, -0.25, 0.0]]; S['touch'][..., 0] = g.random((n, 96)) * (g.random((n, 96)) < 0.1)
    if spec == 'human': S['touch_fine'][..., 0] = g.random((n, 384)) * (g.random((n, 384)) < 0.1); res, eyes = bs.HUMAN['res'], 4
    else: res, eyes = bs.CAMERA['res'], 1
    img = g.integers(0, 255, (n, eyes, res, res, 3), dtype=np.uint8) if eyes > 1 else g.integers(0, 255, (n, res, res, 3), dtype=np.uint8)
    B = BBody(n, 0, spec); act = CC.still(n); act['voice'][:2] = [130.0, 65.0, 1.0, 700.0, 1200.0, 2600.0, 4000.0]
    t_s = t_a = 0.0
    for t in range(ticks):
        S['tick'] = t * 5; S['frame_tick'] = (t * 5 // 16) * 16; S['audio'] = g.standard_normal(S['audio'].shape).astype(np.float32) * 0.1
        if t % 100 == 0:                                                      # L2 휘두르기 두 개를 다시 시작한다
            act['l2'][2:4] = 1; act['l2_hand'][2:4] = 1; act['l2_args'][2:4] = 0; act['l2_args'][2:4, 0:3] = [0.45, -0.2, 0.3]; act['l2_args'][2:4, 3:6] = [0.45, -0.2, -0.1]; act['l2_args'][2:4, 6] = 3.0
        else: act['l2'][:] = 0
        t0 = time.perf_counter(); B.sense(S, img); t1 = time.perf_counter(); B.act(act, S); t2 = time.perf_counter()
        if t >= 20: t_s += t1 - t0; t_a += t2 - t1
    m = ticks - 20
    return dict(spec=spec, n=n, sense_ms_per_agent=t_s / m / n * 1e3, act_ms_per_agent=t_a / m / n * 1e3, total_ms_per_agent=(t_s + t_a) / m / n * 1e3)


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['specs']:
        for sp in ('low', 'basic', 'human'): print(spec_cost(sp))
    else: main()
