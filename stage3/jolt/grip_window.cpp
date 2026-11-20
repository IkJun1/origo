// 3단계 측정(버리는 코드): 쥐기 상한을 무엇으로 판정할지(ENGINE_MEASUREMENTS 10.1 4다, M-13).
// 2단계 질문 11b 장면(망치돌을 쥔 오른손이 받침돌·몸돌을 친다)을 dt 0.5·1·2 ms로 돌리고, 쥐기 구속을 풀지 않은 채
// 스텝마다 구속 충격량 λ(위치 부분)를 적는다. 판정 후보: 순간 힘 λ/dt의 최댓값, 창 W(5·10·20 ms) 평균 힘 = 창 안 Σλ / W 의 최댓값.
// 후보가 dt에 덜 흔들릴수록 판정이 dt와 무관하다. 손·서보·쥐기 코드는 stage2/jolt/manip.cpp와 같다.
#include "common.h"
#include <Jolt/Physics/Body/BodyLockMulti.h>
#include <deque>

static const float KP = 3000, FMAX = 300, KR = 60, TMAX = 30, KV = 2 * std::sqrt(3000.0f * 1.0f);
struct Hand { BodyID body; Ref<SixDOFConstraint> c; float carried = 0.5f; };
static Hand make_hand(World &w, RVec3 p, Vec3 half) {
	Hand h;
	BoxShapeSettings ss(half, 0.005f); ss.SetDensity(0.5f / (8 * half.GetX() * half.GetY() * half.GetZ()));
	BodyCreationSettings b(ss.Create().Get(), p, Quat::sIdentity(), EMotionType::Dynamic, L::AGENT); b.mAllowSleeping = false; b.mLinearDamping = 0; b.mAngularDamping = 0;
	h.body = w.bi().CreateAndAddBody(b, EActivation::Activate);
	SixDOFConstraintSettings s; s.mSpace = EConstraintSpace::WorldSpace; s.mPosition1 = s.mPosition2 = p;
	for (auto ax : {SixDOFConstraintSettings::EAxis::RotationX, SixDOFConstraintSettings::EAxis::RotationY, SixDOFConstraintSettings::EAxis::RotationZ}) {
		s.mMotorSettings[ax].mSpringSettings.mMode = ESpringMode::StiffnessAndDamping; s.mMotorSettings[ax].mSpringSettings.mStiffness = KR; s.mMotorSettings[ax].mSpringSettings.mDamping = 2 * std::sqrt(KR * 0.05f);
		s.mMotorSettings[ax].SetTorqueLimit(TMAX);
	}
	h.c = static_cast<SixDOFConstraint *>(s.Create(Body::sFixedToWorld, *w.ps->GetBodyLockInterfaceNoLock().TryGetBody(h.body)));
	w.ps->AddConstraint(h.c);
	for (auto ax : {SixDOFConstraintSettings::EAxis::RotationX, SixDOFConstraintSettings::EAxis::RotationY, SixDOFConstraintSettings::EAxis::RotationZ}) h.c->SetMotorState(ax, EMotorState::Position);
	h.c->SetTargetOrientationCS(Quat::sIdentity());
	return h;
}
static void servo(World &w, Hand &h, RVec3 target, Vec3 v_target) {
	Vec3 x = Vec3(w.bi().GetCenterOfMassPosition(h.body) - target), v = w.bi().GetLinearVelocity(h.body);
	Vec3 F = -KP * x + KV * (v_target - v) + Vec3(0, 0, h.carried * 9.81f);
	float n = F.Length(); if (n > FMAX) F *= FMAX / n;
	w.bi().AddForce(h.body, F);
}
static Ref<FixedConstraint> grip(World &w, BodyID a, BodyID b) {
	FixedConstraintSettings fs; fs.mAutoDetectPoint = true;
	BodyID pair[2] = {a, b}; BodyLockMultiWrite lk(w.ps->GetBodyLockInterfaceNoLock(), pair, 2);
	Ref<FixedConstraint> c = static_cast<FixedConstraint *>(fs.Create(*lk.GetBody(0), *lk.GetBody(1))); w.ps->AddConstraint(c); return c;
}
static BodyID hull_body(World &w, const std::vector<Vec3> &pts, RVec3 pos, EMotionType mt) {
	Array<Vec3> a; for (auto &p : pts) a.push_back(p);
	ConvexHullShapeSettings ss(a, 0.001f); ss.SetDensity(2650);
	BodyCreationSettings b(ss.Create().Get(), pos, Quat::sIdentity(), mt, mt == EMotionType::Static ? L::STATIC : L::HELD); b.mFriction = 0.5f; b.mAllowSleeping = false; b.mLinearDamping = 0; b.mAngularDamping = 0;
	return w.bi().CreateAndAddBody(b, mt == EMotionType::Static ? EActivation::DontActivate : EActivation::Activate);
}

