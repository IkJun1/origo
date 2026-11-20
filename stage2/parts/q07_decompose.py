"""질문 7(+21): 조각을 떼어 낸 오목 몸돌(약 10 cm)의 볼록 분해.
기준: 분해 오차(원래 표면 <-> 볼록 조각 합집합 표면의 대칭 Hausdorff, 표본 2만 점) <= 1 mm, 사건당 <= 50 ms.
함께 잼(질문 21): 평면 절단 + 연결 성분 + 질량·관성 계산 시간."""
from common import *
from scenes import stone_points
import manifold3d as m3, trimesh, coacd, vhacdx

coacd.set_log_level('error')
rng = np.random.default_rng(0)


def tm(man):
    me = man.to_mesh64()
    return trimesh.Trimesh(me.vert_properties[:, :3], me.tri_verts, process=False)


def core(seed, scars):
    """볼록 돌에서 구 모양 흠집(떼어 낸 자리)을 scars개 빼서 오목하게 만든다."""
    r = np.random.default_rng(seed)
    body = m3.Manifold.hull_points(np.array(stone_points(seed, 0.1, 40)))
    c = np.array(body.bounding_box()).reshape(2, 3).mean(0)
    for _ in range(scars):
        d = r.normal(size=3); d /= np.linalg.norm(d)
        rad = r.uniform(0.015, 0.03)
        body = body - m3.Manifold.sphere(rad, 48).translate(c + d * 0.035 + d * rad * 0.6)
    return body


def hausdorff(orig, union, n=20000):
    """바깥 경계의 대칭 거리. 볼록 조각끼리 면으로 맞닿으면 합집합 안에 내부 면이 남는다(첫 판에서 이것을 오차로 셌다).
    내부 면은 충돌에 쓰이지 않으므로 (가) 원래 표면 -> 합집합 표면 거리와 (나) 합집합 표면이 원래 몸 밖으로 나온 거리만 본다."""
    pa, _ = trimesh.sample.sample_surface(orig, n, seed=1)
    da = np.abs(trimesh.proximity.signed_distance(union, pa))
    pb, _ = trimesh.sample.sample_surface(union, n, seed=2)
    out = np.maximum(0.0, -trimesh.proximity.signed_distance(orig, pb))   # 원래 몸 밖으로 나온 양
    return float(max(da.max(), out.max())), float(max(np.percentile(da, 99), np.percentile(out, 99)))


rows = []
for seed in range(3):
    for scars in [1, 3, 6]:
        c = core(seed, scars)
        orig = tm(c)
        hull_err = hausdorff(orig, tm(c.hull()))[0]
        V, F = orig.vertices, orig.faces
        cfgs = ([('coacd', dict(threshold=t)) for t in (0.05, 0.02, 0.01)] + [('coacd', dict(threshold=0.05, preprocess_mode='off', resolution=500, mcts_nodes=5, mcts_iterations=10, mcts_max_depth=2))]
                + [('vhacd', dict(maxConvexHulls=h, resolution=res, asyncACD=False)) for h, res in ((8, 10000), (16, 100000), (64, 400000))])
        for name, kw in cfgs:
            t0 = time.perf_counter()
            if name == 'coacd':
                parts = coacd.run_coacd(coacd.Mesh(V, F), seed=0, **kw)
            else:
                parts = vhacdx.compute_vhacd(V, F.astype(np.uint32), **kw)
            ms = (time.perf_counter() - t0) * 1e3
            union = m3.Manifold.batch_boolean([m3.Manifold.hull_points(np.asarray(p[0])) for p in parts], m3.OpType.Add)
            hmax, h99 = hausdorff(orig, tm(union))
            rows.append(dict(seed=seed, scars=scars, tool=name, params=kw, n_hulls=len(parts), ms=ms, hausdorff_mm=hmax * 1e3, p99_mm=h99 * 1e3,
                             hull_only_mm=hull_err * 1e3, vol_ratio=union.volume() / c.volume(), ok=bool(hmax <= 1e-3 and ms <= 50)))

# 질문 21: 평면 절단(manifold3d) + 질량·관성(trimesh) 시간. 몸돌 하나를 무작위 평면으로 자른다.
for seed in range(3):
    c = core(seed, 3)
    for k in range(20):
        nrm = rng.normal(size=3); nrm /= np.linalg.norm(nrm)
        off = float(np.dot(nrm, np.array(c.bounding_box()).reshape(2, 3).mean(0))) + rng.uniform(-0.02, 0.02)
        t0 = time.perf_counter()
        a, b = c.split_by_plane(nrm.tolist(), off)
        pieces = list(a.decompose()) + list(b.decompose())
        props = [tm(p).mass_properties for p in pieces if not p.is_empty()]
        ms = (time.perf_counter() - t0) * 1e3
        vol_err = (sum(p.volume() for p in pieces) - c.volume()) / c.volume()
        rows.append(dict(test='cut', seed=seed, k=k, ms_cut_and_mass=ms, n_pieces=len(props), vol_rel_err=vol_err, tri=c.num_tri()))
save('q07_decompose', rows, criteria='hausdorff<=1mm, <=50ms per event', versions=dict(manifold3d=m3.__version__ if hasattr(m3, '__version__') else '3.5.5', trimesh=trimesh.__version__, coacd='1.0.14', vhacdx='0.1.1'))
