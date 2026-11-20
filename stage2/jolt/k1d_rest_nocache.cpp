// 바닥 모양이 원인인가: 큰 상자(50 m), 작은 상자(1 m), PlaneShape, 얇은 상자(두께 1 cm)
#include "common.h"
#include <Jolt/Physics/Collision/Shape/PlaneShape.h>
int main() {
	Out o("dbg_ball3_nocache");
	for (int g = 0; g < 4; ++g) for (float R : {0.1f, 0.5f}) {
		World w(0.002f, 1, &variants()[3]);
		BodyCreationSettings gb;
		if (g == 0) { BoxShapeSettings s(Vec3(50, 50, 0.5f), 0.0f); gb = BodyCreationSettings(s.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		if (g == 1) { BoxShapeSettings s(Vec3(1, 1, 0.5f), 0.0f); gb = BodyCreationSettings(s.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		if (g == 2) { PlaneShapeSettings s(Plane(Vec3(0, 0, 1), 0.0f), nullptr, 50.0f); gb = BodyCreationSettings(s.Create().Get(), RVec3::sZero(), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		if (g == 3) { BoxShapeSettings s(Vec3(50, 50, 0.005f), 0.0f); gb = BodyCreationSettings(s.Create().Get(), RVec3(0, 0, -0.005), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		gb.mFriction = 0.5f; w.bi().CreateAndAddBody(gb, EActivation::DontActivate);
		SphereShapeSettings ss(R); ss.SetDensity(2650);
		BodyCreationSettings bcs(ss.Create().Get(), RVec3(0.07, 0.04, R), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING);
		bcs.mFriction = 0.5f; bcs.mAllowSleeping = false; bcs.mLinearDamping = 0; bcs.mAngularDamping = 0;
		BodyID b = w.bi().CreateAndAddBody(bcs, EActivation::Activate);
		for (int i = 0; i < 500; ++i) w.step();
		RVec3 p0 = w.bi().GetPosition(b);
		for (int i = 0; i < 2500; ++i) w.step();
		const char *names[] = {"box_50m", "box_1m", "PlaneShape", "box_50m_thin"};
		Row r; r.ks("ground", names[g]).kv("R", R).kv("drift_m_s", (w.bi().GetPosition(b) - p0).Length() / 5).kv("w", w.bi().GetAngularVelocity(b).Length()); o.add(r);
	}
}
