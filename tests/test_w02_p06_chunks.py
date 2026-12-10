"""8 km 집계 청크(W02·G02 '먼 지역은 집계'·F03, A73)와 P06 빨리감기, 10년 장기 실행. 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 64 × 64 청크(128 m, 8 km)가 한 시간 스텝으로 돈다. 청크 배열 합 = 장부 계정, 질량 장부 닫힘(1e-9).
- P06: 개체 없는 8 km 세계(집계 청크 4,095개 + 상세 청크 1개)의 빨리감기가 실시간 10,000배 이상(30일을 재서).
- 같은 시드 → 청크 상태 비트 같음. 빨리감기 중 저장 → 복원 → 계속이 비트 동일.
- 높은 청크가 더 춥다(−6.5 K/km): 식생이 읽는 기온이 높이에 따라 그만큼 낮다.
  (처음 기준 '가장 높은 10% 청크의 여름 생체량 증가가 가장 낮은 10%보다 작다'는 틀렸다: 고도 차가 약 ±100 m(0.6 K)이고 여름 저지대가
  최적 온도 22 °C 위라 높은 곳이 조금 더 자랐다(0.216 대 0.207 kg/m²). 계절을 골라 맞추지 않고 기온 감률을 직접 본다.)
- 10년: NaN 0, 장부 닫힘, 흙 물이 0~공극 안, 생체량이 0.05~3 kg/m² 안, 해마다 여름(8월 말) 평균 생체량 > 늦겨울(3월 초).
- G04(A80): 10년 동안 초식 동물 집계가 음수가 되지 않고 사라지지도 않으며(> 1e-4 kg/m²) 끝없이 늘지 않는다(< 0.05 kg/m²). 흙 질소가 음수가 되지 않는다."""
import time
import numpy as np
from origo.w_world.world import World
from origo.w_world import chunks as C

DAY = 24


def test_p06_8km_world_speed_and_closure():
    w = World(seed=0, threads=2); assert w.chunks.S.shape == (64, 64) and w.chunks.detail.sum() == 1
    t0 = time.perf_counter(); w.fast_forward(30 * DAY); wall = time.perf_counter() - t0
    x = 30 * 86400 / wall; assert x >= 10_000, x
    w.chunks.check(); w.ledger.check_closed()


def test_same_seed_same_chunks_and_restore():
    a, b = World(seed=5, threads=2), World(seed=5, threads=2)
    a.fast_forward(10 * DAY); b.fast_forward(10 * DAY)
    assert all(np.array_equal(a.chunks.state()[k], b.chunks.state()[k]) for k in ('S', 'W', 'B', 'Nk'))
    blob = a.save(); a.fast_forward(5 * DAY); r = World.restore(blob, 2); r.fast_forward(5 * DAY)
    assert all(np.array_equal(a.chunks.state()[k], r.chunks.state()[k]) for k in ('S', 'W', 'B', 'Nk')) and a.state_hash() == r.state_hash()


def test_lapse_rate_reaches_vegetation(monkeypatch):
    w = World(seed=0, threads=2); c = w.chunks; seen = {}
    real = C.beta_T
    def spy(T, *a): seen['T'] = np.array(T); return real(T, *a)
    monkeypatch.setattr(C, 'beta_T', spy); c.hourly(w.hour_wx(1_800_000))
    wx = w.hour_wx(1_800_000); assert np.allclose(seen['T'], wx['T'] - 273.15 - 0.0065 * c.z) and np.ptp(c.z) > 50


def test_ten_years_long_run():
    w = World(seed=0, threads=2); c = w.chunks; m = ~c.detail
    start = 90                                                                  # 틱 0 = 4월 1일(연중 90일)
    for y in range(10):
        w.fast_forward(((60 - start) % 365 or 365) * DAY if y == 0 else 0)      # 첫해: 3월 1일까지
        if y: w.fast_forward(0)
        Bm = c.B[m].copy(); w.fast_forward(180 * DAY); Bs = c.B[m].copy()       # 3월 1일 → 8월 28일
        assert Bs.mean() > Bm.mean(), (y, Bm.mean(), Bs.mean())
        w.fast_forward(185 * DAY)                                               # 다음 3월 1일
        c.check(); w.ledger.check_closed()
        assert (c.S >= 0).all() and (c.S <= c.por * c.depth + 1e-12).all()
        assert 0.05 <= c.B[m].min() and c.B[m].max() <= 3.0, (c.B[m].min(), c.B[m].max())
        assert 1e-4 < c.Hb[m].min() and c.Hb[m].max() < 0.05 and c.Nk.min() >= 0, (c.Hb[m].min(), c.Hb[m].max())
