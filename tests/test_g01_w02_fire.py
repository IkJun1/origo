"""G01 번개 → W02 먼 곳의 불 집계(A87). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 번개는 날씨(센 비 + 따뜻함)에서만 친다: 1년 시간별 번개 세기가 기온 15 °C 밑에서 0이다. 같은 시드 → 같은 번개.
- 8 km 세계 3년(시드 1): 불이 1번 넘게 붙고, 모두 4~10월(연중 90~300일)에 붙는다. 해마다 탄 청크가 전체의 20% 밑이다.
  불은 지나가는 앞머리라 끝에 타는 청크가 없다. 탄 청크의 식생이 줄고(그 시간 80%), 질소는 흙으로 돌아간다(장부 닫힘).
- 불 중간 저장 → 복원 → 빨리감기가 비트 동일하다."""
import numpy as np
from origo.w_world.world import World
from origo.w_world.sky import Sky


def test_lightning_needs_convection():
    s = Sky(1); t = np.arange(0, 365 * 86400, 3600.0); a = s.weather_at(t)
    assert (a['lightning'][a['T'] < 288.15] == 0).all() and a['lightning'].max() > 0
    assert np.array_equal(a['lightning'], Sky(1).weather_at(t)['lightning'])


def test_three_years_of_fires():
    w = World(seed=1, threads=2); c = w.chunks; m = ~c.detail; ev = []; burned_year = np.zeros((64, 64), bool); years = []
    for d in range(3 * 365):
        f0 = c.fires
        for _ in range(24):
            Bb = c.B.copy(); w.fast_forward(1); burned_year |= c.burning
            if c.burning.any(): assert (c.B[c.burning] < 0.25 * Bb[c.burning] + 0.05).all()      # 그 시간에 80% 넘게 탔다(자란 몫 조금)
        if c.fires > f0: ev.append(int(w.sky.doy_hour(w.clock.tick * 0.002)[0]))
        if d % 365 == 364: years.append(int(burned_year[m].sum())); burned_year[:] = False
    assert c.fires > 1 and all(90 <= x <= 300 for x in ev), ev
    assert all(y < 0.2 * m.sum() for y in years), years
    assert not c.burning.any()
    w.ledger.check_closed(); c.check()
    w.fast_forward(24 * 120)                                                      # 다음 봄(4월 끝)까지
    blob = w.save(); w.fast_forward(24 * 120); r = World.restore(blob, 2); r.fast_forward(24 * 120)
    assert r.state_hash() == w.state_hash() and np.array_equal(r.chunks.B, w.chunks.B) and r.chunks.fires == w.chunks.fires
