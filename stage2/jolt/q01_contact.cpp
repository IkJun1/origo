// 질문 1a~1d(1.1절 기준). 1a 미끄럼 튐, 1b 15도 경사 기어감, 1c 5단 쌓기, 1d 10 m/s 2 cm 구 -> 2 cm 판(시작 위상 5개).
#include "common.h"

int main() {
	Consts C = consts();
	const float B = float(C.BOX), H = B / 2, MU = float(C.MU), RHO = float(C.RHO);
	{
		Out o("q01a_slide");
		for (auto &v : variants()) for (float dt : dts()) for (float sp : {2.0f, 3.5f}) {
			World w(dt, 1, &v); add_plane(w, MU);
			BodyID b = add_box(w, Vec3(H, H, H), RVec3(0, 0, H), RHO, MU, EMotionType::Dynamic, &v);
			{ BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false); }   // 첫 판: 0.5초 안정 뒤 잠들어 속도를 써도 움직이지 않았다
			for (int i = 0; i < int(0.5f / dt); ++i) w.step();
			double z0 = w.bi().GetPosition(b).GetZ(), x0 = w.bi().GetPosition(b).GetX();
			w.bi().SetLinearVelocity(b, Vec3(sp, 0, 0));
			double hop = 0, t = 0;
			while (t < 3.0) { w.step(); t += dt; hop = std::max(hop, double(w.bi().GetPosition(b).GetZ()) - z0); if (w.bi().GetLinearVelocity(b).Length() < 1e-3f) break; }
			double dist = w.bi().GetPosition(b).GetX() - x0, ref = sp * sp / (2 * C.MU * C.G);
			Row r; r.ks("variant", v.name).kv("dt", dt).kv("v", sp).kv("hop_mm", hop * 1e3).kv("stop_err", dist / ref - 1).kv("rest_pen_mm", (H - z0) * 1e3)
				.kb("ok", hop <= 1e-3 && std::fabs(dist / ref - 1) <= 0.10); o.add(r);
		}
	}
	{
		Out o("q01b_incline");
		for (auto &v : variants()) for (float dt : dts()) {
			World w(dt, 1, &v); add_plane(w, MU);
			w.ps->SetGravity(Vec3(float(C.G * sin(C.INCLINE)), 0, float(-C.G * cos(C.INCLINE))));
			BodyID b = add_box(w, Vec3(H, H, H), RVec3(0, 0, H), RHO, MU, EMotionType::Dynamic, &v);
			BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false);
			for (int i = 0; i < int(1.0f / dt); ++i) w.step();
			RVec3 p0 = w.bi().GetPosition(b);
			for (int i = 0; i < int(10.0f / dt); ++i) w.step();
			double creep = (w.bi().GetPosition(b) - p0).Length() / 10.0;
			Row r; r.ks("variant", v.name).kv("dt", dt).kv("creep_m_s", creep).kb("ok", creep <= 1e-5); o.add(r);
		}
	}
	{
		Out o("q01c_stack");
		for (auto &v : variants()) for (float dt : dts()) {
			World w(dt, 1, &v); add_plane(w, MU);
			std::vector<BodyID> bs;
			for (int i = 0; i < 5; ++i) { bs.push_back(add_box(w, Vec3(H, H, H), RVec3(0, 0, H + i * B), RHO, MU, EMotionType::Dynamic, &v)); BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), bs.back()); lk.GetBody().SetAllowSleeping(false); }
			double t0 = now();
			for (int i = 0; i < int(10.0f / dt); ++i) w.step();
			std::vector<RVec3> p0; for (auto b : bs) p0.push_back(w.bi().GetPosition(b));
			for (int i = 0; i < int(10.0f / dt); ++i) w.step();
			double wall = now() - t0, drift = 0, pen = -1e9, gap = -1e9, prev = -H;
			for (int i = 0; i < 5; ++i) {
				RVec3 p = w.bi().GetPosition(bs[i]); drift = std::max(drift, double((p - p0[i]).Length()) / 10.0);
				double g = p.GetZ() - prev - B; pen = std::max(pen, -g); gap = std::max(gap, g); prev = p.GetZ();
			}
			Row r; r.ks("variant", v.name).kv("dt", dt).kv("pen_mm", pen * 1e3).kv("gap_mm", gap * 1e3).kv("drift_m_s", drift).kv("rtf", 20.0 / wall)
				.kb("ok", pen <= 2e-3 && gap <= 1e-3 && drift <= 1e-5); o.add(r);
		}
	}
	{
		Out o("q01d_bullet");
		std::vector<float> d2 = dts(); d2.push_back(0.0005f);
		for (auto &v : variants()) for (int ccd = 0; ccd < 2; ++ccd) for (float dt : d2) {
			double maxpen = 0, tin = 0; bool through = false;
			for (int k = 0; k < 5; ++k) {
				double x0 = -0.2 - k * C.BULLET_V * dt / 5 - 0.0007;
				World w(dt, 1, &v); w.ps->SetGravity(Vec3::sZero());
				add_box(w, Vec3(float(C.PLATE_T / 2), 0.5f, 0.5f), RVec3(C.PLATE_T / 2, 0, 0), RHO, MU, EMotionType::Static);
				BodyID b = add_sphere(w, float(C.BULLET_R), RVec3(x0, 0, 0), RHO, MU, 0.0f, ccd ? EMotionQuality::LinearCast : EMotionQuality::Discrete);
				w.bi().SetLinearVelocity(b, Vec3(float(C.BULLET_V), 0, 0));
				double t = 0, mp = 0, ti = 0;
				while (t < 0.3) { w.step(); t += dt; double pen = w.bi().GetPosition(b).GetX() + C.BULLET_R; if (pen > 1e-3) ti += dt; mp = std::max(mp, pen); }
				maxpen = std::max(maxpen, mp); tin = std::max(tin, ti); through |= w.bi().GetPosition(b).GetX() > C.PLATE_T;
			}
			Row r; r.ks("variant", v.name).kb("ccd_linearcast", ccd).kv("dt", dt).kv("max_pen_mm", maxpen * 1e3).kv("time_in_ms", tin * 1e3).kb("through", through)
				.kb("ok", !through && maxpen <= 5e-3 && tin <= 0.020 + 1e-9); o.add(r);
		}
	}
	return 0;
}
