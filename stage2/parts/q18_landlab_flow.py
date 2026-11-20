"""질문 18·19: Landlab OverlandFlow(de Almeida). 18a 닫힌 그릇의 물 부피 보존, 18b 얇은 초기 수막, 18c 댐 붕괴 도달 시각, 19 비용·파기·저장 -> 복원."""
from common import *
from scenes import terrain
import landlab
from landlab import RasterModelGrid
from landlab.components import OverlandFlow

rows = []


def vol(grid):
    return float(grid.at_node['surface_water__depth'][grid.core_nodes].sum() * grid.dx * grid.dy)


def bowl(n=128, dx=1.0, h_init=1e-5):
    g = RasterModelGrid((n + 2, n + 2), xy_spacing=dx)
    g.set_closed_boundaries_at_grid_edges(True, True, True, True)
    x, y = g.x_of_node - g.x_of_node.mean(), g.y_of_node - g.y_of_node.mean()
    z = g.add_field('topographic__elevation', 0.0005 * (x ** 2 + y ** 2) / dx ** 0 + 0.3 * np.sin(x / 9.0), at='node')
    h = g.add_zeros('surface_water__depth', at='node')
    h[(x < -20) & (x > -45) & (np.abs(y) < 15)] = 0.5               # 웅덩이
    return g


# 18a, 18b
for h_init in [1e-5, 0.0]:
    g = bowl(h_init=h_init)
    v_before = vol(g)
    try:
        of = OverlandFlow(g, h_init=h_init, mannings_n=0.03, steep_slopes=True)
    except Exception as ex:
        rows.append(dict(test='18a', h_init=h_init, error=str(ex)[:200])); continue
    v_after_init = vol(g)
    t, vs, nan = 0.0, [], False
    while t < 600.0:
        dt = of.calc_time_step(); of.run_one_step(dt); t += dt
        vs.append(vol(g))
        if np.isnan(vs[-1]): nan = True; break
    dry = int((g.at_node['surface_water__depth'][g.core_nodes] <= 1e-9).sum())
    rows.append(dict(test='18a_18b', h_init=h_init, v_initial=v_before, v_after_component_init=v_after_init, film_added=v_after_init - v_before,
                     film_added_rel=(v_after_init - v_before) / v_before, v_end=vs[-1] if vs else None, rel_err_vs_after_init=abs(vs[-1] / v_after_init - 1) if vs else None,
                     rel_err_vs_initial=abs(vs[-1] / v_before - 1) if vs else None, max_rel_drift=float(np.max(np.abs(np.array(vs) / v_after_init - 1))) if vs else None,
                     min_depth=float(g.at_node['surface_water__depth'][g.core_nodes].min()), steps=len(vs), nan=nan,
                     ok=bool(vs and not nan and abs(vs[-1] / v_before - 1) <= 1e-9)))

# 18c 댐 붕괴
for dx, n in [(0.5, 1e-4), (0.25, 1e-4), (0.5, 0.01)]:
    nx = int(200 / dx) + 2
    g = RasterModelGrid((5, nx), xy_spacing=dx)
    g.set_closed_boundaries_at_grid_edges(True, True, True, True)
    g.add_zeros('topographic__elevation', at='node')
    h = g.add_zeros('surface_water__depth', at='node')
    x = g.x_of_node - dx                                              # 첫 코어 열이 x = 0
    h[(x < 100.0) & (x >= 0)] = 1.0
    of = OverlandFlow(g, h_init=1e-5, mannings_n=n, steep_slopes=True)
    t, t_arr = 0.0, None
    probe = g.core_nodes[np.argmin(np.abs(x[g.core_nodes] - 150.0))]
    while t < 20.0 and t_arr is None:
        dt = of.calc_time_step(); of.run_one_step(dt); t += dt
        if g.at_node['surface_water__depth'][probe] > 1e-3: t_arr = t
    ritter = 50.0 / (2 * np.sqrt(9.80665 * 1.0))
    rows.append(dict(test='18c_dambreak', dx=dx, mannings_n=n, t_arrival=t_arr, t_ritter=ritter, rel_err=None if t_arr is None else t_arr / ritter - 1,
                     abs_err_ms=None if t_arr is None else (t_arr - ritter) * 1e3, ok=bool(t_arr is not None and abs(t_arr / ritter - 1) <= 0.10)))

