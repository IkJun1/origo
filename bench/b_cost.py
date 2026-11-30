"""B 2단계 측정(ARCHITECTURE 15.1): 기본 사양 B 처리의 개체 하나 제어 틱당 비용(ms). 부분별로 잰다.
돌리기: PYTHONPATH=src python bench/b_cost.py"""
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
        c[0] += 1; return np.random.Generator(np.random.Philox(key=[12345, 0], counter=[c[0], 0, 0, 0]))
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


if __name__ == '__main__':
    main()
