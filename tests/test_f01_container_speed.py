"""용기 수위 풀이 속도(A149). 기준(돌리기 전에 적음):
- 가만있는 그릇: 자리 잡은 뒤 물 갱신마다 vol_below(볼록 껍질) 0번(전에는 약 82번, 물그릇 하나로 Env가 3배 느렸다).
- 캐시는 답을 바꾸지 않는다: 매 틱 캐시를 비운 세계와 수위 L·수면 다각형 P가 60갱신 동안 비트 같다.
- Brent 수위는 이분법 40번과 무작위 기울기·채움 50가지에서 1e-12 m 안이고, 넘치게 차면 입구 높이다."""
import numpy as np
from scipy.spatial.transform import Rotation
from origo.b_body.env import Env, build_world
from origo.f_fluids import container as C


def _bowl_world():
    w = build_world(Env(seed=0, render=False, sound=False, scene=[dict(kind='bowl')]).cfg)
    for _ in range(50): w.control_tick()
    return w


def test_resting_bowl_skips_hulls(monkeypatch):
    w = _bowl_world(); n = [0]; vb = C.vol_below
    monkeypatch.setattr(C, 'vol_below', lambda *a: (n.__setitem__(0, n[0] + 1), vb(*a))[1])
    for _ in range(40): w.control_tick()                       # 물 갱신 10번
    assert n[0] == 0, n[0]


def test_cache_does_not_change_results():
    a, b = _bowl_world(), _bowl_world(); o = next(iter(a.water.containers.c))
    for _ in range(240):
        b.water.containers._memo.clear(); a.control_tick(); b.control_tick()
        ca, cb = a.water.containers.c[o], b.water.containers.c[o]
        assert ca['L'] == cb['L'] and np.array_equal(ca['P'], cb['P'])


def test_brent_matches_bisection():
    from origo.experiments.common import box_bowl
    cs = C.Containers.__new__(C.Containers); cs._memo = {}
    h = C.ConvexHull(np.asarray(box_bowl(0.18, 0.09, 0.008)[1], float)); Vc = h.points[h.vertices]
    idx = {v: i for i, v in enumerate(h.vertices)}
    E = np.array(sorted({tuple(sorted((idx[s[i]], idx[s[(i + 1) % 3]]))) for s in h.simplices for i in range(3)}))
    cap = C.vol_below(Vc, E, Vc[:, 2].max())[0]; rng = np.random.default_rng(0); none = np.zeros(0, np.uint32)
    for _ in range(50):
        V = Vc @ Rotation.from_rotvec(rng.normal(0, 0.3, 3)).as_matrix().T + rng.normal(0, 1, 3)
        vol = rng.uniform(0.01, 1.0) * cap; lo, hi = V[:, 2].min(), V[:, 2].max()
        for _ in range(40):
            m = 0.5 * (lo + hi)
            if C.vol_below(V, E, m)[0] < vol: lo = m
            else: hi = m
        assert abs(cs._level(V, E, vol, none) - 0.5 * (lo + hi)) < 1e-12
    assert cs._level(Vc, E, 2 * cap, none) == Vc[:, 2].max()
