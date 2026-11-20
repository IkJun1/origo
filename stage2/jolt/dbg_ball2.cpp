// 공이 구르는 원인: 처음 접촉에서 옆으로 차이는가(시작 높이), 기본 감쇠(0.05/s)의 영향, 첫 스텝들의 수평 속도
#include "common.h"
int main() {
	Out o("dbg_ball2");
	for (float lift : {0.0f, 0.01f, -0.0005f}) for (float damp : {0.05f, 0.0f}) {
		World w(0.002f); add_plane(w, 0.5f);
		SphereShapeSettings ss(0.1f); ss.SetDensity(2650);
		BodyCreationSettings bcs(ss.Create().Get(), RVec3(0.07, 0.04, 0.1 + lift), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING);
		bcs.mFriction = 0.5f; bcs.mLinearDamping = damp; bcs.mAngularDamping = damp; bcs.mAllowSleeping = false;
		BodyID b = w.bi().CreateAndAddBody(bcs, EActivation::Activate);
		double vmax_early = 0;
		for (int i = 0; i < 100; ++i) { w.step(); Vec3 v = w.bi().GetLinearVelocity(b); vmax_early = std::max(vmax_early, double(std::hypot(v.GetX(), v.GetY()))); }
		for (int i = 0; i < 400; ++i) w.step();
		RVec3 p0 = w.bi().GetPosition(b);
		for (int i = 0; i < 2500; ++i) w.step();
		Row r; r.kv("lift_m", lift).kv("damping", damp).kv("vh_max_first_0.2s", vmax_early).kv("drift_m_s", (w.bi().GetPosition(b) - p0).Length() / 5); o.add(r);
	}
}
