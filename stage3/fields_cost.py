"""3단계 측정(버리는 코드): 강체 밖 축약 모델의 갱신 1회 비용(numpy, 1스레드)과 물 파이프 모델의 질량 보존.
모델은 예산을 정하려고 만든 가장 단순한 꼴이다(정확도는 재지 않는다. 5단계 실험에서 모델을 정한다).
 air   : 공기 격자(온도·산소·연기·냄새 4종)의 1차 풍상 이류 + 7점 확산, 명시적. 128 m × 128 m × 32 m를 2 m와 1 m 칸으로
 heat  : 집중 열용량 노드 N개 + 간선 E개(접촉 전도·대류)의 명시적 갱신(np.add.at)
 water : 2.5D 가상 파이프 모델(O'Brien & Hodgins 1995 꼴), 128 m를 1 m·0.5 m 칸. 닫힌 그릇에서 600초 질량 오차(배정밀도)
실행: numpy가 있는 아무 python(ws-s2-parts)."""
import json, os, time
import numpy as np

rows = []


def bench(f, n=20):
    f(); t0 = time.perf_counter()
    for _ in range(n): f()
    return (time.perf_counter() - t0) / n * 1e3


# ---- air ----
for dx in [2.0, 1.0]:
    nx, nz = int(128 / dx), int(32 / dx)
    C = np.random.default_rng(0).random((4, nx, nx, nz))
    u = np.array([3.0, 1.0, 0.5]); K = 1.0; dt = 0.2

    def air():
        global C
        a = u * dt / dx; d = K * dt / dx ** 2
        L = -6 * C
        for ax in (1, 2, 3):
            L += np.roll(C, 1, ax) + np.roll(C, -1, ax)
        adv = sum(a[i] * (C - np.roll(C, 1, i + 1)) for i in range(3))   # 풍상(양의 바람)
        C = C - adv + d * L
    rows.append(dict(model='air', cells=nx * nx * nz, dx_m=dx, scalars=4, ms_per_update=bench(air, 5)))

# ---- heat network ----
for N, E in [(6000, 12000), (6000, 40000)]:
    rng = np.random.default_rng(1)
    T = 290 + rng.random(N); Cth = 10 + rng.random(N) * 1000; i = rng.integers(0, N, E); j = rng.integers(0, N, E); G = rng.random(E) * 0.1; dt = 0.1

    def heat():
        global T
        q = G * (T[j] - T[i]) * dt
        dQ = np.zeros(N); np.add.at(dQ, i, q); np.add.at(dQ, j, -q)
        T = T + dQ / Cth
    rows.append(dict(model='heat', nodes=N, edges=E, ms_per_update=bench(heat)))

# ---- water (virtual pipes) ----
g = 9.81
for dx in [1.0, 0.5]:
    n = int(128 / dx)
    x = (np.arange(n) - n / 2 + 0.5) * dx
    X, Y = np.meshgrid(x, x)
    B = 0.002 * (X ** 2 + Y ** 2)                       # 그릇 지형
    h = np.where(np.hypot(X - 20, Y) < 10, 1.0, 0.0)     # 웅덩이
    fx = np.zeros((n, n + 1)); fy = np.zeros((n + 1, n))  # 칸 경계 유량(m³/s), 바깥 경계는 0(닫힘)
    dt = 0.25 * dx / np.sqrt(g * 3.0)
    V0 = h.sum() * dx * dx

    def water():
        global h, fx, fy
        S = B + h
        fx[:, 1:-1] += dt * g * dx * (S[:, :-1] - S[:, 1:]) / dx    # 관 단면 dx, 길이 dx
        fy[1:-1, :] += dt * g * dx * (S[:-1, :] - S[1:, :]) / dx
        fx *= 0.999; fy *= 0.999                          # 감쇠(마찰 대용)
        out = (np.maximum(fx[:, 1:], 0) + np.maximum(-fx[:, :-1], 0) + np.maximum(fy[1:, :], 0) + np.maximum(-fy[:-1, :], 0)) * dt
        k = np.where(out > h * dx * dx, h * dx * dx / np.maximum(out, 1e-300), 1.0)   # 칸이 가진 물보다 많이 내보내지 않는다
        kx = np.where(fx[:, 1:-1] > 0, k[:, :-1], k[:, 1:]); fx[:, 1:-1] *= kx
        ky = np.where(fy[1:-1, :] > 0, k[:-1, :], k[1:, :]); fy[1:-1, :] *= ky
        h = h + dt / (dx * dx) * (fx[:, :-1] - fx[:, 1:] + fy[:-1, :] - fy[1:, :])
    ms = bench(water)
    steps = int(600 / dt)
    for _ in range(steps): water()
    V = h.sum() * dx * dx
    rows.append(dict(model='water', cells=n * n, dx_m=dx, dt_s=dt, ms_per_step=ms, ms_per_sim_s=ms / dt, sim_s=steps * dt,
                     rel_volume_error=abs(V - V0) / V0, min_depth_m=float(h.min())))

for r in rows: print(json.dumps(r))
json.dump(dict(meta=dict(numpy=np.__version__, threads='1 (numpy default)'), rows=rows), open(os.path.join(os.path.dirname(__file__), 'results', 'fields_cost.json'), 'w'), indent=1)
