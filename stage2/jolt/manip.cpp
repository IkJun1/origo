// 질문 11(쥐고 치기), 12(누르며 움직이기 100회), 13(끈 + 감기 결합), 17(마찰 -> 열). 1.2절·1.4절 기준. MuJoCo·SAPIEN 쪽과 같은 장면.
// 손: 동적 상자(0.5 kg). 위치는 명시적 PD 힘 F = KP(x_목표 - x) + KV(v_목표 - v) + 무게 보상, 크기 300 N 상한(AddForce, MuJoCo 구동기와 같은 꼴).
// 첫 판은 Jolt 속도 모터를 썼는데, 속도 모터는 용수철이 아니라 상한(300 N)까지 미는 구속이라 누르기(질문 12)에서 310 N이 나왔다.
// 회전은 6자유도 구속의 위치 모터(60 N·m/rad, 30 N·m)로 둔다.
// 쥐기: 고정 구속. 힘은 GetTotalLambdaPosition()/dt, 토크는 GetTotalLambdaRotation()/dt. 상한을 넘으면 SetEnabled(false).
#include "common.h"
#include <Jolt/Physics/Body/BodyLockMulti.h>
#include <Jolt/Physics/Collision/GroupFilterTable.h>
#include <map>

static const float KP = 3000, FMAX = 300, KR = 60, TMAX = 30, KV = 2 * std::sqrt(3000.0f * 1.0f);

