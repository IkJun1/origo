"""W03: 시계 하나, 잘못된 진행 거부, 저장 → 복원 → 계속 실행 = 연속 실행(비트 동일). 구속(쥐기·관절)이 낀 상태 포함(12절 5)."""
import numpy as np
import pytest
from conftest import run
from origo.w_world.clock import Clock
from origo.w_world.world import World


@pytest.mark.parametrize('bad', [-1, 1.5, float('nan'), True, '3'])
def test_clock_rejects_bad_advance(bad):
    with pytest.raises(ValueError):
        Clock().advance(bad)


def test_core_rejects_negative_steps(small_world):
    with pytest.raises(ValueError):
        small_world.core.advance(-1)


def test_save_only_at_control_boundary(small_world):
    small_world.core.advance(1); small_world.clock.advance(1)
    with pytest.raises(RuntimeError):
        small_world.save()


def test_restore_with_grips_bitwise(small_world):
    w = small_world
    run(w, 50)
    assert all(w.core.gripped(k, 1) >= 0 for k in range(2))       # 쥔 채 저장한다
    blob = w.save()
    w2 = World.restore(blob, threads=4)
    assert w2.state_hash() == w.state_hash()
    run(w, 300, 0.5); run(w2, 300, 0.5)                           # 휘두르기·걷기 3초
    assert w2.state_hash() == w.state_hash()
    assert w2.clock.tick == w.clock.tick == 350 * 5


def test_restore_other_thread_count_bitwise(small_world):
    w = small_world; run(w, 20)
    w2 = World.restore(w.save(), threads=1)
    run(w, 100, 0.2); run(w2, 100, 0.2)
    assert w2.state_hash() == w.state_hash()


def test_rerun_same_seed_bitwise():
    from conftest import small_world as f
    a, b = f.__wrapped__(), f.__wrapped__()
    run(a, 100); run(b, 100)
    assert a.state_hash() == b.state_hash()
