// P03 기준 장면(강체만, 감각 없음, 접촉 읽기 포함). MuJoCo·SAPIEN의 p03_scene.py와 같은 배치.
// 개체 = 동적 몸통(6자유도 구속: z·x회전·y회전 고정, x·y·z회전 속도 모터 800 N) + 팔 2개(회전 관절 6개, 위치 모터 150 N·m/rad·80 N·m) + 손 상자.
// 오른손은 돌 하나를 고정 구속으로 쥔다. 잠든 물체는 만든 뒤 재운다. 지형은 높이장 257x257(0.5 m).
// 인자: dt threads sim_s variant(default|tight). 접촉 읽기: (가) 패치한 GetLastContactImpulses, (나) ContactListener(뮤텍스)
#include "common.h"
#include <random>
#include <Jolt/Physics/Body/BodyLockMulti.h>

struct Listener : public ContactListener {
	std::mutex mtx; size_t n = 0; std::vector<float> buf;
	void rec(const ContactManifold &m) {
		std::lock_guard<std::mutex> lk(mtx);
		for (uint i = 0; i < m.mRelativeContactPointsOn1.size(); ++i) {
			RVec3 p = m.GetWorldSpaceContactPointOn1(i);
			buf.insert(buf.end(), {float(p.GetX()), float(p.GetY()), float(p.GetZ()), m.mWorldSpaceNormal.GetX(), m.mWorldSpaceNormal.GetY(), m.mWorldSpaceNormal.GetZ(), m.mPenetrationDepth});
			++n;
		}
	}
	void OnContactAdded(const Body &, const Body &, const ContactManifold &m, ContactSettings &) override { rec(m); }
	void OnContactPersisted(const Body &, const Body &, const ContactManifold &m, ContactSettings &) override { rec(m); }
};

static float arm_target(int k, int side, int j, double t) { return float(0.6 * std::sin(2 * M_PI * (0.5 + 0.13 * j + 0.07 * k) * t + 1.3 * j + 0.9 * side)); }