struct Hand {
	BodyID body; Ref<SixDOFConstraint> c; RVec3 home; float carried = 0.5f;   // 무게 보상할 질량(손 + 쥔 물체)
};
static Hand make_hand(World &w, RVec3 p, Vec3 half) {
	Hand h; h.home = p;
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
static BodyID hull_body(World &w, const std::vector<Vec3> &pts, RVec3 pos, EMotionType mt, ObjectLayer layer) {
	Array<Vec3> a; for (auto &p : pts) a.push_back(p);
	ConvexHullShapeSettings ss(a, 0.001f); ss.SetDensity(2650);
	BodyCreationSettings b(ss.Create().Get(), pos, Quat::sIdentity(), mt, mt == EMotionType::Static ? L::STATIC : layer); b.mFriction = 0.5f; b.mAllowSleeping = false; b.mLinearDamping = 0; b.mAngularDamping = 0;
	return w.bi().CreateAndAddBody(b, mt == EMotionType::Static ? EActivation::DontActivate : EActivation::Activate);
}
// 이번 스텝에 두 몸체 사이에 적용된 법선 충격량 합과 평균 접촉점·관통(패치)
struct PairHit { double J = 0; RVec3 p = RVec3::sZero(); int n = 0; double pen = 0; Vec3 nrm = Vec3::sZero(); Vec3 jt = Vec3::sZero(); };
static PairHit pair_impulse(World &w, BodyID a, BodyID b) {
	PairHit r; Array<ContactConstraintManager::LastContactImpulse> li; w.ps->GetContactManager().GetLastContactImpulses(li);
	for (auto &c : li) {
		if (!((c.mBodyA == a && c.mBodyB == b) || (c.mBodyA == b && c.mBodyB == a))) continue;
		RMat44 T1 = w.bi().GetCenterOfMassTransform(c.mBodyA), T2 = w.bi().GetCenterOfMassTransform(c.mBodyB);
		Vec3 n = T2.Multiply3x3(Vec3(c.mNormalInB)).Normalized(); Vec3 t1 = n.GetNormalizedPerpendicular(), t2 = n.Cross(t1);
		r.jt += c.mFrictionLambda[0] * t1 + c.mFrictionLambda[1] * t2; r.nrm = n;
		for (uint k = 0; k < c.mNumPoints; ++k) {
			RVec3 p1 = T1 * Vec3(c.mPosition1[k]), p2 = T2 * Vec3(c.mPosition2[k]);
			r.J += c.mNonPenetrationLambda[k]; r.p += p1; r.n++; r.pen = std::max(r.pen, double((p1 - p2).Dot(n)));
		}
	}
	if (r.n) r.p /= double(r.n);
	return r;
}

int main(int argc, char **argv) {
	std::string only = argc > 1 ? argv[1] : "";
	// ---------------- 질문 11 ----------------
	if (only.empty() || only == "11") {
		Out o("q11_strike");
		auto CORE = read_points("stone_core.txt"), HAM = read_points("stone_hammer.txt"), ANV = read_points("stone_anvil.txt");
		Vec3 hand_half(0.05f, 0.025f, 0.08f);
		for (float dt : {0.001f, 0.002f}) for (std::string scen : {"knap", "anvil"}) for (float lim : {2000.0f, 100.0f}) for (auto sa : std::vector<std::pair<float, float>>{{3.0f, 0.0f}, {5.0f, 0.4f}}) {
			float speed = sa.first, angle = sa.second;
			World w(dt, 1, &variants()[1]); add_plane(w, 0.5f);
			RVec3 LH0(0.35, 0.15, 0.8), RH0(0.35, -0.25, 1.05);
			Hand L = make_hand(w, LH0, hand_half), R = make_hand(w, RH0, hand_half);
			BodyID core, ham = hull_body(w, HAM, RH0 + Vec3(0, 0, -0.08f - 0.05f), EMotionType::Dynamic, L::HELD), target;
			Ref<FixedConstraint> gL, gR = grip(w, R.body, ham);
			if (scen == "knap") { core = hull_body(w, CORE, LH0 + Vec3(0, -0.12f, -0.03f), EMotionType::Dynamic, L::HELD); gL = grip(w, L.body, core); target = core; }
			else target = hull_body(w, ANV, RVec3(0.35, -0.25, 0.12), EMotionType::Static, L::STATIC);
			std::map<std::string, std::pair<Ref<FixedConstraint>, BodyID>> grips{{"R", {gR, ham}}}; if (gL) grips["L"] = {gL, core};
			std::map<std::string, Hand *> hands{{"L", &L}, {"R", &R}};
			std::map<std::string, double> fpk, tpk, rel_t, drift; std::map<std::string, Vec3> rel0;
			auto mass_of = [&](BodyID b) { BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), b); return 1.0f / lk.GetBody().GetMotionProperties()->GetInverseMass(); };
			float mL = gL ? mass_of(core) + 0.5f : 0.5f, mR = mass_of(ham) + 0.5f;
			L.carried = mL; R.carried = mR;
			RVec3 tL = LH0, tR = RH0;
			for (int i = 0; i < int(0.5f / dt); ++i) { servo(w, L, tL, Vec3::sZero()); servo(w, R, tR, Vec3::sZero()); w.step(); }
			(void)mL; (void)mR;
			// 목표점: 대상의 가장 높은 꼭짓점. 망치의 가장 낮은 점과 손의 차이
			auto world_pts = [&](BodyID b, const std::vector<Vec3> &P) { std::vector<Vec3> W; RMat44 T = w.bi().GetWorldTransform(b); for (auto &p : P) W.push_back(Vec3(T * p)); return W; };
			auto tp = world_pts(target, scen == "knap" ? CORE : ANV); Vec3 tgt = tp[0]; for (auto &p : tp) if (p.GetZ() > tgt.GetZ()) tgt = p;
			auto hp = world_pts(ham, HAM); Vec3 low = hp[0]; for (auto &p : hp) if (p.GetZ() < low.GetZ()) low = p;
			Vec3 off = low - Vec3(w.bi().GetCenterOfMassPosition(R.body));
			Vec3 d(std::sin(angle), 0, -std::cos(angle));
			const float RUN = 0.35f, ACC = 0.15f, T_UP = 0.6f, t_acc = 2 * ACC / speed, T_SW = t_acc + (RUN - ACC) / speed;
			RVec3 start = RVec3(tgt - off - d * RUN), from = w.bi().GetCenterOfMassPosition(R.body);
			double t = 0, hit_t = -1, v_hit = 0, maxpen = 0; RVec3 hit_p; std::map<std::string, std::string> released;
			Vec3 vprev;
			while (t < T_UP + T_SW + 0.5) {
				Vec3 vt = Vec3::sZero();
				if (t < T_UP) tR = from + (start - from) * std::min(1.0, t / (T_UP * 0.8));
				else if (t < T_UP + T_SW + 0.05 / speed) { double tau = t - T_UP, sd, sv; if (tau < t_acc) { sd = 0.5 * (speed / t_acc) * tau * tau; sv = speed / t_acc * tau; } else { sd = ACC + speed * (tau - t_acc); sv = speed; } tR = start + d * float(sd); vt = d * float(sv); }
				servo(w, L, tL, Vec3::sZero()); servo(w, R, tR, vt);
				vprev = w.bi().GetLinearVelocity(ham);
				w.step(); t += dt;
				if (std::fabs(t - T_UP) < dt / 2) for (auto &g : grips) rel0[g.first] = Vec3(w.bi().GetCenterOfMassPosition(g.second.second) - w.bi().GetCenterOfMassPosition(hands[g.first]->body));
				if (t > T_UP && hit_t < 0) for (auto &g : grips) if (rel0.count(g.first) && !released.count(g.first))
					drift[g.first] = std::max(drift[g.first], double((Vec3(w.bi().GetCenterOfMassPosition(g.second.second) - w.bi().GetCenterOfMassPosition(hands[g.first]->body)) - rel0[g.first]).Length()));
				PairHit ph = pair_impulse(w, ham, target);
				if (ph.n) { maxpen = std::max(maxpen, ph.pen); if (hit_t < 0 && ph.J > 0) { hit_t = t; hit_p = ph.p; v_hit = vprev.Length(); } }
				for (auto &g : grips) {
					if (released.count(g.first)) continue;
					double F = g.second.first->GetTotalLambdaPosition().Length() / dt, T = g.second.first->GetTotalLambdaRotation().Length() / dt;
					fpk[g.first] = std::max(fpk[g.first], F); tpk[g.first] = std::max(tpk[g.first], T);
					if (F > lim || T > TMAX) { g.second.first->SetEnabled(false); released[g.first] = std::to_string(t); hands[g.first]->carried = 0.5f; }
				}
			}
			double err = hit_t >= 0 ? (Vec3(hit_p) - tgt).Length() : -1;
			bool rel_ok = true; for (auto &g : grips) rel_ok &= (released.count(g.first) > 0) == (fpk[g.first] > lim || tpk[g.first] > TMAX);
			double dmax = 0; for (auto &x : drift) dmax = std::max(dmax, x.second);
			Row r; r.ks("scenario", scen).kv("dt", dt).kv("speed", speed).kv("angle", angle).kv("grip_limit", lim).kb("hit", hit_t >= 0).kv("hit_err_mm", err * 1e3).kv("v_hit", v_hit).kv("v_err", v_hit / speed - 1)
				.kv("grip_peak_R_N", fpk["R"]).kv("grip_peak_L_N", fpk["L"]).kv("torque_peak_R_Nm", tpk["R"]).kv("torque_peak_L_Nm", tpk["L"]).kb("released_R", released.count("R")).kb("released_L", released.count("L"))
				.kv("drift_before_hit_mm", dmax * 1e3).kv("max_pen_mm", maxpen * 1e3)
				.kb("ok", hit_t >= 0 && err <= 0.010 && std::fabs(v_hit / speed - 1) <= 0.10 && dmax <= 1e-3 && maxpen <= 0.0125 && rel_ok); o.add(r);
		}
	}
	// ---------------- 질문 12 ----------------
	if (only.empty() || only == "12") {
		Out o("q12_press");
		const Vec3 GS(0.04f, 0.03f, 0.02f), SLAB(0.25f, 0.15f, 0.03f); const RVec3 SLAB_POS(0.35, 0, 0.06);
		const float PRESS_F = 20, STROKE = 0.10f, STROKE_V = 0.2f; const int NS = 100;
		for (auto &v : std::vector<Variant>{variants()[0], variants()[1]}) for (float dt : {0.002f, 0.001f}) {
			World w(dt, 1, &v);
			BodyID slab = add_box(w, SLAB, SLAB_POS, 2650, 0.5f, EMotionType::Static, &v);
			float top = float(SLAB_POS.GetZ()) + SLAB.GetZ();
			RVec3 H0(SLAB_POS.GetX(), 0, top + 2 * GS.GetZ() + 0.08f + 0.005f);
			Hand h = make_hand(w, H0, Vec3(0.05f, 0.025f, 0.08f));
			BodyID g = add_box(w, GS, H0 - Vec3(0, 0, 0.08f + GS.GetZ() + 0.001f), 2650, 0.5f, EMotionType::Dynamic, &v, Quat::sIdentity(), 0, L::HELD);
			{ BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), g); lk.GetBody().SetAllowSleeping(false); }
			grip(w, h.body, g);
			{ BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), g); h.carried = 0.5f + 1.0f / lk.GetBody().GetMotionProperties()->GetInverseMass(); }
			BodyLockRead *dummy = nullptr; (void)dummy;
			float mg; { BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), g); mg = (0.5f + 1.0f / lk.GetBody().GetMotionProperties()->GetInverseMass()) * 9.81f; }
			double zc = H0.GetZ() - 0.004;
			double t = 0, slide = 0; std::vector<double> Fn, Fs; double T = NS * 2 * STROKE / STROKE_V;
			double t0 = now();
			while (t < T + 0.5) {
				double x = SLAB_POS.GetX(), vx = 0;
				if (t >= 0.5) { double Tp = 2 * STROKE / STROKE_V, ph = std::fmod(t - 0.5, Tp) / Tp; x = SLAB_POS.GetX() + (ph < 0.5 ? STROKE * 2 * ph - STROKE / 2 : STROKE / 2 - STROKE * (2 * ph - 1)); vx = ph < 0.5 ? STROKE_V : -STROKE_V; }
				// 서보 목표를 접촉면보다 (F + 무게)/KP 아래에 둔다(MuJoCo·SAPIEN과 같은 규칙)
				servo(w, h, RVec3(x, 0, zc - PRESS_F / KP), Vec3(float(vx), 0, 0));
				w.step(); t += dt;
				PairHit ph = pair_impulse(w, g, slab); double f = ph.J / dt;
				if (t >= 0.3 && t < 0.5) Fs.push_back(f);
				if (t >= 0.5) { Fn.push_back(f); Vec3 vv = w.bi().GetLinearVelocity(g); slide += std::hypot(vv.GetX(), vv.GetY()) * dt; }
			}
			double wall = now() - t0, mean = 0, sd = 0, fs = 0; int nc = 0;
			for (double f : Fn) { mean += f; nc += f <= 0; } mean /= Fn.size(); for (double f : Fn) sd += (f - mean) * (f - mean); sd = std::sqrt(sd / Fn.size()); for (double f : Fs) fs += f; fs /= Fs.size();
			double slide_err = slide / (NS * 2 * STROKE) - 1;
			Row r; r.ks("variant", v.name).kv("dt", dt).kv("rtf", (T + 0.5) / wall).kv("ms_per_stroke", wall / NS * 1e3).kv("Fn_static", fs).kv("Fn_mean", mean).kv("Fn_std", sd).kv("Fn_err", mean / PRESS_F - 1)
				.kv("slide_err", slide_err).kv("frac_steps_no_contact", double(nc) / Fn.size()).kb("ok", std::fabs(mean / PRESS_F - 1) <= 0.15 && std::fabs(slide_err) <= 0.10); o.add(r);
		}
	}
	// ---------------- 질문 13 ----------------
	if (only.empty() || only == "13") {
		Out o("q13_rope");
		const int NSEG = 30; const float SEG = 0.01f, RR = 0.002f, RHO_R = 1300, HR = 0.015f, HZ = 0.5f, TIP = 0.2f, WIND_T = 20, MU = 0.5f;
		for (float dt : {0.01f, 0.005f, 0.002f, 0.001f}) {
			World w(dt, 1, &variants()[1]);
			{ CapsuleShapeSettings hs(0.1f, HR); BodyCreationSettings b(hs.Create().Get(), RVec3(0, 0, HZ), Quat::sRotation(Vec3::sAxisZ(), 0.5f * JPH_PI), EMotionType::Static, L::STATIC); b.mFriction = MU; w.bi().CreateAndAddBody(b, EActivation::DontActivate); }
			Ref<GroupFilterTable> gft = new GroupFilterTable(NSEG + 2);
			for (int i = 0; i + 1 < NSEG + 2; ++i) gft->DisableCollision(i, i + 1);     // 이웃 마디끼리는 부딪치지 않는다
			std::vector<BodyID> segs;
			float y0 = -NSEG * SEG / 2, z0 = HZ + HR + RR + 0.001f;
			auto mk = [&](const Shape *sh, RVec3 p, Quat q, int gi) {
				BodyCreationSettings b(sh, p, q, EMotionType::Dynamic, L::MOVING); b.mFriction = MU; b.mAllowSleeping = false; b.mLinearDamping = 0; b.mAngularDamping = 0;
				b.mCollisionGroup = CollisionGroup(gft, 0, CollisionGroup::SubGroupID(gi));
				return w.bi().CreateAndAddBody(b, EActivation::Activate);
			};
			SphereShapeSettings tip_s(0.02f); tip_s.SetDensity(float(TIP / 2 / (4.18879 * 0.02 * 0.02 * 0.02)));
			CapsuleShapeSettings seg_s(SEG / 2 - RR > 0 ? SEG / 2 - RR : 0.001f, RR); seg_s.SetDensity(RHO_R);
			Ref<Shape> tipsh = tip_s.Create().Get(), segsh = seg_s.Create().Get();
			segs.push_back(mk(tipsh, RVec3(0, y0 - 0.02f, z0), Quat::sIdentity(), 0));
			for (int i = 0; i < NSEG; ++i) segs.push_back(mk(segsh, RVec3(0, y0 + (i + 0.5f) * SEG, z0), Quat::sIdentity(), i + 1));   // Jolt 캡슐은 Y축
			segs.push_back(mk(tipsh, RVec3(0, y0 + NSEG * SEG + 0.02f, z0), Quat::sIdentity(), NSEG + 1));
			for (size_t i = 0; i + 1 < segs.size(); ++i) {
				PointConstraintSettings pc; pc.mSpace = EConstraintSpace::WorldSpace;
				float yj = (i == 0) ? y0 : (i == segs.size() - 2 ? y0 + NSEG * SEG : y0 + i * SEG);
				pc.mPoint1 = pc.mPoint2 = RVec3(0, yj, z0);
				BodyID pair[2] = {segs[i], segs[i + 1]}; BodyLockMultiWrite lk(w.ps->GetBodyLockInterfaceNoLock(), pair, 2);
				w.ps->AddConstraint(pc.Create(*lk.GetBody(0), *lk.GetBody(1)));
			}
			auto energy = [&]() { double E = 0; for (auto b : segs) { BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), b); const Body &bd = lk.GetBody(); float m = 1.0f / bd.GetMotionProperties()->GetInverseMass();
				Vec3 v = bd.GetLinearVelocity(), om = bd.GetAngularVelocity(); Mat44 Iinv = bd.GetInverseInertia(); Vec3 L_ = Iinv.Inversed3x3() * om;
				E += 0.5 * m * v.LengthSq() + 0.5 * om.Dot(L_) + m * 9.81 * bd.GetCenterOfMassPosition().GetZ(); } return E; };
			std::vector<double> E; double tphys = 0; bool nan = false;
			for (int i = 0; i < int(3.0f / dt); ++i) { double t0 = now(); w.step(); tphys += now() - t0; if (i % 5 == 0) { E.push_back(energy()); if (std::isnan(E.back())) { nan = true; break; } } }
			double mtot = TIP + NSEG * 3.14159 * RR * RR * SEG * RHO_R, Eref = mtot * 9.81 * NSEG * SEG, rate = 0; int wv = std::max(1, int(0.1f / dt / 5));
			for (size_t i = wv; i < E.size(); ++i) rate = std::max(rate, (E[i] - E[i - wv]) / Eref / 0.1);
			// 감긴 각
			double theta = 0; std::vector<double> ang; std::vector<bool> near;
			for (auto b : segs) { RVec3 p = w.bi().GetCenterOfMassPosition(b); double y = p.GetY(), z = p.GetZ() - HZ; ang.push_back(std::atan2(z, y)); near.push_back(std::hypot(y, z) < HR + RR + 0.003 + 0.02 * (b == segs.front() || b == segs.back())); }
			for (size_t i = 1; i < ang.size(); ++i) { double da = ang[i] - ang[i - 1]; while (da > M_PI) da -= 2 * M_PI; while (da < -M_PI) da += 2 * M_PI; if (near[i] && near[i - 1]) theta += std::fabs(da); }
			double Fb = WIND_T * (std::exp(MU * theta) - 1);
			Row r; r.kv("dt", dt).kb("nan", nan).kv("energy_increase_rate_per_s", rate).kv("rtf", 3.0 / tphys).kv("tip_z", w.bi().GetPosition(segs.back()).GetZ()).kv("wrap_angle", theta).kv("bond_strength_N", Fb);
			// 결합: 실행 중 고정 구속(세계 <-> 칼날)을 만들고 하중을 올린다
			if (!nan && Fb > 0) {
				BoxShapeSettings bs(Vec3(0.06f, 0.02f, 0.03f), 0.002f); bs.SetDensity(2650);
				BodyCreationSettings bb(bs.Create().Get(), RVec3(0, 0.3, HZ), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); bb.mAllowSleeping = false;
				BodyID blade = w.bi().CreateAndAddBody(bb, EActivation::Activate);
				FixedConstraintSettings fs; fs.mAutoDetectPoint = true;
				Ref<FixedConstraint> bond = static_cast<FixedConstraint *>(fs.Create(Body::sFixedToWorld, *w.ps->GetBodyLockInterfaceNoLock().TryGetBody(blade))); w.ps->AddConstraint(bond);
				double released = -1, peak = 0;
				for (int i = 0; i < int(1.2f / dt); ++i) {
					double load = std::min(2.5 * Fb, 2.5 * Fb * i * dt);
					w.bi().AddForce(blade, Vec3(0, 0, -float(load))); w.step();
					if (released < 0) { double F = bond->GetTotalLambdaPosition().Length() / dt; peak = std::max(peak, F); if (F > Fb) { bond->SetEnabled(false); released = load; } }
				}
				r.kv("released_at_load_N", released).kv("bond_peak_N", peak).kb("bond_ok", released > 0 && std::fabs(released - Fb) <= std::max(0.15 * Fb, 2.5 * Fb * dt * 2));
			}
			r.kb("ok", !nan && rate <= 0.001); o.add(r);
		}
	}
	// ---------------- 질문 17 ----------------
	if (only.empty() || only == "17") {
		Out o("q17_coupled");
		for (auto &v : std::vector<Variant>{variants()[0], variants()[1]}) for (float dt : {0.005f, 0.002f, 0.001f}) for (float v0 : {2.0f, 0.0f}) {
			World w(dt, 1, &v); BodyID g = add_plane(w, 0.5f);
			BodyID b = add_box(w, Vec3(0.1f, 0.1f, 0.1f), RVec3(0, 0, 0.1), 2650, 0.5f, EMotionType::Dynamic, &v);
			{ BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false); lk.GetBody().GetMotionProperties()->SetLinearDamping(0); lk.GetBody().GetMotionProperties()->SetAngularDamping(0); }
			for (int i = 0; i < int(0.5f / dt); ++i) w.step();
			w.bi().SetLinearVelocity(b, Vec3(v0, 0, 0));
			float m; { BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), b); m = 1.0f / lk.GetBody().GetMotionProperties()->GetInverseMass(); }
			double KE0 = 0.5 * m * v0 * v0, heat = 0, t = 0, trec = 0;
			while (t < 1.5) {
				RVec3 cb = w.bi().GetCenterOfMassPosition(b); Vec3 vb = w.bi().GetLinearVelocity(b), wb = w.bi().GetAngularVelocity(b);
				w.step(); t += dt;
				double ta = now();
				PairHit ph = pair_impulse(w, g, b);
				if (ph.n) {
					Vec3 r_b = Vec3(ph.p - cb), r_a = Vec3(ph.p - w.bi().GetCenterOfMassPosition(b));
					Vec3 vavg = 0.5f * ((vb + wb.Cross(r_b)) + (w.bi().GetLinearVelocity(b) + w.bi().GetAngularVelocity(b).Cross(r_a)));
					Vec3 vt = vavg - vavg.Dot(ph.nrm) * ph.nrm;
					heat += std::fabs(ph.jt.Dot(vt));
				}
				trec += now() - ta;
			}
			Vec3 ve = w.bi().GetLinearVelocity(b); double dKE = KE0 - 0.5 * m * ve.LengthSq();
			Row r; r.ks("variant", v.name).kv("dt", dt).kv("v0", v0).kv("KE_loss_J", dKE).kv("heat_J", heat).kv("ratio", dKE > 1e-9 ? heat / dKE : 0).kv("ms_heat_per_step", trec / (t / dt) * 1e3)
				.kb("ok", v0 > 0 ? std::fabs(heat / dKE - 1) <= 0.10 : heat <= 1e-6); o.add(r);
		}
	}
	return 0;
}
