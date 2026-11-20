// 질문 2(반발), 3(조각 더미), 4(잠든 물체 비용·함정), 5(높이장 위 철구, 작은 빠른 구). 1.1절 기준.
#include "common.h"

static void no_sleep(World &w, BodyID b) { BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false); }

int main(int argc, char **argv) {
	Consts C = consts();
	const float MU = float(C.MU), RHO = float(C.RHO);
	std::string only = argc > 1 ? argv[1] : "";
	if (only.empty() || only == "2") {
		Out o("q02_restitution");
		for (auto &v : variants()) for (float dt : dts()) for (float e : {0.5f, 0.1f, 0.05f}) {
			World w(dt, 1, &v);
			{ BoxShapeSettings ss(Vec3(50, 50, 0.5f), 0.0f); BodyCreationSettings bcs(ss.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC); bcs.mFriction = MU; bcs.mRestitution = e; w.bi().CreateAndAddBody(bcs, EActivation::DontActivate); }
			BodyID b = add_sphere(w, float(C.DROP_R), RVec3(0, 0, C.DROP_R + C.DROP_H), RHO, MU, e);
			bool hit = false; double h1 = 0, maxpen = 0;
			for (int i = 0; i < int(2.0f / dt); ++i) {
				w.step(); double gap = w.bi().GetPosition(b).GetZ() - C.DROP_R; maxpen = std::max(maxpen, -gap);
				if (w.bi().GetLinearVelocity(b).GetZ() > 0) hit = true;
				if (hit) h1 = std::max(h1, gap);
				if (hit && w.bi().GetLinearVelocity(b).GetZ() < 0) break;
			}
			double em = std::sqrt(std::max(h1, 0.0) / C.DROP_H);
			Row r; r.ks("variant", v.name).kv("dt", dt).kv("e_target", e).kv("e_measured", em).kv("max_pen_mm", maxpen * 1e3)
				.kb("ok", e < 0.15 ? em <= 0.15 : std::fabs(h1 / (e * e * C.DROP_H) - 1) <= 0.30); o.add(r);
		}
	}
	if (only.empty() || only == "3") {
		Out o("q03_fragments");
		auto fr = read_rows("fragments.txt"); auto walls = read_rows("pit_walls.txt");
		std::vector<float> d2 = dts(); d2.push_back(0.0005f);
		for (auto &v : variants()) for (int sleep = 0; sleep < 2; ++sleep) for (float dt : d2) {
			World w(dt, 1, &v); add_plane(w, MU);
			for (auto &r : walls) add_box(w, Vec3(float(r[0]), float(r[1]), float(r[2])), RVec3(r[3], r[4], r[5]), RHO, MU, EMotionType::Static, &v);
			std::vector<BodyID> bs;
			for (auto &r : fr) { bs.push_back(add_box(w, Vec3(float(r[0]), float(r[1]), float(r[2])), RVec3(r[3], r[4], r[5]), RHO, MU, EMotionType::Dynamic, &v)); if (!sleep) no_sleep(w, bs.back()); }
			double t0 = now();
			for (int i = 0; i < int(2.0f / dt); ++i) w.step();
			std::vector<RVec3> p0; for (auto b : bs) p0.push_back(w.bi().GetPosition(b));
			for (int i = 0; i < int(2.0f / dt); ++i) w.step();
			double wall = now() - t0;
			int n_over = 0, below = 0, asleep = 0; double dmax = 0, lmax = 0;
			for (size_t i = 0; i < bs.size(); ++i) {
				RVec3 p = w.bi().GetPosition(bs[i]); double d = (p - p0[i]).Length() / 2.0; dmax = std::max(dmax, d);
				if (d > 1e-5) { n_over++; lmax = std::max(lmax, 2e3 * fr[i][0]); }
				if (p.GetZ() < -1e-3) below++;
				if (!w.bi().IsActive(bs[i])) asleep++;
			}
			// 정지 관통: 접촉 캐시의 점 쌍 거리(패치)로 잰다. 점1은 몸체1 질량 중심 좌표, 점2는 몸체2 좌표
			Array<ContactConstraintManager::LastContactImpulse> li; w.ps->GetContactManager().GetLastContactImpulses(li);
			double pen = 0;
			for (auto &c : li) {
				RMat44 t1 = w.bi().GetCenterOfMassTransform(c.mBodyA), t2 = w.bi().GetCenterOfMassTransform(c.mBodyB);
				Vec3 n = (t2.Multiply3x3(Vec3(c.mNormalInB))).Normalized();
				for (uint k = 0; k < c.mNumPoints; ++k) { RVec3 a = t1 * Vec3(c.mPosition1[k]), b = t2 * Vec3(c.mPosition2[k]); pen = std::max(pen, double((a - b).Dot(n))); }
			}
			Row r; r.ks("variant", v.name).kb("sleep", sleep).kv("dt", dt).kv("drift_max_m_s", dmax).kv("n_over", n_over).kv("over_Lmax_mm", lmax).kv("pen_mm", pen * 1e3)
				.kv("below_floor", below).kv("asleep", asleep).kv("rtf", 4.0 / wall).kb("ok", dmax <= 1e-5 && pen <= 1e-3 && below == 0); o.add(r);
		}
	}
	if (only.empty() || only == "4") {
		Out o("q04_sleep");
		const float S = 0.05f, DT = 0.005f;
		for (int threads : {1, 8}) for (int n : {0, 200, 5000}) for (int sleep = 0; sleep < 2; ++sleep) {
			World w(DT, threads); add_plane(w, MU, 200);
			int side = std::max(1, int(std::ceil(std::sqrt(double(n)))));
			std::vector<BodyID> bs;
			for (int i = 0; i < n; ++i) { bs.push_back(add_box(w, Vec3(S, S, S), RVec3((i % side) * 0.3, (i / side) * 0.3, S), RHO, MU, EMotionType::Dynamic, nullptr)); if (!sleep) no_sleep(w, bs.back()); }
			double t_sleep = -1;
			for (int i = 0; i < int(3.0f / DT); ++i) { w.step(); if (sleep && n && t_sleep < 0 && i % 20 == 0) { bool all = true; for (auto b : bs) if (w.bi().IsActive(b)) { all = false; break; } if (all) t_sleep = i * DT; } }
			double t0 = now(); for (int i = 0; i < 400; ++i) w.step(); double ms = (now() - t0) / 400 * 1e3;
			Row r; r.ks("test", "cost").kv("threads", threads).kv("n", n).kb("sleep", sleep).kv("ms_per_step", ms).kv("time_to_sleep_s", t_sleep); o.add(r);
		}
		auto fresh = [&](World &w, BodyID &A, BodyID &Bb, BodyID &Cc, BodyID &ball) {
			add_plane(w, MU); A = add_box(w, Vec3(S, S, S), RVec3(-1, 0, S), RHO, MU); Bb = add_box(w, Vec3(S, S, S), RVec3(-1, 0, 3 * S), RHO, MU);
			Cc = add_box(w, Vec3(S, S, S), RVec3(-2, 0, S), RHO, MU); ball = add_sphere(w, 0.03f, RVec3(-3, 0, S), RHO, MU);
			for (int i = 0; i < int(3.0f / DT); ++i) w.step();
		};
		{ World w(DT); BodyID A, Bb, Cc, ball; fresh(w, A, Bb, Cc, ball);
		  int asleep0 = !w.bi().IsActive(A) + !w.bi().IsActive(Bb) + !w.bi().IsActive(Cc) + !w.bi().IsActive(ball);
		  w.bi().SetLinearVelocity(ball, Vec3(5, 0, 0)); w.bi().ActivateBody(ball);
		  double t_hit = -1, t_move = -1, t = 0;
		  for (int i = 0; i < int(1.0f / DT); ++i) { w.step(); t += DT; if (t_hit < 0 && w.bi().GetPosition(ball).GetX() + 0.03 >= w.bi().GetPosition(Cc).GetX() - S - 1e-3) t_hit = t; if (t_hit >= 0 && t_move < 0 && std::fabs(w.bi().GetLinearVelocity(Cc).GetX()) > 1e-3) t_move = t; }
		  Row r; r.ks("test", "1_hit").kv("asleep_before", asleep0).kv("delay_ms", (t_move - t_hit) * 1e3).kb("ok", t_move >= 0 && t_move - t_hit <= 0.05); o.add(r);
		  for (int i = 0; i < int(5.0f / DT); ++i) w.step();
		  Row r4; r4.ks("test", "4_resleep").kb("C_asleep", !w.bi().IsActive(Cc)).kb("ok", !w.bi().IsActive(Cc)); o.add(r4); }
		{ World w(DT); BodyID A, Bb, Cc, ball; fresh(w, A, Bb, Cc, ball);
		  w.bi().SetPosition(A, RVec3(-1, 1, S), EActivation::DontActivate);     // 받침을 깨우지 않고 옮긴다
		  for (int i = 0; i < int(1.0f / DT); ++i) w.step();
		  Row r; r.ks("test", "2_support_moved_no_activate").kv("B_z", w.bi().GetPosition(Bb).GetZ()).kb("ok", w.bi().GetPosition(Bb).GetZ() < 2 * S); o.add(r); }
		{ World w(DT); BodyID A, Bb, Cc, ball; fresh(w, A, Bb, Cc, ball);
		  w.bi().RemoveBody(A); w.bi().DestroyBody(A);
		  for (int i = 0; i < int(1.0f / DT); ++i) w.step();
		  Row r; r.ks("test", "2_support_removed").kv("B_z", w.bi().GetPosition(Bb).GetZ()).kb("ok", w.bi().GetPosition(Bb).GetZ() < 2 * S); o.add(r); }
		{ World w(DT); BodyID A, Bb, Cc, ball; fresh(w, A, Bb, Cc, ball);
		  RVec3 c0 = w.bi().GetPosition(Cc);
		  for (int i = 0; i < int(0.5f / DT); ++i) { w.bi().AddForce(Cc, Vec3(50, 0, 0)); w.step(); }
		  Row r; r.ks("test", "3_force_on_sleeping").kv("C_dx", (w.bi().GetPosition(Cc) - c0).GetX()).kb("ok", std::fabs((w.bi().GetPosition(Cc) - c0).GetX()) > 1e-3); o.add(r); }
	}
	if (only.empty() || only == "5") {
		Out o("q05_hfield");
		const int N = 65; const float CELL = 0.15f, R = 0.5f;
		std::vector<float> h(N * N, 0.0f);
		std::vector<float> d2 = dts(); d2.push_back(0.0005f);
		for (auto &v : variants()) for (float dt : d2) {
			World w(dt, 1, &v); add_heightfield(w, h, N, CELL, MU);
			BodyID b = add_sphere(w, R, RVec3(0.07, 0.04, R), float(C.STEEL), MU); no_sleep(w, b);
			for (int i = 0; i < int(1.0f / dt); ++i) w.step();
			RVec3 p0 = w.bi().GetPosition(b);
			for (int i = 0; i < int(10.0f / dt); ++i) w.step();
			double drift = (w.bi().GetPosition(b) - p0).Length() / 10;
			World w2(dt, 1, &v); add_heightfield(w2, h, N, CELL, MU);
			BodyID b2 = add_sphere(w2, R, RVec3(0.07, 0.04, R), float(C.STEEL), MU); no_sleep(w2, b2);
			for (int i = 0; i < int(1.0f / dt); ++i) w2.step();
			double z0 = w2.bi().GetPosition(b2).GetZ(); w2.bi().SetLinearVelocity(b2, Vec3(1, 0, 0)); w2.bi().SetAngularVelocity(b2, Vec3(0, 1 / R, 0));
			double wob = 0; for (int i = 0; i < int(3.0f / dt); ++i) { w2.step(); wob = std::max(wob, std::fabs(double(w2.bi().GetPosition(b2).GetZ()) - z0)); }
			RVec3 pe = w2.bi().GetPosition(b2);
			Row r; r.ks("variant", v.name).ks("test", "steel_ball").kv("dt", dt).kv("drift_m_s", drift).kv("rest_pen_mm", (R - p0.GetZ()) * 1e3).kv("roll_wobble_mm", wob * 1e3)
				.kv("roll_dist_m", pe.GetX() - 0.07).kv("y_dev_mm", (pe.GetY() - 0.04) * 1e3).kb("ok", drift <= 1e-5 && wob <= 1e-3); o.add(r);
			for (int ccd = 0; ccd < 2; ++ccd) {
				double worst = 0;
				for (int k = 0; k < 5; ++k) {
					World w3(dt, 1, &v); w3.ps->SetGravity(Vec3::sZero()); add_heightfield(w3, h, N, CELL, MU);
					BodyID s = add_sphere(w3, float(C.BULLET_R), RVec3(0.07, 0.04, 0.2 + k * C.BULLET_V * dt / 5), RHO, MU, 0.0f, ccd ? EMotionQuality::LinearCast : EMotionQuality::Discrete);
					w3.bi().SetLinearVelocity(s, Vec3(0, 0, -float(C.BULLET_V)));
					double zmin = 1; for (int i = 0; i < int(0.3f / dt); ++i) { w3.step(); zmin = std::min(zmin, double(w3.bi().GetPosition(s).GetZ()) - C.BULLET_R); }
					worst = std::min(worst, zmin);
				}
				Row r2; r2.ks("variant", v.name).ks("test", "small_fast_drop").kb("ccd_linearcast", ccd).kv("dt", dt).kv("max_pen_mm", -worst * 1e3).kb("through", worst < -0.5).kb("ok", -worst <= 5e-3); o.add(r2);
			}
		}
	}
	return 0;
}
