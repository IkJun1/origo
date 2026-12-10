"""I01·D2(A 등급): 질량은 이체로만 움직이고, 닫힘 상대 1e-9. NaN·무한·음수 재고는 정지(6.1·6.2절)."""
import math
import numpy as np
import pytest
from origo.m_matter.ledger import Ledger, LedgerError
from origo.w_world.world import StopRule


def L():
    l = Ledger(); l.open(('a',), 10.0); l.open(('b',), 0.0); l.open(('external', 'rain')); return l


@pytest.mark.parametrize('amt', [-1.0, float('nan'), float('inf'), True])
def test_bad_amount_rejected(amt):
    with pytest.raises(LedgerError):
        L().transfer(('a',), ('b',), amt)


def test_overdraft_stops_but_rounding_absorbed():
    l = L()
    with pytest.raises(LedgerError):
        l.transfer(('a',), ('b',), 10.0 + 1e-9)
    l.transfer(('a',), ('b',), 10.0 + 1e-12 * 5)          # 반올림 수준: 0으로 두고 반올림 계정에 적는다
    assert l[('a',)] == 0.0 and l[('rounding',)] < 0
    l.check_closed()


def test_external_inflow_closed():
    l = L(); l.transfer(('external', 'rain'), ('b',), 3.0)
    assert l[('external', 'rain')] == -3.0; l.check_closed()


def test_many_transfers_close_1e9():
    l = L(); rng = np.random.default_rng(0)
    for i in range(20000):
        a, b = (('a',), ('b',)) if i % 2 else (('b',), ('a',))
        l.transfer(a, b, float(rng.uniform(0, 1e-3)) if l[a] > 1e-3 else 0.0)
    l.check_closed()
    assert math.isclose(l.total(), 10.0, rel_tol=1e-12)


def test_stop_rule_nan_and_negative(small_world):
    w = small_world
    with pytest.raises(StopRule):
        w.check_state((np.array([1.0, np.nan]),))
    w.ledger.v[w.ledger.index[('object', 0)]] = -1.0
    with pytest.raises(StopRule):
        w.check_state()
