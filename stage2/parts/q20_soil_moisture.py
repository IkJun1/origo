"""질문 20: Landlab SoilMoisture 물 수지. 칸 100개, 1시간 스텝(Tr = 0, Tb = 1 h)으로 50시간 + 폭풍(Tr 2 h, Tb 22 h) 50회.
수지: P = 차단(우리가 계산) + 유출 + 저류 변화(1000 pc Zr ds) + 누수 + 증발산. 기준: 칸마다 상대 1e-9(P 대비)."""
from common import *
from landlab import RasterModelGrid
from landlab.components import SoilMoisture

rng = np.random.default_rng(0)
rows = []
for label, Tr, Tb, nstep in [('hourly', 0.0, 1.0, 50), ('storm', 2.0, 22.0, 50)]:
    g = RasterModelGrid((12, 12))
    nc = g.number_of_cells
    g.add_zeros('vegetation__plant_functional_type', at='cell', dtype=int)
    g.add_field('vegetation__cover_fraction', np.full(nc, 0.6), at='cell')
    g.add_field('vegetation__live_leaf_area_index', np.full(nc, 1.5), at='cell')
    g.add_field('surface__potential_evapotranspiration_rate', np.full(nc, 4.0), at='cell')    # mm/day
    g.add_field('soil_moisture__initial_saturation_fraction', np.full(nc, 0.5), at='cell')
    g.add_zeros('rainfall__daily_depth', at='cell')
    sm = SoilMoisture(g, Tb=Tb, Tr=Tr)
    pc, zr = sm._soil_pc, sm._zr
    worst, worst_abs, tot = 0.0, 0.0, dict(P=0.0, I=0.0, R=0.0, dS=0.0, D=0.0, ET=0.0)
    t0 = time.perf_counter()
    for k in range(nstep):
        P = rng.exponential(5.0, nc) * (rng.random(nc) < 0.5)                  # mm
        g.at_cell['rainfall__daily_depth'][:] = P
        s0 = g.at_cell['soil_moisture__initial_saturation_fraction'].copy()
        sm._Tb, sm._Tr = Tb, Tr
        sm.update()
        s1 = g.at_cell['soil_moisture__saturation_fraction'].copy()
        I = np.minimum(g.at_cell['vegetation__cover_fraction'] * sm._interception_cap, P)
        R = g.at_cell['surface__runoff']; D = g.at_cell['soil_moisture__root_zone_leakage']; ET = g.at_cell['surface__evapotranspiration']
        dS = 1000.0 * pc * zr * (s1 - s0)
        res = P - (I + R + dS + D + ET)
        scale = np.maximum(P, 1.0)
        worst = max(worst, float(np.abs(res / scale).max())); worst_abs = max(worst_abs, float(np.abs(res).max()))
        for key, v in zip(tot, (P, I, R, dS, D, ET)): tot[key] += float(v.sum())
        g.at_cell['soil_moisture__initial_saturation_fraction'][:] = s1         # 다음 스텝의 초기값
    wall = time.perf_counter() - t0
    rows.append(dict(case=label, Tr_h=Tr, Tb_h=Tb, steps=nstep, worst_rel_residual=worst, worst_abs_residual_mm=worst_abs, totals_mm=tot,
                     negative_leakage=bool(any(True for _ in [0]) and float(np.min(g.at_cell['soil_moisture__root_zone_leakage'])) < 0),
                     ms_per_update_100cells=wall / nstep * 1e3, ok=bool(worst <= 1e-9)))
save('q20_soil_moisture', rows, criteria='per-cell water balance residual <= 1e-9 relative to max(P, 1 mm)')
