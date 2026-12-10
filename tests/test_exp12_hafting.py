"""EXP12 자루 붙이기(REQUIREMENTS 4절, D11, S06 T01 S04 K04). 기준은 REQUIREMENTS EXP12 행과 S06(돌리기 전에 적음)에서 왔다:
- 불이 송진 판을 무르게 한다(누를 때 판 열량 평균 > 70 °C). 날을 눌러 놓으면 송진–날, 송진–자루 짝이 굳는 중이 되고,
  송진이 70 °C 밑으로 식을 때 이음 둘이 생긴다. 이음 세기 = 1 MPa × min(누른 힘 / 10 kPa, 송진 부피^(2/3))(모델 정의, 1e-9).
- 굳은 뒤 자루를 쥐어 날로 널을 자른다(S04): 자르는 내내 이음과 쥐기가 유지된다.
- 날 끝을 멈춤 돌에 밀어 이음 상한을 넘기면 이음이 풀리고 날이 자루에서 1 cm 넘게 떨어진다.
- 장부·물·공기 닫힘, NaN 0. 굳는 중 저장 → 복원 → 계속이 비트 동일하다."""
import numpy as np
from origo.experiments import exp12, exp01
from origo.experiments.exp01 import step
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet, run


def test_exp12_resin_haft_cut_and_overload():
    sc = exp12.build(); rec = {}; w = sc['world']
    step(sc, exp12.script(sc, rec))
    assert rec.get('stop') is None, rec
    assert rec['resin_T_at_press'] > 343.15 and rec['pend_after_press'] == 2, rec
    joins = [e for e in w.bonds.log if e[1] == 'join']; assert len(joins) == 2, w.bonds.log
    cap = (w.ledger[('object', sc['resin'])] / 1070.0) ** (2 / 3)
    assert all(abs(F / (1e6 * cap) - 1) <= 1e-9 for F in rec['joint_F']), (rec['joint_F'], cap)
    assert rec['joined_before_cut'] and rec['joined_after_cut'] and rec['held_after_cut'] and rec['cut_s'] is not None, rec
    # 풀린 날이 자루와 1 cm 넘게 어긋났다(A124). 예전 기준 '가장 가까운 꼭짓점 거리 > 1 cm'는 이어 있을 때도 2.3 cm라(거친 메시) 아무것도 보지 못했다.
    # 날은 자루 홈에 얹힌 채 같이 딸려 오므로 자루 좌표에서 본 날 중심의 밀림으로 잰다(A124 2.0 cm, A123 커밋은 세계 좌표 어림 약 1.7 cm)
    assert rec['overload_released'] and rec['blade_shift'] > 0.01, rec
    # 날이 돌을 밀어 풀렸다(A123 전의 거짓 통과: 돌이 어깨에서 0.73 m라 손이 닿지 못해 날이 돌에 닿지 않은 채 톱 자국에 끌려 풀렸다). 손은 자루 끝을 받쳐 쥔 채다
    assert rec['butt_gripped'] and abs(rec['edge_gap']) < 0.01, rec
    w.ledger.check_closed(); w.water.check(); w.air.check()


def test_exp12_restore_while_curing():
    sc = exp12.build(); rec = {}; w = sc['world']; p = sc['puppet']
    step(sc, exp12.heat_resin(sc, rec))
    step(sc, exp01.route(p, (exp12.BENCH[0] - 0.22, exp12.FIRE_AT[1] + 0.22, 0.0))); step(sc, exp01.pick(sc, rec, sc['resin']))
    L, _, Hh = exp12.HANDLE; end = exp12.HANDLE_AT[0] + L / 2
    step(sc, exp01.route(p, (exp12.BENCH[0] - 0.22, exp12.HANDLE_AT[1] + 0.22, 0.0)))
    step(sc, exp12.place(sc, rec, sc['resin'], np.array([end - exp12.RESIN[0] - 0.002, exp12.HANDLE_AT[1], exp01.TOP + 0.0005 + Hh]), 'resin_off'))
    step(sc, exp01.pick(sc, rec, sc['blade'])); step(sc, exp12.press_blade(sc, rec)); assert len(w.bonds.pend) == 2
    row = p.row.copy(); blob = w.save(); step(sc, p.wait(1.0)); a = w.state_hash()
    w2 = World.restore(blob, 2); p2 = Puppet(w2, sc['k']); p2.row = row; run(w2, [p2], p2.wait(1.0))
    assert w2.state_hash() == a and len(w2.bonds.pend) == 2
