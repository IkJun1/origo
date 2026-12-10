"""C 대용 견고함: 세계는 그대로(시드 0) 두고 실행 잡음 시드만 바꿔 실험을 돌린다(BM4 실행 잡음에 대한 견고함 측정).
성공 조건은 각 실험 시험(tests/test_exp*.py)의 실험 줄기 조건과 같다(저장·복원 비트 비교, 렌더로 보이는지, 젖은·묶지 않은 대조 실행은 뺀다: 실행 잡음과 상관없다). EXP09는 스크립트 동작이 없어 뺀다. 돌리기: python -m origo.experiments.seeds [실험 ...] [--seeds 0 1 2 3 4]."""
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


def _exp03(sc, rec):
    w = sc['world']; lit = [o for o in sc['kindling'] if o in rec.get('ignited', ())]
    chars = [o for o in sc['fuel'] if w.objects[o]['body'] is not None and o in w.fire.burn and w.fire.burn[o].char > 0]
    w.ledger.check_closed(); w.air.check()
    return bool(rec.get('gripped') and rec.get('ember_s') is not None and rec['ember_s'] < 60 and rec.get('tinder_s') is not None
                and len(lit) >= len(sc['kindling']) // 2 and rec.get('all_out_s') is not None and chars and w.ledger[('ash',)] > 0)


def _exp04(sc, rec):
    from .exp01 import TOP
    from . import exp04
    from ..m_matter import materials
    w = sc['world']; floor = TOP + exp04.SUP_H
    if rec.get('cut_s') is None or rec.get('cut_piece') not in w.objects or 'beam_placed' not in rec or 'heavy' not in rec: return False
    z, tilt = rec['beam_placed']; b = w.bindings.get(rec.get('binding')); cord = materials.get('fiber')
    A = w.ledger[('object', sc['cord'])] / cord['density'] / 0.16
    L, H = rec['light'], rec['heavy']; w.ledger.check_closed()
    return bool(abs(z - floor) <= 2e-3 and tilt < 0.05 and b is not None
                and abs(b['F'] - min(2 * sc['turns'] * cord['tensile_strength'] * A, 2 * sc['turns'] * sc['pull'])) < 1e-6 * b['F']
                and L['binding'] and abs(L['z'] - floor) <= 2e-3 and L['tilt'] < 0.05 and L['stone_z'] > floor
                and H['binding'] is False and (H['z'] < floor - 0.02 or H['tilt'] > 0.3))


def _exp10(sc, rec):
    w = sc['world']; w.ledger.check_closed()
    return bool(rec.get('ochre_held') and rec.get('burin_held') and rec.get('ochre_line', (0,))[0] > 0.08 and rec.get('groove', (0,))[0] > 0.08
                and w.ledger[('mark', sc['slab'])] > 0)


def _exp12(sc, rec):
    w = sc['world']
    if rec.get('stop') is not None or 'joint_F' not in rec: return False
    cap = (w.ledger[('object', sc['resin'])] / 1070.0) ** (2 / 3)
    return bool(rec.get('resin_T_at_press', 0) > 343.15 and rec.get('pend_after_press') == 2 and len([e for e in w.bonds.log if e[1] == 'join']) == 2
                and all(abs(F / (1e6 * cap) - 1) <= 1e-9 for F in rec['joint_F'])
                and rec.get('joined_before_cut') and rec.get('joined_after_cut') and rec.get('held_after_cut') and rec.get('cut_s') is not None
                and rec.get('overload_released') and rec.get('blade_shift', 0) > 0.01 and rec.get('butt_gripped') and abs(rec.get('edge_gap', 1.0)) < 0.01)


def _run05(sc, rec, noise_seed):
    """tests/test_exp05_pottery의 실험 줄기와 같은 조건(단계마다 멈추면 그 단계에서 실패)."""
    from . import exp05
    from .exp01 import step
    from ..s_solids.clay import poly_area
    from ..m_matter import materials
    w = sc['world']; st0 = dict(w.clay.p[sc['lump']]); water0 = w.ledger[('water', sc['lump'])]; vap0 = w.ledger[w.air.account('vapor')]
    step(sc, exp05.press(sc, rec)); o = exp05.pot(w); st = w.clay.p[o]; rec['stage'] = 'press'
    V = poly_area(st['R']) * st['H'] - poly_area(st['rc']) * st['d']
    if not (rec.get('pestle_held') and rec.get('depth', 0) > 0.035 and o in w.water.containers.c and abs(V / st0['V'] - 1) <= 0.01): return False
    w.ledger.check_closed(); rec['stage'] = 'carry'
    step(sc, exp05.put_down(sc)); step(sc, exp05.carry_to_fire(sc, rec))
    if not (rec.get('picked') and rec.get('on_fire')): return False
    rec['stage'] = 'fire'; step(sc, exp05.fire_pot(sc, rec)); o = exp05.pot(w); R, _ = w.body_frame(o)
    ok = (rec.get('ignite_s') is not None and R[2, 2] > 0.95 and rec['clay_water'] < 0.01 * water0 and w.ledger[w.air.account('vapor')] - vap0 >= 0.99 * water0
          and rec['s'] >= 0.9 and rec['material'] == 'fired_clay' and np.allclose(w.fire.colors[o], materials.get('fired_clay')['color'], atol=0.02))
    if not ok: return False
    rec['stage'] = 'hold'; ok = exp05.hold_test(w, o) > 0.95; w.ledger.check_closed(); w.water.check(); w.air.check()
    return bool(ok)


def _run06(sc, rec, noise_seed):
    """tests/test_exp06_farming::test_exp06_sow_water_grow_harvest와 같은 조건. 돌아온 개체도 같은 실행 잡음 시드를 쓴다."""
    from . import exp06
    from .exp01 import step
    from ..m_matter import materials
    w = sc['world']; rec['stage'] = 'sow'
    step(sc, exp06.sow(sc, rec))
    if not (rec.get('seed_picked') and rec.get('seed_on_ground')): return False
    rec['stage'] = 'water'; step(sc, exp06.water_seed(sc, rec)); sd = sc['seed']; imb = materials.get('seed')['plant']['imbibe']
    if not (rec.get('bowl_picked') and rec.get('poured', 0) > 0.5 and w.ledger[('water', sd)] >= imb * w.ledger[('object', sd)] * (1 - 1e-9)): return False
    rec['stage'] = 'grow'; exp06.leave_and_grow(sc, rec)
    if not (w.plants.p and all(r['stage'] == 'mature' for r in w.plants.p.values()) and rec['days'] <= 150): return False
    pid = sorted(w.plants.p)[0]; n = len(w.plants.p[pid]['seeds'])
    if not 1 <= n <= materials.get('seed')['plant']['max_seeds']: return False
    rec['stage'] = 'harvest'; exp06.come_back(sc); sc['puppet'].noise_seed = noise_seed; step(sc, exp06.harvest(sc, rec)); o = rec.get('held_obj')
    ok = (rec.get('seed_gripped') and o is not None and w.objects[o]['material'] == 'seed' and w.objects[o]['body'] is not None
          and w.ledger[('object', o)] > 0 and rec['attached1'] < rec['attached0'])
    w.ledger.check_closed(); w.water.check(); w.air.check()
    return bool(ok)


OK = dict(exp01=_exp01, exp02=_exp02, exp03=_exp03, exp04=_exp04, exp07=_exp07, exp10=_exp10, exp11=_exp11, exp12=_exp12)
RUN = dict(exp05=_run05, exp06=_run06)   # 스크립트가 여러 단계라 단계마다 시험과 같은 조건을 본다


def run(name, noise_seed, threads=2, params=None):
    """실험 name을 실행 잡음 시드 noise_seed로 끝까지 돌린다. params: 코어 몸 인자 바꾸기(몸을 고칠 때 전후 비교). (성공, 기록 요약)."""
    import importlib
    from .exp01 import step
    m = importlib.import_module(f'origo.experiments.{name}')
    sc = m.build(threads=threads); sc['puppet'].noise_seed = noise_seed; rec = {'far': 0.0}; w = sc['world']
    if params: w.core.set_params(params)
    def tick():
        if name == 'exp11' and 'bound_before_cut' in rec and rec.get('cut_s') is None: rec['far'] = max(rec['far'], float(np.linalg.norm(w.mesh_world(sc['blade'])[0].mean(0) - sc['puppet'].hand_pose(1)[0])))
    if name in RUN: ok = RUN[name](sc, rec, noise_seed)
    else:
        step(sc, m.script(sc, rec), on_tick=tick)
        ok = OK[name](sc, rec)
    keep = {k: v for k, v in rec.items() if isinstance(v, (bool, int, float, str, tuple, type(None))) or k == 'throws'}
    return ok, keep


def _one(a):
    try: return a[:2], run(*a)
    except ValueError as e: return a[:2], (False, {'error': str(e)[:120]})   # 대용이 엉뚱한 곳을 겨눠 L2가 거절했다: 실패로 센다
    except Exception as e: return a[:2], (False, {'error': f'{type(e).__name__}: {str(e)[:160]}'})   # 장부·물 검사 실패 등도 실패로 센다(무엇인지 남긴다)


def sweep(names, seeds, workers=None, params=None):
    """{(실험, 시드): (성공, 요약)} — 프로세스마다 하나씩."""
    import multiprocessing as mp
    jobs = [(n, s, 2, params) for n in names for s in seeds]
    with mp.get_context('spawn').Pool(workers or len(jobs)) as pool:
        return dict(pool.map(_one, jobs))


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('names', nargs='*', default=sorted([*OK, *RUN])); ap.add_argument('--workers', type=int, default=None); ap.add_argument('--seeds', nargs='*', type=int, default=[0, 1, 2, 3, 4]); ap.add_argument('--param', nargs='*', default=[], help='k=v (코어 몸 인자)')
    a = ap.parse_args()
    P = {k: float(v) for k, v in (x.split('=') for x in a.param)}
    for (n, s), (ok, keep) in sorted(sweep(a.names, a.seeds, workers=a.workers, params=P or None).items()):
        print(n, s, 'OK ' if ok else 'BAD', keep)
