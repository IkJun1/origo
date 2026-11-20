// 평평한 바닥 위 공이 저절로 구르는가: 바닥(상자/높이장) x 설정 x 공(반지름·밀도)
#include "common.h"
int main() {
	Out o("dbg_ball");
	for (int hf = 0; hf < 2; ++hf) for (auto &v : variants()) for (float R : {0.5f, 0.1f}) for (float rho : {7850.0f, 1000.0f}) {
		World w(0.002f, 1, &v);
		if (!hf) add_plane(w, 0.5f);
		else { std::vector<float> h(65 * 65, 0.0f); add_heightfield(w, h, 65, 0.15f, 0.5f); }
		BodyID b = add_sphere(w, R, RVec3(0.07, 0.04, R), rho, 0.5f);
		{ BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false); }
		for (int i = 0; i < 500; ++i) w.step();
		RVec3 p0 = w.bi().GetPosition(b);
		for (int i = 0; i < 2500; ++i) w.step();
		RVec3 p = w.bi().GetPosition(b);
		Row r; r.kb("heightfield", hf).ks("variant", v.name).kv("R", R).kv("rho", rho).kv("mass_kg", rho * 4.18879f * R * R * R).kv("drift_m_s", (p - p0).Length() / 5).kv("sink_mm", (R - p.GetZ()) * 1e3); o.add(r);
	}
}
