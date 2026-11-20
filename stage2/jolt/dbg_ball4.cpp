// 상자 바닥의 convex radius(0 / 0.05 기본) 와 삼각형 메시 바닥, 높이장 dt별
#include "common.h"
#include <Jolt/Physics/Collision/Shape/MeshShape.h>
int main() {
	Out o("dbg_ball4");
	for (int g = 0; g < 3; ++g) for (float R : {0.1f, 0.5f}) for (float dt : {0.002f, 0.0005f}) {
		World w(dt);
		BodyCreationSettings gb;
		if (g == 0) { BoxShapeSettings s(Vec3(50, 50, 0.5f), 0.0f); gb = BodyCreationSettings(s.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		if (g == 1) { BoxShapeSettings s(Vec3(50, 50, 0.5f), 0.05f); gb = BodyCreationSettings(s.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		if (g == 2) { TriangleList tl; tl.push_back(Triangle(Float3(-50, -50, 0), Float3(50, -50, 0), Float3(50, 50, 0))); tl.push_back(Triangle(Float3(-50, -50, 0), Float3(50, 50, 0), Float3(-50, 50, 0)));
			MeshShapeSettings s(tl); gb = BodyCreationSettings(s.Create().Get(), RVec3::sZero(), Quat::sIdentity(), EMotionType::Static, L::STATIC); }
		gb.mFriction = 0.5f; w.bi().CreateAndAddBody(gb, EActivation::DontActivate);
		SphereShapeSettings ss(R); ss.SetDensity(2650);
		BodyCreationSettings bcs(ss.Create().Get(), RVec3(0.07, 0.04, R), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING);
		bcs.mFriction = 0.5f; bcs.mAllowSleeping = false; bcs.mLinearDamping = 0; bcs.mAngularDamping = 0;
		BodyID b = w.bi().CreateAndAddBody(bcs, EActivation::Activate);
		for (int i = 0; i < int(1.0f / dt); ++i) w.step();
		RVec3 p0 = w.bi().GetPosition(b);
		for (int i = 0; i < int(5.0f / dt); ++i) w.step();
		const char *names[] = {"box_cr0", "box_cr0.05", "mesh_2tri"};
		Row r; r.ks("ground", names[g]).kv("R", R).kv("dt", dt).kv("drift_m_s", (w.bi().GetPosition(b) - p0).Length() / 5); o.add(r);
	}
}
