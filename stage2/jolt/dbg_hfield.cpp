// 높이장 위 철구가 저절로 구르는 원인 찾기: 바닥 종류, 표본 수, 블록 크기, 공 위치
#include "common.h"
int main() {
	Out o("dbg_hfield");
	struct Case { const char *name; int n; int block; float cell; float x, y; bool box; };
	std::vector<Case> cs = {{"box_ground", 0, 0, 0, 0.07f, 0.04f, true}, {"hf65_b4", 65, 4, 0.15f, 0.07f, 0.04f, false}, {"hf65_b2", 65, 2, 0.15f, 0.07f, 0.04f, false},
		{"hf64_b4", 64, 4, 0.15f, 0.07f, 0.04f, false}, {"hf65_b4_at_vertex", 65, 4, 0.15f, 0.0f, 0.0f, false}, {"hf65_b4_cell_center", 65, 4, 0.15f, 0.075f, 0.075f, false}};
	for (auto &c : cs) {
		World w(0.002f);
		if (c.box) add_plane(w, 0.5f);
		else {
			std::vector<float> h(c.n * c.n, 0.0f);
			HeightFieldShapeSettings ss(h.data(), Vec3(-0.5f * c.cell * (c.n - 1), 0, -0.5f * c.cell * (c.n - 1)), Vec3(c.cell, 1, c.cell), c.n); ss.mBlockSize = c.block;
			auto r = ss.Create(); if (r.HasError()) { printf("%s err %s\n", c.name, r.GetError().c_str()); continue; }
			BodyCreationSettings bcs(r.Get(), RVec3::sZero(), Quat::sRotation(Vec3::sAxisX(), 0.5f * JPH_PI), EMotionType::Static, L::STATIC); bcs.mFriction = 0.5f;
			w.bi().CreateAndAddBody(bcs, EActivation::DontActivate);
		}
		BodyID b = add_sphere(w, 0.5f, RVec3(c.x, c.y, 0.5), 7850, 0.5f);
		{ BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false); }
		for (int i = 0; i < 500; ++i) w.step();
		RVec3 p0 = w.bi().GetPosition(b);
		for (int i = 0; i < 2500; ++i) w.step();
		RVec3 p = w.bi().GetPosition(b); Vec3 v = w.bi().GetLinearVelocity(b);
		Row r; r.ks("case", c.name).kv("drift_m_s", (p - p0).Length() / 5).kv("vx", v.GetX()).kv("vy", v.GetY()).kv("z", p.GetZ()); o.add(r);
	}
}