# 19 비용: 128 m 청크, P03 지형, 비 50 mm/h, 120초 돌린 뒤 60초를 잰다
for dx in [1.0, 0.5, 0.25]:
    n = int(128 / dx)
    g = RasterModelGrid((n + 2, n + 2), xy_spacing=dx)
    g.set_closed_boundaries_at_grid_edges(True, True, True, True)
    x, y = g.x_of_node - g.x_of_node.mean(), g.y_of_node - g.y_of_node.mean()
    g.add_field('topographic__elevation', terrain(x + 40, y + 40), at='node')
    g.add_zeros('surface_water__depth', at='node')
    rain = 50e-3 / 3600.0
    of = OverlandFlow(g, h_init=1e-5, mannings_n=0.03, rainfall_intensity=rain, steep_slopes=True)
    t = 0.0
    while t < 120.0:
        dt = of.calc_time_step(); of.run_one_step(dt); t += dt
    t0 = time.perf_counter(); t1 = t; nst = 0
    while t < t1 + 60.0:
        dt = of.calc_time_step(); of.run_one_step(dt); t += dt; nst += 1
    wall = time.perf_counter() - t0
    rows.append(dict(test='19_cost', dx=dx, cells=n * n, ms_per_sim_s=wall / (t - t1) * 1e3, steps_per_sim_s=nst / (t - t1), mean_dt=(t - t1) / nst,
                     ok=bool(wall / (t - t1) * 1e3 <= 25.0)))

# 19 파기 + 저장 -> 복원 (1 m, 비 없음, 그릇)
g = bowl(); of = OverlandFlow(g, h_init=0.0, mannings_n=0.03, steep_slopes=True)
v0 = vol(g)
for _ in range(200): of.run_one_step(of.calc_time_step())
z = g.at_node['topographic__elevation']; x = g.x_of_node - g.x_of_node.mean()
z[(np.abs(x) < 5)] -= 0.3                                             # 파기: 지형을 고친다(물 깊이는 그대로)
for _ in range(200): of.run_one_step(of.calc_time_step())
dig_err = abs(vol(g) / v0 - 1)
# 저장: 격자 필드 전부 + 컴포넌트 시간
saved = {(loc, k): np.array(g[loc][k]).copy() for loc in ('node', 'link') for k in g[loc].keys()}
saved_internal = of._h_links.copy()
ref_g, ref_of = g, of
for _ in range(300): ref_of.run_one_step(ref_of.calc_time_step())
ref_h = np.array(ref_g.at_node['surface_water__depth']).copy()
g2 = RasterModelGrid(g.shape, xy_spacing=g.dx); g2.set_closed_boundaries_at_grid_edges(True, True, True, True)
for (loc, k), arr in saved.items(): g2.add_field(k, arr.copy(), at=loc, clobber=True)
res = {}
for with_internal in [False, True]:
    g2 = RasterModelGrid(g.shape, xy_spacing=g.dx); g2.set_closed_boundaries_at_grid_edges(True, True, True, True)
    for (loc, k), arr in saved.items(): g2.add_field(k, arr.copy(), at=loc, clobber=True)
    of2 = OverlandFlow(g2, h_init=0.0, mannings_n=0.03, steep_slopes=True)
    if with_internal:     # 생성자가 필드를 고치므로 만든 뒤에 다시 써 넣고, 필드 밖 내부 상태(_h_links)도 넣는다
        for (loc, k), arr in saved.items(): g2[loc][k][:] = arr
        of2._h_links[:] = saved_internal
    for _ in range(300): of2.run_one_step(of2.calc_time_step())
    h2 = np.array(g2.at_node['surface_water__depth'])
    res[with_internal] = (bool(np.array_equal(h2, ref_h)), float(np.abs(h2 - ref_h).max()))
rows.append(dict(test='19_dig_restore', dig_vol_rel_err=dig_err, restore_fields_only_bitwise=res[False][0], restore_fields_only_max_diff=res[False][1],
                 restore_with_h_links_bitwise=res[True][0], restore_with_h_links_max_diff=res[True][1],
                 saved_fields=[f'{a}:{b}' for a, b in saved], ok=bool(dig_err <= 1e-9 and res[True][0])))
save('q18_landlab_flow', rows, landlab=landlab.__version__)