int main(int argc, char **argv) {
	float DT = argc > 1 ? float(atof(argv[1])) : 0.002f;
	int TH = argc > 2 ? atoi(argv[2]) : 1;
	double SIM = argc > 3 ? atof(argv[3]) : 3.0;
	std::string VAR = argc > 4 ? argv[4] : "default";
	bool LISTEN = argc > 5 && std::string(argv[5]) == "listener";
	Consts C = consts();
	const float MU = float(C.MU), RHO = float(C.RHO);
	Variant v; for (auto &x : variants()) if (x.name == VAR) v = x;
	double tb0 = now();
	World w(DT, TH, &v, 10240);
	Listener lis; if (LISTEN) w.ps->SetContactListener(&lis);
	// 지형: 높이장 로컬 z = -세계 y 이므로 행 순서를 뒤집어 넣는다
	auto tr = read_rows("terrain.txt"); int N = int(tr[0][0]); float half = float(tr[0][1]), cell = 2 * half / (N - 1);
	std::vector<float> h(N * N); for (int j = 0; j < N; ++j) for (int i = 0; i < N; ++i) h[j * N + i] = float(tr[1 + (N - 1 - j)][i]);
	add_heightfield(w, h, N, cell, MU);
	// 잠든 물체
	std::vector<BodyID> sleepers;
	for (auto &r : read_rows("p03_sleeping.txt")) sleepers.push_back(add_box(w, Vec3(float(r[0]), float(r[1]), float(r[2])), RVec3(r[3], r[4], r[5]), RHO, MU, EMotionType::Dynamic, &v));
	// 깨어 있는 물체
	std::vector<BodyID> awake; int idx = 0;
	for (auto &r : read_rows("p03_awake.txt")) {
		int kind = int(r[0]); RVec3 p(r[2], r[3], r[4]);
		ObjectLayer layer = idx < 8 ? L::HELD : L::MOVING;
		BodyCreationSettings bcs;
		if (kind == 0) { int n = int(r[1]); Array<Vec3> pts; for (int i = 0; i < n; ++i) pts.push_back(Vec3(float(r[5 + 3 * i]), float(r[6 + 3 * i]), float(r[7 + 3 * i]))); ConvexHullShapeSettings ss(pts, 0.001f); ss.SetDensity(RHO); bcs = BodyCreationSettings(ss.Create().Get(), p, Quat::sIdentity(), EMotionType::Dynamic, layer); }
		else if (kind == 1) { Vec3 hh{float(r[5]), float(r[6]), float(r[7])}; BoxShapeSettings ss(hh, convex_radius(&v, hh)); ss.SetDensity(RHO); bcs = BodyCreationSettings(ss.Create().Get(), p, Quat::sIdentity(), EMotionType::Dynamic, layer); }
		else { CapsuleShapeSettings ss{float(r[6]), float(r[5])}; ss.SetDensity(600); bcs = BodyCreationSettings(ss.Create().Get(), p, Quat::sRotation(Vec3::sAxisZ(), 0.5f * JPH_PI), EMotionType::Dynamic, layer); }
		bcs.mFriction = MU; bcs.mAllowSleeping = false;
		awake.push_back(w.bi().CreateAndAddBody(bcs, EActivation::Activate)); ++idx;
	}
	// 개체
	const Vec3 AX[6] = {Vec3::sAxisX(), Vec3::sAxisY(), Vec3::sAxisZ(), Vec3::sAxisY(), Vec3::sAxisX(), Vec3::sAxisY()};
	struct Agent { BodyID torso; Ref<SixDOFConstraint> base; std::vector<Ref<HingeConstraint>> joints; BodyID hand[2]; };
	std::vector<Agent> agents;
	auto make_body = [&](const Shape *sh, RVec3 pos, Quat q, float mass, float inertia = 0.0f) {
		BodyCreationSettings b(sh, pos, q, EMotionType::Dynamic, L::AGENT); b.mFriction = MU; b.mAllowSleeping = false;
		b.mOverrideMassProperties = EOverrideMassProperties::CalculateInertia; b.mMassPropertiesOverride.mMass = mass;
		if (inertia > 0) { b.mOverrideMassProperties = EOverrideMassProperties::MassAndInertiaProvided; b.mMassPropertiesOverride.mInertia = Mat44::sScale(inertia); b.mMassPropertiesOverride.mInertia.SetColumn4(3, Vec4(0, 0, 0, 1)); }   // 작은 링크: SAPIEN과 같은 0.001 kg·m² (첫 판은 3e-5라 팔이 목표각을 따라가지 못했다)
		return w.bi().CreateAndAddBody(b, EActivation::Activate);
	};
	auto agents_xy = read_rows("agents.txt");
	Ref<Shape> torso_sh = CapsuleShapeSettings(0.5f, 0.18f).Create().Get(), small_sh = SphereShapeSettings(0.02f).Create().Get();
	Ref<Shape> upper_sh = CapsuleShapeSettings(0.15f, 0.04f).Create().Get(), fore_sh = CapsuleShapeSettings(0.135f, 0.035f).Create().Get();
	Ref<Shape> hand_sh = BoxShapeSettings(Vec3(0.05f, 0.025f, 0.08f), 0.005f).Create().Get();
	Quat up = Quat::sRotation(Vec3::sAxisX(), 0.5f * JPH_PI);     // Jolt 캡슐은 Y축 -> Z축
	for (auto &xy : agents_xy) {
		Agent a; RVec3 base(xy[0], xy[1], 0);
		a.torso = make_body(torso_sh, base + Vec3(0, 0, 0.9f), up, 60.0f);
		SixDOFConstraintSettings s6; s6.mSpace = EConstraintSpace::WorldSpace; s6.mPosition1 = s6.mPosition2 = base + Vec3(0, 0, 0.9f);
		s6.MakeFixedAxis(SixDOFConstraintSettings::EAxis::TranslationZ); s6.MakeFixedAxis(SixDOFConstraintSettings::EAxis::RotationX); s6.MakeFixedAxis(SixDOFConstraintSettings::EAxis::RotationY);
		for (auto ax : {SixDOFConstraintSettings::EAxis::TranslationX, SixDOFConstraintSettings::EAxis::TranslationY}) { s6.mMotorSettings[ax].SetForceLimit(800.0f); }
		s6.mMotorSettings[SixDOFConstraintSettings::EAxis::RotationZ].SetTorqueLimit(800.0f);
		a.base = static_cast<SixDOFConstraint *>(s6.Create(Body::sFixedToWorld, *w.ps->GetBodyLockInterfaceNoLock().TryGetBody(a.torso)));
		w.ps->AddConstraint(a.base);
		for (auto ax : {SixDOFConstraintSettings::EAxis::TranslationX, SixDOFConstraintSettings::EAxis::TranslationY, SixDOFConstraintSettings::EAxis::RotationZ}) a.base->SetMotorState(ax, EMotorState::Velocity);
		for (int si = 0; si < 2; ++si) {
			float side = si == 0 ? -1.0f : 1.0f;
			RVec3 sh = base + Vec3(0, 0.22f * side, 1.35f), el = sh - Vec3(0, 0, 0.30f), wr = el - Vec3(0, 0, 0.27f);
			BodyID l0 = make_body(small_sh, sh, Quat::sIdentity(), 0.2f, 0.001f), l1 = make_body(small_sh, sh, Quat::sIdentity(), 0.2f, 0.001f);
			BodyID l2 = make_body(upper_sh, sh - Vec3(0, 0, 0.15f), up, 2.0f), l3 = make_body(fore_sh, el - Vec3(0, 0, 0.135f), up, 1.5f);
			BodyID l4 = make_body(small_sh, wr, Quat::sIdentity(), 0.2f, 0.001f), l5 = make_body(hand_sh, wr - Vec3(0, 0, 0.04f), Quat::sIdentity(), 0.5f);
			BodyID chain[7] = {a.torso, l0, l1, l2, l3, l4, l5};
			RVec3 jp[6] = {sh, sh, sh, el, wr, wr};
			for (int j = 0; j < 6; ++j) {
				HingeConstraintSettings hs; hs.mSpace = EConstraintSpace::WorldSpace; hs.mPoint1 = hs.mPoint2 = jp[j];
				hs.mHingeAxis1 = hs.mHingeAxis2 = AX[j]; hs.mNormalAxis1 = hs.mNormalAxis2 = AX[j].GetNormalizedPerpendicular();
				hs.mMotorSettings.mSpringSettings.mMode = ESpringMode::StiffnessAndDamping; hs.mMotorSettings.mSpringSettings.mStiffness = 150.0f; hs.mMotorSettings.mSpringSettings.mDamping = 10.0f;
				hs.mMotorSettings.SetTorqueLimit(80.0f);
				BodyLockMultiWrite lk(w.ps->GetBodyLockInterfaceNoLock(), &chain[j], 2);
				Ref<HingeConstraint> c = static_cast<HingeConstraint *>(hs.Create(*lk.GetBody(0), *lk.GetBody(1)));
				w.ps->AddConstraint(c); c->SetMotorState(EMotorState::Position); a.joints.push_back(c);
			}
			a.hand[si] = l5;
		}
		agents.push_back(a);
	}
	// 오른손이 돌 k를 쥔다
	for (size_t k = 0; k < agents.size(); ++k) {
		FixedConstraintSettings fs; fs.mAutoDetectPoint = true;
		BodyID pair[2] = {agents[k].hand[1], awake[k]};
		BodyLockMultiWrite lk(w.ps->GetBodyLockInterfaceNoLock(), pair, 2);
		w.ps->AddConstraint(fs.Create(*lk.GetBody(0), *lk.GetBody(1)));
	}
	w.ps->OptimizeBroadPhase();
	for (auto b : sleepers) w.bi().DeactivateBody(b);
	double t_build = now() - tb0;
	std::mt19937 rng(0);
	auto control = [&](double t) {
		for (size_t k = 0; k < agents.size(); ++k) {
			double a = 0.3 * t + 2 * M_PI * k / 8;
			agents[k].base->SetTargetVelocityCS(Vec3(float(-0.5 * std::sin(a)), float(0.5 * std::cos(a)), 0));
			agents[k].base->SetTargetAngularVelocityCS(Vec3(0, 0, float(0.2 * std::sin(0.5 * t + k))));
			for (int si = 0; si < 2; ++si) for (int j = 0; j < 6; ++j) agents[k].joints[si * 6 + j]->SetTargetAngle(arm_target(int(k), si == 0 ? -1 : 1, j, t));
		}
	};
	Array<ContactConstraintManager::LastContactImpulse> li; std::vector<float> arr;
	double t = 0;
	for (int i = 0; i < int(1.0 / DT); ++i) { control(t); lis.buf.clear(); w.step(); t += DT; }
	double tstep = 0, tread = 0; size_t ncon = 0, nsteps = 0;
	// 동작 확인: 몸통 수평 속도(목표 0.5 m/s), 쥔 돌과 손의 거리 변화, 팔 관절 목표각 오차
	std::vector<double> d0; for (size_t k = 0; k < agents.size(); ++k) d0.push_back((w.bi().GetCenterOfMassPosition(awake[k]) - w.bi().GetCenterOfMassPosition(agents[k].hand[1])).Length());
	double held_dev = 0, speed_sum = 0, angle_err = 0; size_t speed_n = 0;
	int kick_every = int(0.25 / DT);
	for (int i = 0; i < int(SIM / DT); ++i) {
		control(t);
		if (i % kick_every == 0) for (int q = 0; q < 10; ++q) { size_t j = 8 + rng() % (awake.size() - 8); w.bi().AddLinearVelocity(awake[j], Vec3(float(rng() % 2001) / 1000 - 1, float(rng() % 2001) / 1000 - 1, 1.0f)); }
		lis.buf.clear(); lis.n = 0;
		double t0 = now(); w.step(); double t1 = now();
		// 접촉 읽기(가): 패치 함수로 충격량까지 세계 좌표 배열로
		w.ps->GetContactManager().GetLastContactImpulses(li); arr.clear();
		for (auto &c : li) {
			RMat44 T1 = w.bi().GetCenterOfMassTransform(c.mBodyA), T2 = w.bi().GetCenterOfMassTransform(c.mBodyB);
			Vec3 n = T2.Multiply3x3(Vec3(c.mNormalInB)).Normalized();
			for (uint k = 0; k < c.mNumPoints; ++k) { RVec3 p = T1 * Vec3(c.mPosition1[k]); arr.insert(arr.end(), {float(p.GetX()), float(p.GetY()), float(p.GetZ()), n.GetX(), n.GetY(), n.GetZ(), c.mNonPenetrationLambda[k]}); }
		}
		double t2 = now();
		tstep += t1 - t0; tread += t2 - t1; ncon += arr.size() / 7; ++nsteps; t += DT;
		for (size_t k = 0; k < agents.size(); ++k) {
			held_dev = std::max(held_dev, std::fabs((w.bi().GetCenterOfMassPosition(awake[k]) - w.bi().GetCenterOfMassPosition(agents[k].hand[1])).Length() - d0[k]));
			Vec3 tv = w.bi().GetLinearVelocity(agents[k].torso); speed_sum += std::hypot(tv.GetX(), tv.GetY()); ++speed_n;
			for (int j = 0; j < 12; ++j) angle_err = std::max(angle_err, double(std::fabs(agents[k].joints[j]->GetCurrentAngle() - agents[k].joints[j]->GetTargetAngle())));
		}
	}
	int asleep = 0; for (auto b : sleepers) asleep += !w.bi().IsActive(b);
	int below = 0; for (auto b : awake) below += w.bi().GetPosition(b).GetZ() < -0.6;   // 지형 최저점보다 아래
	bool nan = false; for (auto b : awake) nan |= std::isnan(w.bi().GetPosition(b).GetX());
	Out o("p03_" + std::to_string(DT).substr(0, 5) + "_" + std::to_string(TH) + "_" + VAR + (LISTEN ? "_listener" : ""));
	Row r; r.kv("dt", DT).kv("threads", TH).ks("variant", VAR).kb("listener", LISTEN).kv("sim_s", SIM).kv("build_s", t_build).kv("ms_step", tstep / nsteps * 1e3)
		.kv("ms_contact_read", tread / nsteps * 1e3).kv("rtf_physics_only", SIM / tstep).kv("rtf_physics_plus_read", SIM / (tstep + tread))
		.kv("contact_points_mean", double(ncon) / nsteps).kv("sleepers_asleep", asleep).kv("awake_below_terrain", below).kv("torso_speed_mean", speed_sum / speed_n).kv("held_stone_dev_mm", held_dev * 1e3).kv("arm_angle_err_max_rad", angle_err).kb("nan", nan).kb("ok", SIM / (tstep + tread) >= 4.0 && !nan);
	o.add(r);
	return 0;
}
