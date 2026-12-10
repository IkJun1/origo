"""C 대용 견고함: 세계는 그대로(시드 0) 두고 실행 잡음 시드만 바꿔 실험을 돌린다(BM4 실행 잡음에 대한 견고함 측정).
성공 조건은 각 실험 시험(tests/test_exp*.py)의 성공 조건과 같다. 돌리기: python -m origo.experiments.seeds [실험 ...] [--seeds 0 1 2 3 4]."""
import numpy as np


def _exp01(sc, rec):
    from ..w_world.world import D9
    from ..s_solids.section import max_dim
    from . import exp01
    import trimesh
    w = sc['world']
    if rec.get('flake') is None or rec['strikes'] > 10 or rec['released']: return False
    g = w.geom.get(rec['flake'])
    if max_dim(g['V']) < D9 or 180 - np.degrees(trimesh.Trimesh(g['V'], g['F'], process=False).face_adjacency_angles.max()) > 40: return False
    return bool(rec.get('picked') and rec.get('cut_s') is not None and len(exp01.wood_pieces(w)) == 2
                and ('dust', 'wood') in w.ledger.index and w.ledger[('dust', 'wood')] > 0)


def _exp02(sc, rec):
    k, split = rec['end_grain']; kc, split_c = rec['cross_grain']
    return bool(split and k <= 20 and rec['end_grain_held'] and not split_c and kc >= max(k, 10) and rec['cross_grain_held'] and rec['stick_parts'] >= 2)


def _exp07(sc, rec):
    return bool(rec['dead'] and len(rec['throws']) <= 8 and rec.get('parts', 0) >= 2 and rec.get('knife_held'))


def _exp11(sc, rec):
    from . import exp01
    w = sc['world']
    return bool(rec.get('binding') is not None and rec.get('bound_before_cut') and rec.get('cut_s') is not None and rec.get('bound_after_cut')
                and rec.get('held_after_cut') and len(exp01.wood_pieces(w)) >= 3 and rec.get('overload_released') and rec.get('mode') == 'loosen'
                and rec.get('blade_shift', 0) > 0.01 and rec['far'] < 0.30)


OK = dict(exp01=_exp01, exp02=_exp02, exp07=_exp07, exp11=_exp11)


def run(name, noise_seed, threads=2, params=None):
    """실험 name을 실행 잡음 시드 noise_seed로 끝까지 돌린다. params: 코어 몸 인자 바꾸기(몸을 고칠 때 전후 비교). (성공, 기록 요약)."""
    import importlib
    from .exp01 import step
    m = importlib.import_module(f'origo.experiments.{name}')
    sc = m.build(threads=threads); sc['puppet'].noise_seed = noise_seed; rec = {'far': 0.0}; w = sc['world']
    if params: w.core.set_params(params)
    def tick():
        if name == 'exp11' and 'bound_before_cut' in rec and rec.get('cut_s') is None: rec['far'] = max(rec['far'], float(np.linalg.norm(w.mesh_world(sc['blade'])[0].mean(0) - sc['puppet'].hand_pose(1)[0])))
    step(sc, m.script(sc, rec), on_tick=tick)
    ok = OK[name](sc, rec)
    keep = {k: v for k, v in rec.items() if isinstance(v, (bool, int, float, str, tuple, type(None))) or k == 'throws'}
    return ok, keep


def _one(a):
    try: return a[:2], run(*a)
    except ValueError as e: return a[:2], (False, {'error': str(e)[:120]})   # 대용이 엉뚱한 곳을 겨눠 L2가 거절했다: 실패로 센다


def sweep(names, seeds, workers=None, params=None):
    """{(실험, 시드): (성공, 요약)} — 프로세스마다 하나씩."""
    import multiprocessing as mp
    jobs = [(n, s, 2, params) for n in names for s in seeds]
    with mp.get_context('spawn').Pool(workers or len(jobs)) as pool:
        return dict(pool.map(_one, jobs))


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('names', nargs='*', default=list(OK)); ap.add_argument('--seeds', nargs='*', type=int, default=[0, 1, 2, 3, 4]); ap.add_argument('--param', nargs='*', default=[], help='k=v (코어 몸 인자)')
    a = ap.parse_args()
    P = {k: float(v) for k, v in (x.split('=') for x in a.param)}
    for (n, s), (ok, keep) in sorted(sweep(a.names, a.seeds, params=P or None).items()):
        print(n, s, 'OK ' if ok else 'BAD', keep)
