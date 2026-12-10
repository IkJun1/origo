"""W02·W04: 상세 ↔ 집계 전환은 장부 이체로만, 전후 질량 A 등급. 잠든 물체만 얼리고 같은 revision·자세로 되살린다. 순간이동 없음."""
import numpy as np
from origo.w_world.world import World
from origo.w_world.regions import Regions
from origo.w_world import terrain


def test_freeze_thaw_bodies_and_ledger():
    w = World(seed=0, threads=4); w.add_agent(0, 0, 0)
    rng = np.random.default_rng(2); objs = []
    for i in range(60):
        x, y = rng.uniform(-60, 60, 2); a = 0.06
        objs.append(w.add_object('granite', 'box', [a, a, a], [x, y, terrain.height_at(w.H, x, y) + a + 0.02]))
    for _ in range(150): w.control_tick()
    R = Regions(w, radius=40.0)
    before = {o: w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0, :7] for o in objs}
    total = w.ledger.total()
    R.update()
    far = [o for o in objs if np.hypot(*before[o][:2]) > 40]
    assert far and all(w.objects[o]['body'] is None for o in far)
    assert all(w.objects[o]['body'] is not None for o in objs if o not in far)
    w.control_tick(); w.ledger.check_closed(); assert w.ledger.total() == total
    R.radius = 200.0; R.update()                                      # 개체가 다가온 것처럼: 모두 상세로
    for o in objs:
        b = w.objects[o]['body']; x = w.core.poses64(np.array([b], np.uint32))[0, :7]
        assert np.array_equal(x, before[o]) and not w.core.is_active(b)  # 같은 자세, 잠든 채(순간이동 없음)
    for _ in range(50): w.control_tick()
    moved = max(np.abs(w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0, :3] - before[o][:3]).max() for o in objs)
    assert moved < 1e-9


def test_aggregate_dust_round_trip_closed():
    w = World(seed=0, threads=1); R = Regions(w)
    rng = np.random.default_rng(0); ch = (32, 32)
    R.open_dust(ch, rng.uniform(0, 1e-3, (64, 64)))
    total = w.ledger.total()
    for k in range(20):
        R.to_aggregate(ch); w.ledger.check_closed()
        R.to_detail(ch, seed=0, tick=k * 1000); w.ledger.check_closed()
        assert abs(R.cells[ch].sum() - w.ledger[('dust', ch, 'detail')]) <= 1e-12 * total
        assert (R.cells[ch] >= 0).all()
    assert abs(w.ledger.total() - total) <= 1e-9 * total
    a = Regions(World(seed=0, threads=1)); a.open_dust(ch, np.ones((4, 4))); a.to_aggregate(ch); a.to_detail(ch, 0, 7)
    b = Regions(World(seed=0, threads=1)); b.open_dust(ch, np.ones((4, 4))); b.to_aggregate(ch); b.to_detail(ch, 0, 7)
    assert np.array_equal(a.cells[ch], b.cells[ch])                 # 같은 시드 → 같은 분배
