// K1 보충: 0.2 m/s로 굴린 공의 속도가 평평한 바닥에서 늘어나는가(J-1이 구르는 공에도 에너지를 더하는가). 감쇠 0, 잠들기 끔.
// 바닥: PlaneShape(기준), 큰 상자, 높이장(평평). 공 반지름 0.05·0.1 m. 30초 뒤 속도.
#include "common.h"
#include <Jolt/Physics/Collision/Shape/PlaneShape.h>
int main() {
	Out o("k1b_rolling_energy");
	for (int g = 0; g < 3; ++g) for (float R : {0.05f, 0.1f}) {
		World w(0.002f, 1, &variants()[1]);
		if (g == 0) { PlaneShapeSettings s(Plane(Vec3(0, 0, 1), 0.0f), nullptr, 200.0f); BodyCreationSettings b(s.Create().Get(), RVec3::sZero(), Quat::sIdentity(), EMotionType::Static, L::STATIC); b.mFriction = 0.5f; w.bi().CreateAndAddBody(b, EActivation::DontActivate); }
		if (g == 1) add_plane(w, 0.5f, 200.0f);
		if (g == 2) { std::vector<float> h(257 * 257, 0.0f); add_heightfield(w, h, 257, 0.5f, 0.5f); }
		SphereShapeSettings ss(R); ss.SetDensity(2650);
		BodyCreationSettings bcs(ss.Create().Get(), RVec3(-50, 0.03, R), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING);
		bcs.mFriction = 0.5f; bcs.mAllowSleeping = false; bcs.mLinearDamping = 0; bcs.mAngularDamping = 0;
		BodyID b = w.bi().CreateAndAddBody(bcs, EActivation::Activate);
		for (int i = 0; i < 250; ++i) w.step();
		w.bi().SetLinearAndAngularVelocity(b, Vec3(0.2f, 0, 0), Vec3(0, 0.2f / R, 0));   // 미끄러짐 없이 구름
		double E0 = 0; { Vec3 v = w.bi().GetLinearVelocity(b); E0 = v.LengthSq(); }
		for (int i = 0; i < 15000; ++i) w.step();
		Vec3 v = w.bi().GetLinearVelocity(b); RVec3 p = w.bi().GetPosition(b);
		const char *nm[] = {"PlaneShape", "box_ground", "heightfield_flat"};
		Row r; r.ks("ground", nm[g]).kv("R", R).kv("v0", 0.2).kv("v_after_30s", v.Length()).kv("z_dev_mm", (p.GetZ() - R) * 1e3).kv("lateral_y_mm", (p.GetY() - 0.03) * 1e3); o.add(r);
	}
}