int main() {
	auto CORE = read_points("stone_core.txt"), HAM = read_points("stone_hammer.txt"), ANV = read_points("stone_anvil.txt");
	Vec3 hand_half(0.05f, 0.025f, 0.08f);
	const std::vector<double> WIN{0.005, 0.010, 0.020};
	for (std::string scen : {"anvil", "knap"}) for (auto sa : std::vector<std::pair<float, float>>{{3.0f, 0.0f}, {5.0f, 0.4f}}) for (float dt : {0.0005f, 0.001f, 0.002f}) {
		float speed = sa.first, angle = sa.second;
		World w(dt, 1, &variants()[3]); add_plane(w, 0.5f);
		RVec3 LH0(0.35, 0.15, 0.8), RH0(0.35, -0.25, 1.05);
		Hand Lh = make_hand(w, LH0, hand_half), R = make_hand(w, RH0, hand_half);
		BodyID ham = hull_body(w, HAM, RH0 + Vec3(0, 0, -0.13f), EMotionType::Dynamic), target, core;
		Ref<FixedConstraint> gR = grip(w, R.body, ham), gL;
		if (scen == "knap") { core = hull_body(w, CORE, LH0 + Vec3(0, -0.12f, -0.03f), EMotionType::Dynamic); gL = grip(w, Lh.body, core); target = core; }
		else target = hull_body(w, ANV, RVec3(0.35, -0.25, 0.12), EMotionType::Static);
		auto mass_of = [&](BodyID b) { BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), b); return 1.0f / lk.GetBody().GetMotionProperties()->GetInverseMass(); };
		Lh.carried = gL ? mass_of(core) + 0.5f : 0.5f; R.carried = mass_of(ham) + 0.5f;
		RVec3 tL = LH0, tR = RH0;
		for (int i = 0; i < int(0.5f / dt); ++i) { servo(w, Lh, tL, Vec3::sZero()); servo(w, R, tR, Vec3::sZero()); w.step(); }
		auto world_pts = [&](BodyID b, const std::vector<Vec3> &P) { std::vector<Vec3> W; RMat44 T = w.bi().GetWorldTransform(b); for (auto &p : P) W.push_back(Vec3(T * p)); return W; };
		auto tp = world_pts(target, scen == "knap" ? CORE : ANV); Vec3 tgt = tp[0]; for (auto &p : tp) if (p.GetZ() > tgt.GetZ()) tgt = p;
		auto hp = world_pts(ham, HAM); Vec3 low = hp[0]; for (auto &p : hp) if (p.GetZ() < low.GetZ()) low = p;
		Vec3 off = low - Vec3(w.bi().GetCenterOfMassPosition(R.body));
		Vec3 d(std::sin(angle), 0, -std::cos(angle));
		const float RUN = 0.35f, ACC = 0.15f, T_UP = 0.6f, t_acc = 2 * ACC / speed, T_SW = t_acc + (RUN - ACC) / speed;
		RVec3 start = RVec3(tgt - off - d * RUN), from = w.bi().GetCenterOfMassPosition(R.body);
		// 기록: 오른손 쥐기 구속의 스텝별 위치 충격량 벡터 λ와 회전 충격량
		std::vector<Vec3> lam; std::vector<Vec3> lamr; std::vector<double> ts;
		double t = 0;
		while (t < T_UP + T_SW + 0.5) {
			Vec3 vt = Vec3::sZero();
			if (t < T_UP) tR = from + (start - from) * std::min(1.0, t / (T_UP * 0.8));
			else if (t < T_UP + T_SW + 0.05 / speed) { double tau = t - T_UP, sd, sv; if (tau < t_acc) { sd = 0.5 * (speed / t_acc) * tau * tau; sv = speed / t_acc * tau; } else { sd = ACC + speed * (tau - t_acc); sv = speed; } tR = start + d * float(sd); vt = d * float(sv); }
			servo(w, Lh, tL, Vec3::sZero()); servo(w, R, tR, vt);
			w.step(); t += dt;
			lam.push_back(gR->GetTotalLambdaPosition()); lamr.push_back(gR->GetTotalLambdaRotation()); ts.push_back(t);
		}
		// 휘두르기 구간(T_UP 이후)만 본다. 준비 구간의 무게 지지는 판정 대상이 아니다
		double fpk = 0, tpk = 0; std::vector<double> wpk(WIN.size(), 0), wtpk(WIN.size(), 0);
		for (size_t i = 0; i < lam.size(); ++i) {
			if (ts[i] < T_UP) continue;
			fpk = std::max(fpk, double(lam[i].Length()) / dt); tpk = std::max(tpk, double(lamr[i].Length()) / dt);
			for (size_t k = 0; k < WIN.size(); ++k) {
				int n = std::max(1, int(std::lround(WIN[k] / dt))); if (int(i) + 1 < n) continue;
				Vec3 s = Vec3::sZero(), sr = Vec3::sZero(); for (int j = 0; j < n; ++j) { s += lam[i - j]; sr += lamr[i - j]; }
				wpk[k] = std::max(wpk[k], double(s.Length()) / (n * dt)); wtpk[k] = std::max(wtpk[k], double(sr.Length()) / (n * dt));
			}
		}
		Row r; r.ks("scenario", scen).kv("speed", speed).kv("angle", angle).kv("dt", dt).kv("peak_N", fpk).kv("peak_Nm", tpk);
		for (size_t k = 0; k < WIN.size(); ++k) { std::string tag = std::to_string(int(WIN[k] * 1000 + 0.5)) + "ms"; r.kv("win" + tag + "_N", wpk[k]).kv("win" + tag + "_Nm", wtpk[k]); }
		printf("%s\n", r.str().c_str()); fflush(stdout);
	}
}
