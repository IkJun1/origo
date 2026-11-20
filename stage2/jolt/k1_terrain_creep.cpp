// K1(1.5절): J-1(정지한 공이 저절로 구름)이 P03 지형에서 문제인가. tight, dt 2 ms, 8스레드.
// 평지(야영지 반경 10 m): 공 50, 볼록 돌 50, 막대 30, 작은 상자 50. 굴곡진 곳(반경 20~40 m): 돌 50, 상자 50.
// 3초 안정 -> 5초에 모두 0.2 m/s로 한 번 침 -> 33초까지. 잠들기 켬/끔.
#include "common.h"
#include <random>
#include <map>

int main() {
	Out o("k1_terrain_creep");
	const float DT = 0.002f, MU = 0.5f, RHO = 2650;
	auto tr = read_rows("terrain.txt"); int N = int(tr[0][0]); float half = float(tr[0][1]), cell = 2 * half / (N - 1);
	auto H = [&](double x, double y) {      // 지형 높이(쌍선형 보간), tr[1 + j][i]: j = y 칸, i = x 칸
		double fi = (x + half) / cell, fj = (y + half) / cell; int i = int(fi), j = int(fj); double a = fi - i, b = fj - j;
		auto h = [&](int jj, int ii) { return tr[1 + jj][ii]; };
		return (1 - a) * (1 - b) * h(j, i) + a * (1 - b) * h(j, i + 1) + (1 - a) * b * h(j + 1, i) + a * b * h(j + 1, i + 1);
	};
	std::vector<std::vector<Vec3>> stones;
	for (auto &r : read_rows("p03_awake.txt")) if (int(r[0]) == 0) { std::vector<Vec3> p; for (int i = 0; i < int(r[1]); ++i) p.push_back(Vec3(float(r[5 + 3 * i]), float(r[6 + 3 * i]), float(r[7 + 3 * i]))); stones.push_back(p); }
	for (int vi : {1, 3}) for (int sleep = 1; sleep >= 0; --sleep) {
		const Variant v = variants()[vi];   // 복사(첫 판은 임시 벡터 원소를 참조해 매달린 참조였다)
		World w(DT, 8, &v, 16384);
		std::vector<float> hf(N * N); for (int j = 0; j < N; ++j) for (int i = 0; i < N; ++i) hf[j * N + i] = float(tr[1 + (N - 1 - j)][i]);
		add_heightfield(w, hf, N, cell, MU);
		std::mt19937 rng(7); std::uniform_real_distribution<double> U(0, 1);
		struct Obj { BodyID id; std::string cls, region; };
		std::vector<Obj> objs;
		auto place = [&](const std::string &region, double rmin, double rmax) { double a = 2 * M_PI * U(rng), r = rmin + (rmax - rmin) * std::sqrt(U(rng)); return std::make_pair(r * std::cos(a), r * std::sin(a)); };
		auto finish = [&](BodyCreationSettings &b, const std::string &cls, const std::string &region) {
			b.mFriction = MU; b.mAllowSleeping = sleep; objs.push_back({w.bi().CreateAndAddBody(b, EActivation::Activate), cls, region});
		};
		for (int k = 0; k < 50; ++k) { auto [x, y] = place("flat", 1, 10); float r = float(0.03 + 0.07 * U(rng)); SphereShapeSettings s(r); s.SetDensity(RHO);
			BodyCreationSettings b(s.Create().Get(), RVec3(x, y, H(x, y) + r + 0.002), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); finish(b, "sphere", "flat"); }
		for (int region = 0; region < 2; ++region) for (int k = 0; k < 50; ++k) {
			auto [x, y] = region == 0 ? place("flat", 1, 10) : place("rough", 20, 40);
			auto &P = stones[k % stones.size()]; float zmin = 1e9f; for (auto &p : P) zmin = std::min(zmin, p.GetZ());
			Array<Vec3> a; for (auto &p : P) a.push_back(p); ConvexHullShapeSettings s(a, 0.001f); s.SetDensity(RHO);
			BodyCreationSettings b(s.Create().Get(), RVec3(x, y, H(x, y) - zmin + (region ? 0.01 : 0.002)), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); finish(b, "stone", region ? "rough" : "flat");
		}
		for (int k = 0; k < 30; ++k) { auto [x, y] = place("flat", 1, 10); float r = float(0.01 + 0.015 * U(rng)), hh = float(0.1 + 0.2 * U(rng)); CapsuleShapeSettings s(hh, r); s.SetDensity(600);
			BodyCreationSettings b(s.Create().Get(), RVec3(x, y, H(x, y) + r + 0.002), Quat::sRotation(Vec3::sAxisZ(), 0.5f * JPH_PI), EMotionType::Dynamic, L::MOVING); finish(b, "stick", "flat"); }
		for (int region = 0; region < 2; ++region) for (int k = 0; k < 50; ++k) {
			auto [x, y] = region == 0 ? place("flat", 1, 10) : place("rough", 20, 40); float L_ = float(0.005 + 0.015 * U(rng)); Vec3 hh(L_, L_ * 0.7f, L_ * 0.4f);
			BoxShapeSettings s(hh, convex_radius(&v, hh)); s.SetDensity(RHO);
			BodyCreationSettings b(s.Create().Get(), RVec3(x, y, H(x, y) + hh.GetZ() + (region ? 0.01 : 0.002)), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); finish(b, "box", region ? "rough" : "flat");
		}
		w.ps->OptimizeBroadPhase();
		double t = 0; auto run_to = [&](double T) { while (t < T - 1e-9) { w.step(); t += DT; } };
		fprintf(stderr, "%s sleep=%d built %zu objs\n", v.name.c_str(), sleep, objs.size());
		run_to(3.0);
		fprintf(stderr, "  settled\n");
		std::vector<RVec3> p3; for (auto &ob : objs) p3.push_back(w.bi().GetPosition(ob.id));
		run_to(5.0);
		std::vector<RVec3> p5; for (auto &ob : objs) p5.push_back(w.bi().GetPosition(ob.id));
		int asleep_before_kick = 0; for (auto &ob : objs) asleep_before_kick += !w.bi().IsActive(ob.id);
		for (auto &ob : objs) { double a = 2 * M_PI * U(rng); w.bi().ActivateBody(ob.id); w.bi().AddLinearVelocity(ob.id, Vec3(float(0.2 * std::cos(a)), float(0.2 * std::sin(a)), 0)); }
		// 다시 잠드는 시각(물체마다)
		std::vector<double> t_resleep(objs.size(), -1); std::vector<RVec3> p_rs(objs.size());
		while (t < 33.0 - 1e-9) {
			w.step(); t += DT;
			if (int(t / DT) % 2500 == 0) fprintf(stderr, "  t=%.1f\n", t);
			if (sleep) for (size_t i = 0; i < objs.size(); ++i) if (t_resleep[i] < 0 && !w.bi().IsActive(objs[i].id)) { t_resleep[i] = t; p_rs[i] = w.bi().GetPosition(objs[i].id); }
		}
		// 결과: 부류·구역별
		std::map<std::string, std::vector<int>> groups;
		for (size_t i = 0; i < objs.size(); ++i) groups[objs[i].cls + "/" + objs[i].region].push_back(int(i));
		for (auto &g : groups) {
			double pre_max = 0, post_max = 0, resleep_max = 0; int never = 0, over = 0, awake_end = 0;
			for (int i : g.second) {
				pre_max = std::max(pre_max, double((p5[i] - p3[i]).Length()) / 2.0);                 // 친 전 2초(3~5초)
				if (sleep) {
					if (t_resleep[i] < 0) { never++; continue; }
					resleep_max = std::max(resleep_max, t_resleep[i] - 5.0);
					double d = (w.bi().GetPosition(objs[i].id) - p_rs[i]).Length() / std::max(1e-9, 33.0 - t_resleep[i]);
					post_max = std::max(post_max, d); over += d > 1e-5;
				} else { /* 잠들기 끔: 8~33초 이동은 아래에서 */ }
				awake_end += w.bi().IsActive(objs[i].id);
			}
			Row r; r.ks("variant", v.name).kb("sleep", sleep).ks("group", g.first).kv("n", g.second.size()).kv("asleep_before_kick", asleep_before_kick).kv("drift_pre_kick_max_m_s", pre_max)
				.kv("resleep_s_max", resleep_max).kv("never_resleep", never).kv("drift_after_resleep_max_m_s", post_max).kv("n_over_1e-5", over).kv("awake_at_end", awake_end)
				.kb("ok", sleep ? (never == 0 && resleep_max <= 2.0 && post_max <= 1e-5) : true);
			o.add(r);
		}
		if (!sleep) {   // 잠들기 끔: 친 뒤 계속 움직이는 속도(마지막 상태) 부류별 최대
			std::map<std::string, double> vmax; for (auto &ob : objs) { double s = w.bi().GetLinearVelocity(ob.id).Length(); vmax[ob.cls + "/" + ob.region] = std::max(vmax[ob.cls + "/" + ob.region], s); }
			for (auto &kv : vmax) { Row r; r.ks("variant", v.name).kb("sleep", false).ks("group", kv.first).kv("speed_at_33s_max_m_s", kv.second); o.add(r); }
		}
	}
	return 0;
}
