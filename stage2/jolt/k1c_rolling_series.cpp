// K1 보충 2: PlaneShape 위 구르는 공의 속도 시계열. 설정(default/tight), 처음 속도(0.05/0.2/1.0), 마찰(0.5/1.0), 미끄러짐 없이/미끄러지며 시작
#include "common.h"
#include <Jolt/Physics/Collision/Shape/PlaneShape.h>
int main() {
	Out o("k1c_rolling_series");
	for (int vi : {0, 1, 3}) for (float v0 : {0.05f, 0.2f, 1.0f}) for (float mu : {0.5f, 1.0f}) for (int roll : {1, 0}) {
		World w(0.002f, 1, &variants()[vi]);
		PlaneShapeSettings s(Plane(Vec3(0, 0, 1), 0.0f), nullptr, 500.0f); BodyCreationSettings g(s.Create().Get(), RVec3::sZero(), Quat::sIdentity(), EMotionType::Static, L::STATIC); g.mFriction = mu; w.bi().CreateAndAddBody(g, EActivation::DontActivate);
		SphereShapeSettings ss(0.1f); ss.SetDensity(2650);
		BodyCreationSettings bcs(ss.Create().Get(), RVec3(-200, 0, 0.1), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); bcs.mFriction = mu; bcs.mAllowSleeping = false; bcs.mLinearDamping = 0; bcs.mAngularDamping = 0;
		BodyID b = w.bi().CreateAndAddBody(bcs, EActivation::Activate);
		for (int i = 0; i < 250; ++i) w.step();
		w.bi().SetLinearAndAngularVelocity(b, Vec3(v0, 0, 0), Vec3(0, roll ? v0 / 0.1f : 0.0f, 0));
		Row r; r.ks("variant", variants()[vi].name).kv("v0", v0).kv("mu", mu).kb("rolling_start", roll);
		int marks[] = {500, 2500, 5000, 10000, 15000}; int k = 0;
		for (int i = 1; i <= 15000; ++i) { w.step(); if (i == marks[k]) { r.kv("v_t" + std::to_string(i * 2 / 1000) + "s", w.bi().GetLinearVelocity(b).Length()); ++k; if (k == 5) break; } }
		r.kv("w_end", w.bi().GetAngularVelocity(b).Length()); o.add(r);
	}
}
