"""눈이 쌓이고 녹는다(G01 '눈', A92). 기준은 돌리기 전에 적었다(장부 A, 해석 1e-9):
- 상세 흙: 눈 오는 시간(기온 −5 °C, 비 2 mm/h, 증발 0)에 마른 칸마다 눈 = 비 × 시간 × ρ × 칸 넓이(1e-9), 흙 물은 그대로, 젖은 칸(못)은 물로 받는다.
  +5 °C 3시간 뒤 칸마다 녹은 양 = DDF · 5 K · 3 h(1e-9, 눈이 남아 있는 동안), 녹은 물은 흙이 받는다. 장부·물·흙 배열 닫힘.
- 집계 청크: 청크 기온(감률 포함) 0 °C 밑에서 내린 물은 Sn에 쌓이고 흙은 받지 않는다. 0 °C 위면 녹는다(청크마다 DDF · ΔT · dt, 1e-9).
  상세 ↔ 집계 전환에서 눈 kg이 그대로다(1e-9).
- 그림: 눈 덮인 칸의 삼각형이 둘레 지형 표본 + 눈 두께(물 환산 / 250 kg/m³) + 1 mm(땅과 겹쳐 깜박이지 않게) 높이에 있다(1e-4 m 안, float32).
- 한 해(개체 없는 빨리감기, 틱 0 = 4월 1일): 1~2월 어느 날 청크 절반 넘게 눈(물 환산 1 mm 넘게)이 덮이고, 7월에는 눈이 없다. 장부 닫힘."""
import numpy as np
from origo.w_world.world import World
from origo.f_fluids.soil import DDF, T_F
from origo.w_world.clock import PERIODS, DT

HOUR = PERIODS['aggregate'] * DT


def wx(T, rain=0.0):
    return dict(rain=rain, pet=0.0, T=T, snow=rain > 0 and T < T_F)


def test_detail_snow_piles_on_dry_cells_and_melts_into_soil():
    w = World(seed=0, threads=2); s = w.water.surf; so = w.water.soil
    s.add(2.5, 2.5, 50.0, ('external', 'world')); S0 = so.S.copy(); A = s.cell ** 2
    r = 2e-3 / 3600.0; so.weather(wx(268.15, r)); so.step(HOUR)
    j, i = s.ij(10.5, 10.5); jw, iw = s.ij(2.5, 2.5)
    assert abs(s.snow[j, i] - r * HOUR * 1000.0 * A) <= 1e-9 and s.snow[jw, iw] == 0.0
    assert np.array_equal(so.S[s.h <= 1e-4], S0[s.h <= 1e-4])
    w.ledger.check_closed(); w.water.check()
    sn0 = s.snow[j, i]; Sa = so.S[j, i]; so.weather(wx(278.15)); so.step(3 * HOUR)
    melt = DDF * 5.0 * 3 * HOUR * 1000.0 * A; assert melt < sn0
    assert abs((sn0 - s.snow[j, i]) - melt) <= 1e-9, (sn0 - s.snow[j, i], melt)
    assert so.S[j, i] > Sa
    w.ledger.check_closed(); w.water.check()


def test_aggregate_snow_and_chunk_switch_keep_snow():
    w = World(seed=0, threads=2); c = w.chunks; m = ~c.detail
    r = 2e-3 / 3600.0; S0 = c.S.copy(); wxc = dict(wx(268.15 + 0.0065 * c.z.max() - 1.0, r), sun=dict(ghi=0.0), rh=0.9)  # 모든 청크가 0 °C 밑
    c.hourly(wxc)
    assert np.allclose(c.Sn[m], r * 3600.0, rtol=0, atol=1e-12) and np.array_equal(c.S[m] >= S0[m] - 1e-12, np.ones(m.sum(), bool))
    w.ledger.check_closed(); c.check()
    Sn = c.Sn.copy(); T = 278.15; c.hourly(dict(wx(T), sun=dict(ghi=0.0), rh=0.9))
    Tc = T - 0.0065 * c.z; want = np.minimum(Sn, DDF * np.maximum(Tc - T_F, 0) * 3600.0)
    assert np.allclose((Sn - c.Sn)[m], want[m], rtol=0, atol=1e-12)
    w.ledger.check_closed(); c.check()
    # 상세 창에 눈을 쌓고 집계로 넘겼다가 되살린다
    s = w.water.surf; so = w.water.soil; so.weather(wx(268.15, r)); so.step(HOUR); kg = s.snow_kg; assert kg > 0
    c.to_aggregate(w); assert s.snow_kg == 0 and abs(c.Sn[c.home] * c.A * 1000.0 - kg) <= 1e-9 * kg
    c.to_detail(w); assert abs(s.snow_kg - kg) <= 1e-9 * kg
    w.ledger.check_closed(); w.water.check(); c.check()


def test_snow_mesh_follows_ground():
    w = World(seed=0, threads=2); s = w.water.surf; so = w.water.soil
    so.weather(wx(268.15, 2e-3 / 3600.0)); so.step(HOUR)
    T = w.water.snow_mesh(force=True).reshape(-1, 3, 3); j, i = s.ij(10.5, 10.5)
    d = s.snow[j, i] / (250.0 * s.cell ** 2)
    c = T[np.argmin(np.hypot(T[:, 0, 0] - 10.5, T[:, 0, 1] - 10.5))][0]           # 그 칸 가운데 꼭짓점
    assert abs(c[2] - (w.H[2 * j + 1, 2 * i + 1] + d + 1e-3)) <= 1e-4, (c, d)


def test_one_year_snow_in_winter_not_in_july():
    w = World(seed=0, threads=2); c = w.chunks; m = ~c.detail; winter = summer = 0.0
    for day in range(365):
        w.fast_forward(24)
        doy = (90 + day) % 365
        if doy < 59: winter = max(winter, float((c.Sn[m] > 1e-3).mean()))
        if 181 <= doy < 212: summer = max(summer, float(c.Sn[m].max()))
    assert winter > 0.5 and summer == 0.0, (winter, summer)
    w.ledger.check_closed(); c.check(); w.water.check()
