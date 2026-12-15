// advance(n)와 스텝 훅: 구동기(7.2절), 접촉 사건(3.1), 마찰 일(3.3), 쥐기 창 판정(3.5), 구름 저항(3.6), 촉각 칸
#include "core.h"
#include <chrono>
#include <cmath>
#include <stdexcept>

static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static Vec3 V(const float *a) { return Vec3(a[0], a[1], a[2]); }

void World::advance(int n) {
	if (n < 0) throw std::invalid_argument("advance: n must be >= 0");
	std::fill(touch.begin(), touch.end(), 0.0f); for (uint32 id : fwork_ids) fwork[BodyID(id).GetIndex()] = 0; fwork_ids.clear(); ev_start.clear(); ev_end.clear(); ev_release.clear(); ev_impact.clear(); ev_pairs.clear();
	for (auto &kv : pairs) { auto &s = kv.second; s.adv_jn = s.adv_work = s.adv_slip = 0; s.adv_steps = 0; for (int k = 0; k < 3; ++k) s.adv_p[k] = s.adv_n[k] = 0; for (int k = 0; k < 6; ++k) s.adv_S[k] = 0; }
	for (auto &a : agents) { a.sat[0] = a.sat[1] = 0; for (auto &t : a.tens) t[0] = t[1] = 0; }
	steps_in_advance = n;
	BodyIDVector act;
	for (int s = 0; s < n; ++s) {
		double t0 = now();
		for (auto &pt : pending_torque) { Body *b = ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(pt.first)); if (b && b->IsActive()) b->AddTorque(pt.second); }
		pending_torque.clear();
		actuate(); apply_fluid();
		for (auto &pf : push_force) bi().AddForce(BodyID(pf.first), Vec3(pf.second[0], pf.second[1], pf.second[2]), RVec3(pf.second[3], pf.second[4], pf.second[5]), EActivation::Activate);
		ps->GetActiveBodies(EBodyType::RigidBody, act);
		for (BodyID b : act) { const Body *x = ps->GetBodyLockInterfaceNoLock().TryGetBody(b); v_pre[b.GetIndex()] = x->GetLinearVelocity(); w_pre[b.GetIndex()] = x->GetAngularVelocity(); x_pre[b.GetIndex()] = x->GetPosition(); q_pre[b.GetIndex()] = x->GetRotation(); }
		double t1 = now();
		ps->Update(dt, 1, temp.get(), jobs.get());
		double t2 = now();
		nan_guard(act); ++tick; if (tick % 5 == 0) ground_guard(act); hook(); squeeze_boost();   // 제어 틱(5 스텝)마다: 땅 밑 몸체는 10 ms에 1 mm도 못 간다
		t_jolt += t2 - t1; t_hook += (t1 - t0) + (now() - t2);
	}
	for (auto &kv : pairs) if (kv.second.adv_steps) emit_pair(kv.second);
}

// 충돌 사건(S02 입력): 시작 틱, 낸 틱, 몸체 a b, 시작 스텝의 점·법선·접근 속도, 10 ms 창(그 전에 끝나면 끝까지)의 법선 충격량, 첫 스텝 직전 상대 속도 v_b − v_a,
// 마지막 스텝의 평균 법선력(정상 상태 힘: 얹힌 무게, 미는 손), 시작 스텝의 두 몸체 원점·자세(a, b 각각 x y z qw qx qy qz).
// 소비는 제어 틱 끝이라 그동안 몸체가 움직인다: 소비자는 시작 자세로 몸체 좌표에 옮겨 쓴다
void World::emit_impact(PairState &s) {
	if (s.sent) return; s.sent = true;
	Vec3 n(float(s.n1[0]), float(s.n1[1]), float(s.n1[2])); n = n.NormalizedOr(Vec3::sAxisZ());
	ev_impact.insert(ev_impact.end(), {double(s.start), double(tick), double(s.ida), double(s.idb), s.p1[0], s.p1[1], s.p1[2], n.GetX(), n.GetY(), n.GetZ(), s.v0, s.j1, s.vrel[0], s.vrel[1], s.vrel[2], s.win.empty() ? 0.0 : double(s.win.back()) / dt});
	ev_impact.insert(ev_impact.end(), s.pose, s.pose + 14);
}
// 쌍별 advance 요약(절단·열 입력): a b, 법선 충격량, 마찰 일, 미끄럼 거리, 충격량 가중 점, 법선, 접촉 스텝 수, 미끄럼 텐서 Σv_t v_tᵀ dt(xx yy zz xy xz yz)
void World::emit_pair(PairState &s) {
	double j = s.adv_jn > 0 ? s.adv_jn : 1;
	ev_pairs.insert(ev_pairs.end(), {double(s.ida), double(s.idb), s.adv_jn, s.adv_work, s.adv_slip, s.adv_p[0] / j, s.adv_p[1] / j, s.adv_p[2] / j, s.adv_n[0] / j, s.adv_n[1] / j, s.adv_n[2] / j, double(s.adv_steps), s.adv_S[0], s.adv_S[1], s.adv_S[2], s.adv_S[3], s.adv_S[4], s.adv_S[5]});
	s.adv_steps = 0;
}

// 부력·항력(F02): Jolt가 충돌 형상의 잠긴 부피와 부력 중심을 정확히 구한다(Body::ApplyBuoyancyImpulse). 깨어 있는 몸체만(잠든 몸체에 속도를 쌓지 않는다).
// Jolt의 부력 계수 = 물 밀도 × 형상 부피 / 질량(그래야 Jolt가 쓰는 유체 밀도가 물 밀도다). 항력은 국소 경계 상자의 투영 면적 × ½ρC v²
void World::apply_fluid() {
	const Vec3 g = ps->GetGravity(); const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
	for (size_t i = 0; i < fluid_ids.size(); ++i) {
		Body *b = L.TryGetBody(BodyID(fluid_ids[i])); if (!b || !b->IsActive() || !b->IsDynamic()) continue;
		const auto &f = fluid[i]; float vol = b->GetShape()->GetVolume(); float im = b->GetMotionProperties()->GetInverseMass();
		if (vol <= 0 || im <= 0) continue;
		b->ApplyBuoyancyImpulse(RVec3(f[0], f[1], f[2]), Vec3(f[3], f[4], f[5]).NormalizedOr(Vec3::sAxisZ()), f[9] * vol * im, f[10], f[11], Vec3(f[6], f[7], f[8]), g, dt);
	}
}

constexpr float HOLD_D = 0.05f, HOLD_A = 0.1f;   // 선 자리 지키기: 지킬 거리(m)·각(rad) 상한(넘게 밀리면 그 자리에서 다시 디딘다)

void World::actuate() {   // 개체 몸체는 잠들지 않는다(allow_sleep 끔). Body 포인터로 직접 읽고 쓴다
	const Vec3 g = ps->GetGravity(); const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
	for (auto &ag : agents) {
		Body *torso = L.TryGetBody(BodyID(ag.torso)); RMat44 T = torso->GetCenterOfMassTransform(); Quat qt = torso->GetRotation();
		Vec3 vt = torso->GetLinearVelocity(), wt = torso->GetAngularVelocity(); RVec3 tc = T.GetTranslation();
		// 몸통 따라 들기(A124): 팔 무게를 받치듯 몸통이 가속·회전할 때 팔 마디가 같이 움직이는 데 드는 힘을 A가 건다(반작용은 몸통 어깨에).
		// 없으면 걷기 시작·돌기에서 손이 2~3 cm 처지고 거의 편 팔의 팔꿈치가 8 cm 흔들렸다. 늘어짐이면 걸지 않는다
		Vec3 at = (vt - Vec3(ag.vprev[0], ag.vprev[1], ag.vprev[2])) / dt, alt = (wt - Vec3(ag.wprev[0], ag.wprev[1], ag.wprev[2])) / dt;
		vt.StoreFloat3(reinterpret_cast<Float3 *>(ag.vprev)); wt.StoreFloat3(reinterpret_cast<Float3 *>(ag.wprev));
		auto carry = [&](RVec3 p) { Vec3 r = Vec3(p - tc); return ag.limp ? Vec3::sZero() : at + alt.Cross(r) + wt.Cross(wt.Cross(r)); };
		auto *base = static_cast<SixDOFConstraint *>(cons[ag.base].c.GetPtr());
		bool moving = ag.depth != ag.squat;
		if (moving) { float dm = prm.squat_rate * dt; ag.depth += std::clamp(ag.squat - ag.depth, -dm, dm); }   // 다리 힘은 재지 않는다(위치 구동, 7.2절)
		if (moving || tick % 5 == 0) apply_squat(ag);   // 쪼그림은 스텝마다, 지형 추종은 제어 틱마다(10 ms에 1.4 cm 걷는다)
		static const Command still; const Command &cm = ag.limp ? still : ag.cmd;   // 축 늘어짐: 영 명령(힘 0, 강성 0)
		Vec3 vc = qt * Vec3(cm.v[0], cm.v[1], 0); float sp = vc.Length();
		if (tick % 5 == 0) {   // 비탈·짐 속도 상한(I05, A82): Tobler 꼴 exp(−3.5|tanθ + 0.05|)(최댓값으로 정규화) × max(0, 1 − 짐/40 kg). 비탈은 가려는 쪽 0.5 m 앞 땅 높이 차
			float load = 0; for (int h = 0; h < 2; ++h) if (ag.grip[h] >= 0) { auto it = bodies.find(cons[ag.grip[h]].b); if (it != bodies.end()) load += it->second.mass; }
			float tn = 0; RVec3 c = T.GetTranslation();
			if (hf_n && sp > 1e-6f) { Vec3 d = vc / sp; float h0 = hf_height(c.GetX(), c.GetY()), h1 = hf_height(c.GetX() + 0.5 * d.GetX(), c.GetY() + 0.5 * d.GetY()); if (h0 > -FLT_MAX && h1 > -FLT_MAX) tn = (h1 - h0) / 0.5f; }
			ag.vlim = prm.run * std::min(1.0f, std::exp(-3.5f * std::fabs(tn + 0.05f)) / std::exp(-3.5f * 0.05f)) * std::max(0.0f, 1.0f - load / prm.load_limit);
		}
		float wz = cm.v[2];
		if (prm.hold_k > 0 && cm.v[0] == 0 && cm.v[1] == 0 && cm.v[2] == 0) {   // 선 자리 지키기(A112): 속도 구동만이면 손에 건 짐(톱질 45 N ≈ 10 N·m)에 몸통이 0.25°/s 돌아 흘렀다. 발을 디딘 사람은 자리를 지킨다
			RVec3 c = T.GetTranslation(); float yaw = 2.0f * std::atan2(qt.GetZ(), qt.GetW());
			if (!ag.hold) { ag.hold = 1; ag.hold_p[0] = float(c.GetX()); ag.hold_p[1] = float(c.GetY()); ag.hold_p[2] = yaw; }
			Vec3 e(ag.hold_p[0] - float(c.GetX()), ag.hold_p[1] - float(c.GetY()), 0); float el = e.Length();
			if (el > HOLD_D) { e *= HOLD_D / el; ag.hold_p[0] = float(c.GetX()) + e.GetX(); ag.hold_p[1] = float(c.GetY()) + e.GetY(); }   // 밀려 미끄러졌으면 그 자리에서 다시 디딘다
			float ey = std::remainder(ag.hold_p[2] - yaw, 2.0f * float(JPH_PI));
			if (std::fabs(ey) > HOLD_A) { ey = std::copysign(HOLD_A, ey); ag.hold_p[2] = yaw + ey; }
			vc = prm.hold_k * e; wz = prm.hold_k * ey; sp = vc.Length();
		} else ag.hold = 0;
		float vm = std::min(ag.vmax, ag.vlim);
		if (!ag.hold && sp > 1e-6f) { float a = cm.v[0] / sp, b = cm.v[1] / sp; if (a < 0) a /= prm.back; b /= prm.side; vm /= std::sqrt(a * a + b * b); }   // 방향 상한(A153): 앞 1, 옆 side, 뒤 back의 타원
		if (sp > vm) vc *= vm / sp;
		base->SetTargetVelocityCS(vc); base->SetTargetAngularVelocityCS(Vec3(0, 0, wz));
		for (int h = 0; h < 2; ++h) {
			Body *hand = L.TryGetBody(BodyID(ag.hand[h])), *fore = L.TryGetBody(BodyID(ag.fore[h])), *upper = L.TryGetBody(BodyID(ag.upper[h]));
			RVec3 sh = T * V(ag.shoulder[h]);
			// 자기 팔 무게는 A가 받친다(근육이 팔을 드는 몫). 쥔 물체 무게는 받치지 않는다(3.5절)
			float m = 0; Vec3 Fc = Vec3::sZero();
			for (Body *l : {upper, fore, hand}) { float ml = 1.0f / l->GetMotionProperties()->GetInverseMass(); Vec3 a = ml * carry(l->GetCenterOfMassPosition()); l->AddForce(a - ml * g); m += ml; Fc += a; }
			torso->AddForce(m * g - Fc, sh);
			// 기본 근긴장(A124): 명령 강성 s가 tone보다 낮으면 모자란 몫 t = tone − s로 손을 잡은 자리(몸통 기준)에 둔다. C가 고정에 드는 힘을 배우지 않는다.
			// 자리는 s ≥ tone인 동안 지금 손을 따라가고, s가 내려가는 순간 잡힌다. 늘어짐이면 없다
			float s = std::clamp(cm.stiff[h], 0.0f, 1.0f), t = ag.limp || cm.ff[h][0] != 0 || cm.ff[h][1] != 0 || cm.ff[h][2] != 0 ? 0.0f : std::max(0.0f, prm.tone - s);   // 앞먹임 힘을 명령하면 비킨다(7.1절 '강성 0이면 앞먹임 힘만')
			Quat qh = hand->GetRotation();
			if (t == 0 || !ag.rest_on[h]) {
				Vec3(T.Inversed() * hand->GetCenterOfMassPosition()).StoreFloat3(reinterpret_cast<Float3 *>(ag.rest_x[h]));
				Quat qr = (qt.Conjugated() * qh).Normalized(); ag.rest_q[h][0] = qr.GetW(); ag.rest_q[h][1] = qr.GetX(); ag.rest_q[h][2] = qr.GetY(); ag.rest_q[h][3] = qr.GetZ();
			}
			ag.rest_on[h] = t > 0;
			Vec3 v = hand->GetLinearVelocity();
			auto pd = [&](const float *xl, Vec3 xv) { RVec3 P = T * V(xl); return -prm.K * Vec3(hand->GetCenterOfMassPosition() - P) + prm.D * (vt + wt.Cross(Vec3(P - tc)) + xv - v); };   // 목표점의 몸통 따라 속도(회전 몫 포함)
			Vec3 F = s * pd(cm.x[h], qt * V(cm.xv[h])) + t * pd(ag.rest_x[h], Vec3::sZero()) + qt * V(cm.ff[h]);   // 감쇠도 강성 비율을 곱한다: s = t = 0이면 앞먹임 힘만 남는다
			const float Fm = prm.Fmax * ag.cap[h], Pm = prm.Pmax * ag.cap[h];
			float fn = F.Length(); if (fn > Fm) { F *= Fm / fn; ag.sat[h] = 1; }
			float P = F.Dot(v - vt); if (P > Pm) { F *= Pm / P; ag.sat[h] = 1; }
			hand->AddForce(F); torso->AddForce(-F, sh);   // 작용·반작용(A11)
			ag.work[h] += std::max(0.0f, F.Dot(v - vt)) * dt; ag.tens[h][0] += F.Length();
			F.StoreFloat3(reinterpret_cast<Float3 *>(ag.force[h]));
			// 손목: 명시적 회전 PD 토크(J-10과 같은 이유로 구속 모터 대신), 토크 상한
			auto rerr = [&](const float *q) { Quat qe = (qt * Quat(q[1], q[2], q[3], q[0]).Normalized()) * qh.Conjugated(); if (qe.GetW() < 0) qe = -qe; Vec3 ax; float ang; qe.GetAxisAngle(ax, ang); return ang * ax; };
			float Imin = 1.0f / hand->GetMotionProperties()->GetInverseInertiaDiagonal().ReduceMax();
			float Dr = std::min(2.0f * std::sqrt(prm.Kr * Imin), 0.5f * Imin / dt);   // 명시적 감쇠가 dt에서 안정한 한도
			Vec3 tau = prm.Kr * (s * rerr(cm.q[h]) + t * rerr(ag.rest_q[h])) - (s + t) * Dr * (hand->GetAngularVelocity() - fore->GetAngularVelocity());
			float tn = tau.Length(); if (tn > prm.Tmax) tau *= prm.Tmax / tn;
			hand->AddTorque(tau); torso->AddTorque(-tau); ag.tens[h][1] += tau.Length();   // 반작용은 몸통에(A122, 손 힘과 같이 A11): 아래팔에 걸면 곧은 팔이 그 축으로 팽이처럼 돌았다(30 N·m에 19 rad/s)
			// 위팔 비틀림(A122): 어깨–손목 선 둘레로 팔이 도는 것은 손 자리를 바꾸지 않는 자유도다. 사람은 근긴장으로 팔꿈치를 몸통 아래·뒤로 두고
			// 그 돌림을 늦춘다. 없으면 몸통이 돌 때 팔이 팽이처럼 계속 돌았다. 명시적 토크(K·φ − D·ω)는 구속과 엮여 팔을 오히려 돌려(누르는 손 떨림)
			// 속도 수준으로 건다: 위팔·아래팔을 그 선 둘레 강체 회전으로만 바꿔(손을 밀지 않는다) 목표 돌림 속도(rate·φ)로 당기고, 든 토크를 상한으로 자르고 몸통에 반작용을 준다.
			// 늘어짐(limp)이면 목표를 0으로(멈추게만) 한다
			RVec3 wr = hand->GetCenterOfMassPosition() - hand->GetRotation() * V(prm.palm);   // 손목 = 손바닥(−z 면) 반대쪽 끝
			Vec3 u = Vec3(wr - sh).NormalizedOr(Vec3::sAxisZ());
			Vec3 e = Vec3(upper->GetCenterOfMassPosition() - sh); e -= u * e.Dot(u);
			Vec3 n = qt * Vec3(-1, 0, -1); n -= u * n.Dot(u);
			float target = 0, phi = 0; bool has = e.Length() > 1e-4f && n.Length() > 1e-3f;
			if (has) {
				Vec3 en = e.Normalized(), nn = n.Normalized(); phi = std::atan2(u.Dot(en.Cross(nn)), en.Dot(nn));   // 팔꿈치 돌림 각(몸통에 붙은 기준 n에서)
				if (!ag.limp) target = prm.swivel_rate * std::min(1.0f, e.Length() / 0.02f) * phi;   // 곧은 팔(팔꿈치가 선 위)에서는 방향이 없어 0으로 줄인다
			}
			float Isw = 0;
			for (Body *l : {upper, fore}) { Vec3 r = Vec3(l->GetCenterOfMassPosition() - sh); r -= u * r.Dot(u); Isw += u.Dot(l->GetInverseInertia().Inversed3x3() * u) + r.LengthSq() / l->GetMotionProperties()->GetInverseMass(); }
			// 돌림 속도 = 팔꿈치(위팔 중심)가 그 선 둘레로 도는 빠르기(몸통 기준). ω_위팔·u로 재면 손을 옮기는 팔 움직임(위팔이 다른 축으로 도는 몫)까지 세어 막았다(공이 점토를 못 눌렀다).
			// 곧은 팔(팔꿈치가 선 위)에서는 그 빠르기가 정의되지 않아 위팔 축 둘레 돌림으로 바꿔 간다
			float el = e.Length(), f = std::min(1.0f, el / 0.02f), sr = (upper->GetAngularVelocity() - torso->GetAngularVelocity()).Dot(u);
			// A128: 돌림 속도를 돌림 각 φ의 스텝 차분으로 잰다(φ가 커지면 팔은 −u 둘레로 돈다). 위팔 중심 속도의 접선 몫으로 재면 손을 옮기는 팔 움직임도 섞여(톱질 왕복)
			// 스텝마다 그 몫을 되받아쳐 팔이 떨었다: EXP01에서 날을 대고 누른 널이 소켓에서 덜걱여 마찰열 5 kJ(정작 날–나무는 30 J)로 손이 데었다
			if (f > 0 && has && ag.sw_has[h]) {
				float dphi = phi - ag.sw_phi[h]; if (dphi > JPH_PI) dphi -= 2 * JPH_PI; else if (dphi < -JPH_PI) dphi += 2 * JPH_PI;
				sr = -f * dphi / dt + (1 - f) * sr;
			}
			ag.sw_phi[h] = phi; ag.sw_has[h] = has;
			float dw = target - sr;
			dw = std::clamp(0.5f * dw, -prm.swivel_T * dt / Isw, prm.swivel_T * dt / Isw);   // 한 스텝에 절반만 당긴다(넘어가지 않는다)
			for (Body *l : {upper, fore}) { l->SetAngularVelocity(l->GetAngularVelocity() + dw * u); l->SetLinearVelocity(l->GetLinearVelocity() + dw * u.Cross(Vec3(l->GetCenterOfMassPosition() - sh))); }
			torso->AddAngularImpulse(-dw * Isw * u);
		}
	}
}

// 촉각 칸 번호. 거친 칸(I02, 96칸): 몸통 0~15(방위 8 × 위아래), 위팔 L·R 16~31, 아래팔 32~47(방위 4 × 위아래), 손 L 48~71, R 72~95(6면 × 2 × 2).
// 가는 칸(B 사람 사양, 384칸): 몸통·팔 거친 칸 c는 6칸(c·6 + 방위 반 × 3 + 높이 셋째), 손 거친 칸 c는 2칸(288 + (c − 48)·2 + 첫 면 축 반).
// 높이 셋째는 그 반쪽(위·아래) 안에서 |z| / (반길이 + 반지름)의 셋째다. 돌려주는 것은 가는 칸이다
static int touch_cell(int part, Vec3 p, Vec3 nl, const BodySpec &s) {   // nl: 그 몸 바깥쪽 접촉 법선(몸체 좌표). 손 면은 법선으로 고른다(모서리·꼭짓점 점은 면이 모호하다)
	if (part <= 4) {
		int sectors = part == 0 ? 8 : 4; float a = std::atan2(p.GetY(), p.GetX()) + JPH_PI;
		int k2 = std::min(2 * sectors - 1, int(a / (2 * JPH_PI) * 2 * sectors)), up = p.GetZ() > 0;
		static const int off[5] = {0, 16, 24, 32, 40};
		int third = std::min(2, int(std::fabs(p.GetZ()) / (s.p[0] + s.p[1]) * 3));
		return (off[part] + (k2 / 2) * 2 + up) * 6 + (k2 % 2) * 3 + third;
	}
	float r[3] = {p.GetX() / s.p[0], p.GetY() / s.p[1], p.GetZ() / s.p[2]}, nn[3] = {nl.GetX(), nl.GetY(), nl.GetZ()};
	int ax = 0; for (int i = 1; i < 3; ++i) if (std::fabs(nn[i]) > std::fabs(nn[ax])) ax = i;
	float ru = r[(ax + 1) % 3]; int u4 = std::clamp(int((ru + 1) * 2), 0, 3);
	int face = ax * 2 + (nn[ax] > 0), u = u4 >= 2, v = r[(ax + 2) % 3] > 0;
	return 288 + ((part == 5 ? 0 : 24) + face * 4 + u * 2 + v) * 2 + (u4 % 2);
}
int World::touch_cell_of(uint32 id, float x, float y, float z, float nx, float ny, float nz) const {
	auto it = parts.find(id); if (it == parts.end()) throw std::invalid_argument("touch_cell: not an agent body");
	return touch_cell(it->second.part, Vec3(x, y, z), Vec3(nx, ny, nz), bodies.at(id));
}

void World::hook() {
	double t0 = now();
	ps->GetContactManager().GetLastContactImpulses(li);
	t_read += now() - t0;
	struct Acc { uint32 a, b; double jn = 0, work = 0, slip = 0, vn = 0, p[3] = {0, 0, 0}, n[3] = {0, 0, 0}, vv[3] = {0, 0, 0}, S[6] = {}; };
	std::vector<std::pair<uint64, Acc>> step;   // li는 몸체 쌍 순으로 정렬돼 있어 같은 쌍이 이웃한다
	const uint8 DYN = uint8(EMotionType::Dynamic);
	for (auto &c : li) {
		float jn = 0; for (uint i = 0; i < c.mNumPoints; ++i) jn += c.mNonPenetrationLambda[i];
		if (!(jn > 0)) continue;
		BodyID A = c.mBodyA, B = c.mBodyB;
		const BodyLockInterfaceNoLock &BL = ps->GetBodyLockInterfaceNoLock();
		const Body *ba = BL.TryGetBody(A), *bb = BL.TryGetBody(B);       // 한 번 찾아 포인터로 읽는다
		RMat44 T1 = ba->GetCenterOfMassTransform();
		Vec3 n = (bb->GetRotation() * Vec3(c.mNormalInB)).Normalized(), t1 = n.GetNormalizedPerpendicular(), t2 = n.Cross(t1);
		Vec3 lt = c.mFrictionLambda[0] * t1 + c.mFrictionLambda[1] * t2;
		RVec3 P = RVec3::sZero(); for (uint i = 0; i < c.mNumPoints; ++i) P += c.mNonPenetrationLambda[i] * (T1 * Vec3(c.mPosition1[i]));
		P /= jn;
		RVec3 ca = ba->GetCenterOfMassPosition(), cb = bb->GetCenterOfMassPosition();
		auto vel = [&](const Body *b, RVec3 com, bool pre) {
			if (b->IsStatic()) return Vec3::sZero();
			uint32 i = b->GetID().GetIndex();
			Vec3 v = pre ? v_pre[i] : b->GetLinearVelocity(), w = pre ? w_pre[i] : b->GetAngularVelocity();
			return v + w.Cross(Vec3(P - com));
		};
		Vec3 vrel = vel(bb, cb, false) - vel(ba, ca, false), vpre = vel(bb, cb, true) - vel(ba, ca, true);
		Vec3 slip = vrel - vrel.Dot(n) * n;
		uint32 ia = A.GetIndexAndSequenceNumber(), ib = B.GetIndexAndSequenceNumber();
		uint64 key = (uint64(std::min(A.GetIndex(), B.GetIndex())) << 32) | std::max(A.GetIndex(), B.GetIndex());
		if (step.empty() || step.back().first != key) step.push_back({key, Acc()});
		Acc &q = step.back().second; q.a = ia; q.b = ib;
		double w = std::fabs(lt.Dot(slip));
		q.jn += jn; q.work += w; q.slip = std::max(q.slip, double(slip.Length())); q.vn += jn * -vpre.Dot(n);
		{ double sx = slip.GetX(), sy = slip.GetY(), sz = slip.GetZ(); double e[6] = {sx * sx, sy * sy, sz * sz, sx * sy, sx * sz, sy * sz}; for (int k = 0; k < 6; ++k) q.S[k] += e[k] * dt; }
		for (int k = 0; k < 3; ++k) { q.p[k] += jn * P[k]; q.n[k] += jn * n[k]; q.vv[k] += jn * vpre[k]; }
		add_fwork(A, 0.5 * w); add_fwork(B, 0.5 * w);
		// 촉각
		// 촉각: 접촉 다양체의 점마다 그 점의 칸에(면 접촉의 가운데 한 점으로 모으면 칸 경계에서 스텝마다 칸이 바뀐다). 접선 힘은 법선 몫으로 나눈다
		for (BodyID X : {A, B}) {
			int ag = agent_ix[X.GetIndex()]; if (ag < 0) continue;
			const Body *bx = X == A ? ba : bb; RMat44 Ti = bx->GetCenterOfMassTransform().InversedRotationTranslation(); float T = temp_ix[(X == A ? B : A).GetIndex()], ltn = lt.Length() / jn;
			// 마찰 자리(A128): 상대 몸체의 자리 캡슐(선분 + 반지름)이 이 접촉의 넓이(접촉점 다각형, 접촉면에 투영)에 반지름 안으로 닿으면 자리 온도.
			// 몸체에 온도 하나면 손이 멀리 있는 날의 마찰열에 데었다(EXP01 톱질). 접촉점은 겹친 면의 모서리라 점마다 재면 넓은 면 가운데의 자리를 못 느낀다.
			// shortcut: 선분에서 넓이 가운데 P에 가장 가까운 점 하나로 잰다(선분이 넓이 가장자리를 따라 지나면 놓칠 수 있다), 그런 접촉이 문제 되면 선분–다각형 거리로
			if (auto sp = spot_ix.find((X == A ? B : A).GetIndex()); sp != spot_ix.end()) {
				const float *s = sp->second.data(); RMat44 Wo = (X == A ? bb : ba)->GetWorldTransform();
				RVec3 aw = Wo * Vec3(s[1], s[2], s[3]); Vec3 d = Vec3(Wo * Vec3(s[4], s[5], s[6]) - aw);
				float u = d.LengthSq() > 0 ? std::clamp(Vec3(P - aw).Dot(d) / d.LengthSq(), 0.0f, 1.0f) : 0.0f;
				Vec3 q = Vec3(aw - P) + u * d; float hq = q.Dot(n);
				if (std::abs(hq) <= s[7]) {
					float qx = q.Dot(t1), qy = q.Dot(t2); std::array<std::pair<float, float>, 64> v; uint m = 0;   // 접촉점(접촉면 2차원, P 기준)을 각도 순으로
					for (uint i = 0; i < c.mNumPoints && m < 64; ++i) { Vec3 r = Vec3(T1 * Vec3(c.mPosition1[i]) - P); v[m++] = {r.Dot(t1), r.Dot(t2)}; }
					std::sort(v.begin(), v.begin() + m, [](const auto &x, const auto &y) { return std::atan2(x.second, x.first) < std::atan2(y.second, y.first); });
					bool in = m >= 3; float dist = m ? 1e9f : std::hypot(qx, qy);
					for (uint i = 0; i < m; ++i) {
						auto [x0, y0] = v[i]; auto [x1, y1] = v[(i + 1) % m]; float ex = x1 - x0, ey = y1 - y0, L2 = ex * ex + ey * ey;
						if (ex * (qy - y0) - ey * (qx - x0) < 0) in = false;
						float w = L2 > 0 ? std::clamp(((qx - x0) * ex + (qy - y0) * ey) / L2, 0.0f, 1.0f) : 0.0f;
						dist = std::min(dist, std::hypot(qx - x0 - w * ex, qy - y0 - w * ey));
					}
					if (in || dist <= s[7]) T = s[0];
				}
			}
			Vec3 nl = bx->GetRotation().Conjugated() * (X == A ? n : -n);   // n은 A → B: A의 바깥쪽
			{ size_t q = size_t(ag) * 7 + part_ix[X.GetIndex()]; Vec3 vo = X == A ? vpre : -vpre; for (int k = 0; k < 3; ++k) vib_v[q * 3 + k] += vo[k]; ++vib_n[q]; }   // 닿은 것의 스텝 앞 상대 속도(진동: 스텝 뒤 속도는 부딪친 뒤라 다가온 속도가 없다)
			for (uint i = 0; i < c.mNumPoints; ++i) {
				float ji = c.mNonPenetrationLambda[i]; if (!(ji > 0)) continue;
				int cell = touch_cell(part_ix[X.GetIndex()], Vec3(Ti * (T1 * Vec3(c.mPosition1[i]))), nl, bodies[X.GetIndexAndSequenceNumber()]);
				size_t ci = size_t(ag) * TOUCH_FINE + cell; float *tc = &touch[ci * 4]; tc[0] += ji / dt; tc[1] += ji * ltn / dt; tc[2] += ji / dt * T;
				vib_cur[ci] += ji / dt;
			}
		}
		// 구름 저항(3.6절): τ = −μ_r N r ω̂_t, 한 스텝에 접선 상대 각속도를 뒤집지 않게 자른다
		for (int side = 0; side < 2; ++side) {
			BodyID X = side ? B : A, O = side ? A : B; uint32 ix = X.GetIndexAndSequenceNumber();
			if (motion_ix[X.GetIndex()] != DYN || agent_ix[X.GetIndex()] >= 0) continue;
			float mu = 0.5f * (rolling_ix[X.GetIndex()] + rolling_ix[O.GetIndex()]); if (mu <= 0) continue;
			const Body *bx = side ? bb : ba, *bo = side ? ba : bb; if (!bx->IsActive()) continue;
			Vec3 wr = bx->GetAngularVelocity() - (bo->IsStatic() ? Vec3::sZero() : bo->GetAngularVelocity());
			Vec3 wt = wr - wr.Dot(n) * n; float wl = wt.Length(); if (wl < 1e-9f) continue;
			Vec3 dir = wt / wl;
			float r = Vec3(P - (side ? cb : ca)).Length(), tau = mu * (jn / dt) * r;
			float k = bx->GetMotionProperties()->MultiplyWorldSpaceInverseInertiaByVector(bx->GetRotation(), dir).Dot(dir);
			if (k > 0) tau = std::min(tau, wl / (k * dt));
			pending_torque.push_back({ix, -tau * dir});
			add_fwork(X, double(tau) * wl * dt);
		}
	}
	// 진동(100~250 Hz): 몸 부위(7개)마다 닿은 것들의 상대 속도 평균(닿은 것이 없으면 0)의 2차 차분(2 ms 스텝, 이득 4 sin²(πf·dt): 10 Hz 0.016,
	// 100 Hz 1.4, 250 Hz 4)의 크기 제곱을 그 부위에서 이번 스텝 힘이 가장 큰 칸(닿은 것이 없으면 마지막 그 칸)에 더한다. 닿을 때·뗄 때의 속도 뜀도 들어간다.
	// 힘으로 재지 않는 이유: 면 접촉의 점 사이 힘 나눔과 손 전체 힘이 2 ms 풀이기 잡음으로 흔들려(35~50 Hz ±1.5 N, 한 스텝 튐) 가만히 눌러도 진동이 됐다.
	// 부위마다인 이유: 파치니 소체의 수용장은 손바닥만큼 넓다.
	// shortcut: 2 ms 스텝이라 250 Hz 위(파치니 소체가 가장 예민한 250~300 Hz의 위쪽)는 없다. 부위 상태는 스냅숏에 없어 복원 뒤 두 스텝은 0에서 시작한다
	static const int part0[8] = {0, 96, 144, 192, 240, 288, 336, 384};
	for (size_t ag = 0; ag < agents.size(); ++ag) for (int q = 0; q < 7; ++q) {
		size_t i = ag * 7 + q;
		if (!vib_n[i] && vib_p1[i * 3] == 0 && vib_p1[i * 3 + 1] == 0 && vib_p1[i * 3 + 2] == 0 && vib_p2[i * 3] == 0 && vib_p2[i * 3 + 1] == 0 && vib_p2[i * 3 + 2] == 0) continue;   // 닿은 것도 남은 속도도 없다: 진동 0
		if (vib_n[i]) {                                          // 힘이 가장 큰 칸을 찾고 그 부위 칸을 비운다(닿은 것이 없는 부위의 칸은 이미 0)
			float *f = &vib_cur[ag * TOUCH_FINE]; float best = 0; int bc = -1;
			for (int c = part0[q]; c < part0[q + 1]; ++c) { if (f[c] > best) { best = f[c]; bc = c; } f[c] = 0; }
			if (bc >= 0) vib_cell[i] = bc;
		}
		float d2 = 0;
		for (int k = 0; k < 3; ++k) {
			float v = vib_n[i] ? vib_v[i * 3 + k] / vib_n[i] : 0.0f, d = v - 2 * vib_p1[i * 3 + k] + vib_p2[i * 3 + k];
			d2 += d * d; vib_p2[i * 3 + k] = vib_p1[i * 3 + k]; vib_p1[i * 3 + k] = v; vib_v[i * 3 + k] = 0;
		}
		vib_n[i] = 0; if (vib_cell[i] >= 0) touch[(ag * TOUCH_FINE + vib_cell[i]) * 4 + 3] += d2;
	}

	std::sort(step.begin(), step.end(), [](auto &x, auto &y) { return x.first < y.first; });
	// 접촉 사건 누적: 충격량 > 0인 첫 스텝이 시작, 3스텝 연속으로 없으면 끝
	size_t W = std::max<size_t>(1, size_t(std::lround(0.010f / dt)));   // 접촉 사건 창 10 ms(충돌 충격량, 소리 크기)
	for (auto &kv : step) {
		Acc &q = kv.second; auto it = pairs.find(kv.first);
		if (it == pairs.end()) {
			PairState s; s.start = tick; s.v0 = q.vn / q.jn; s.ida = q.a; s.idb = q.b; for (int k = 0; k < 3; ++k) { s.vrel[k] = q.vv[k] / q.jn; s.p1[k] = q.p[k] / q.jn; s.n1[k] = q.n[k]; }
			double *o = s.pose;                                    // 시작 스텝의 두 몸체 자세(새 쌍일 때만 읽는다)
			for (uint32 id : {q.a, q.b}) { const Body *x = ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(id)); RVec3 X = x->GetPosition(); Quat Q = x->GetRotation(); double v[7] = {X.GetX(), X.GetY(), X.GetZ(), Q.GetW(), Q.GetX(), Q.GetY(), Q.GetZ()}; std::copy(v, v + 7, o); o += 7; }
			it = pairs.emplace(kv.first, s).first;
			ev_start.insert(ev_start.end(), {double(tick), double(q.a), double(q.b), q.p[0] / q.jn, q.p[1] / q.jn, q.p[2] / q.jn, q.n[0] / q.jn, q.n[1] / q.jn, q.n[2] / q.jn, s.v0, q.jn});
		}
		PairState &s = it->second; s.quiet = 0; s.jn += q.jn; s.work += q.work; s.slip += q.slip * dt;
		for (int k = 0; k < 3; ++k) { s.p[k] += q.p[k]; s.n[k] += q.n[k]; }
		s.win.push_back(float(q.jn)); if (s.win.size() > W) s.win.pop_front();
		double ws = 0; for (float x : s.win) ws += x; s.jwin = std::max(s.jwin, ws);
		if (!s.sent) { s.j1 += q.jn; if (tick - s.start + 1 >= int64_t(W)) emit_impact(s); }
		s.adv_jn += q.jn; s.adv_work += q.work; s.adv_slip += q.slip * dt; ++s.adv_steps; for (int k = 0; k < 3; ++k) { s.adv_p[k] += q.p[k]; s.adv_n[k] += q.n[k]; } for (int k = 0; k < 6; ++k) s.adv_S[k] += q.S[k];
	}
	for (auto it = pairs.begin(); it != pairs.end();) {
		if (std::binary_search(step.begin(), step.end(), std::pair<uint64, Acc>{it->first, Acc()}, [](auto &x, auto &y) { return x.first < y.first; })) { ++it; continue; }
		PairState &s = it->second; s.win.push_back(0); if (s.win.size() > W) s.win.pop_front();
		if (!s.sent && tick - s.start + 1 >= int64_t(W)) emit_impact(s);
		if (++s.quiet < 3) { ++it; continue; }
		emit_impact(s); if (s.adv_steps) emit_pair(s);
		double a = double(s.ida), b = double(s.idb), j = s.jn > 0 ? s.jn : 1;
		ev_end.insert(ev_end.end(), {double(s.start), double(tick), a, b, s.jn, s.jwin, s.p[0] / j, s.p[1] / j, s.p[2] / j, s.n[0] / j, s.n[1] / j, s.n[2] / j, s.work, s.slip, s.v0});
		it = pairs.erase(it);
	}
	// 쥐기 창 판정(3.5절): 창(prm.grip_window, 30 ms)의 평균 힘·토크가 상한을 넘으면 그 스텝에 풀린다
	W = std::max<size_t>(1, size_t(std::lround(prm.grip_window / dt)));
	for (size_t k = 0; k < agents.size(); ++k) for (int h = 0; h < 2; ++h) {
		int g = agents[k].grip[h]; if (g < 0) continue;
		ConSpec &c = cons[g]; auto *fc = static_cast<FixedConstraint *>(c.c.GetPtr());
		Vec3 lp = fc->GetTotalLambdaPosition(), lr = fc->GetTotalLambdaRotation();
		c.win.push_back({lp.GetX(), lp.GetY(), lp.GetZ(), lr.GetX(), lr.GetY(), lr.GetZ()}); if (c.win.size() > W) c.win.pop_front();
		Vec3 sp = Vec3::sZero(), sr = Vec3::sZero(); for (auto &e : c.win) { sp += Vec3(e[0], e[1], e[2]); sr += Vec3(e[3], e[4], e[5]); }
		float span = float(W) * dt;
		// λ는 물체에 건 충격량이다. 손바닥은 손 −z 면: 물체를 손 쪽(+z)으로 당기는 몫이 당김, 반대가 손바닥으로 미는 압축(뼈가 받친다, 상한 없음).
		// 상한은 당김과, 압축에 비례해 커지는 마찰(μ·압축)을 뺀 전단에만 건다
		const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
		Quat hq = L.TryGetBody(BodyID(agents[k].hand[h]))->GetRotation(); Vec3 z = hq * Vec3::sAxisZ();
		// 토크는 손바닥 점 기준(A123): λ는 구속점(손 질량 중심, 손바닥 8 cm 위)에 걸린다. 그 점 기준이면 손바닥에 붙은 물체를 옆으로 미는 힘이 꺾는 토크로 잘못 셌다
		Vec3 F = sp / span, Tq = sr / span - (hq * V(prm.palm)).Cross(F);
		float fn = F.Dot(z), comp = std::max(-fn, 0.0f), fric = prm.grip_mu * comp;
		bool over = fn > c.fmax || (F - fn * z).Length() > c.fmax + fric || Tq.Length() > c.tmax;
		// 길쭉한 물체(자루·막대)는 손가락이 감싼다(A123): 떼는 쪽·가로로 밀기는 감싼 손이 버티고(grip_break), 축 방향 미끄럼과 축 둘레 비틀기는 마찰만 버틴다(grip_fric, 반지름 r).
		// 길쭉함은 쥔 몸체의 관성 주축: 가장 작은 관성이 가운데의 grip_long 밑, 그 축을 손바닥 면에 투영한 것이 자루 축
		const BodySpec &os = bodies.at(c.b); MassProperties mp; mp.mMass = os.mass;
		for (int r = 0; r < 3; ++r) for (int q = 0; q < 3; ++q) mp.mInertia(r, q) = os.inertia[r * 3 + q];
		Mat44 Rp; Vec3 Id;
		if (os.mass > 0 && mp.DecomposePrincipalMomentsOfInertia(Rp, Id)) {
			int lo = 0; for (int i = 1; i < 3; ++i) if (Id[i] < Id[lo]) lo = i;
			float mid = std::min(Id[(lo + 1) % 3], Id[(lo + 2) % 3]);
			// 단면이 둥글어야 자루다(A128): 긴 축에 수직인 두 주축의 질량 2차 모멘트 S_j = (I_lo + I_k − I_j) / 2. 납작한 판·조각은 면으로 끼어 비틀기를 모양이 막는다(일반 상한)
			float Sj = 0.5f * (Id[lo] + Id[(lo + 2) % 3] - Id[(lo + 1) % 3]), Sk = 0.5f * (Id[lo] + Id[(lo + 1) % 3] - Id[(lo + 2) % 3]);
			bool round = std::min(Sj, Sk) >= prm.grip_round * std::max(Sj, Sk);
			Vec3 a = L.TryGetBody(BodyID(c.b))->GetRotation() * Rp.GetColumn3(lo); a -= z * a.Dot(z);
			if (Id[lo] <= prm.grip_long * mid && round && a.Length() > 0.5f) {
				a = a.Normalized(); float ax = F.Dot(a), tw = Tq.Dot(a), r = std::sqrt(2 * Id[lo] / os.mass);
				over = fn > prm.grip_break || (F - fn * z - ax * a).Length() > prm.grip_break + fric || std::abs(ax) > prm.grip_fric + fric
					|| std::abs(tw) > (prm.grip_fric + fric) * r || (Tq - tw * a).Length() > c.tmax;
			}
		}
		if (over) release(int(k), h, 1);
	}
	// 묶음(감기 결합, 3.7절): 같은 창 평균의 힘·토크가 상한을 넘으면 그 묶음의 구속을 모두 푼다
	for (size_t i = 0; i < cons.size(); ++i) {
		ConSpec &c = cons[i]; if (!c.alive || c.bind < 0 || c.fmax <= 0) continue;
		Vec3 lp, lr;
		if (c.kind == C_ELASTIC) { auto *six = static_cast<SixDOFConstraint *>(c.c.GetPtr()); lp = six->GetTotalLambdaPosition(); lr = six->GetTotalLambdaMotorRotation(); }   // 휨 모멘트 = 스프링 토크
		else { auto *fc = static_cast<FixedConstraint *>(c.c.GetPtr()); lp = fc->GetTotalLambdaPosition(); lr = fc->GetTotalLambdaRotation(); }
		c.win.push_back({lp.GetX(), lp.GetY(), lp.GetZ(), lr.GetX(), lr.GetY(), lr.GetZ()}); if (c.win.size() > W) c.win.pop_front();
		Vec3 sp = Vec3::sZero(), sr = Vec3::sZero(); for (auto &e : c.win) { sp += Vec3(e[0], e[1], e[2]); sr += Vec3(e[3], e[4], e[5]); }
		float span = float(W) * dt;
		bool over = sp.Length() / span > c.fmax || sr.Length() / span > c.tmax;
		if (c.kind == C_GLUE) {   // 접착 이음(S06): λ는 b에 건 충격량. 당김(b를 a에서 떼는 쪽을 막는 몫)과 전단에만 상한, 압축은 전단 마찰로 더한다
			Vec3 n = ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(c.a))->GetRotation() * Vec3(c.p[18], c.p[19], c.p[20]);
			float fn = -sp.Dot(n) / span, shear = (sp - sp.Dot(n) * n).Length() / span;
			over = std::max(fn, 0.0f) > c.fmax || shear > c.fmax + c.p[21] * std::max(-fn, 0.0f) || sr.Length() / span > c.tmax;
		}
		if (over) {
			int g = c.bind;
			for (size_t j = 0; j < cons.size(); ++j) if (cons[j].alive && cons[j].bind == g) {
				ev_release.insert(ev_release.end(), {double(tick), -1.0, double(g), double(cons[j].b), 1.0});
				bi().ActivateBody(BodyID(cons[j].a)); bi().ActivateBody(BodyID(cons[j].b)); remove_constraint(int(j)); }
		}
	}
}

// 땅 밑 지킴(D 기준 '통과 0'): 높이장은 겉면만 있어 질량 중심이 겉면 밑으로 간 몸체는 접촉을 잃고 끝없이 떨어진다.
// 땅은 속이 찬 반공간이다: 스텝 뒤 질량 중심이 지형 밑인 동적 몸체를 맨 아래 점이 겉면에 오게 올리고 아래 속도를 없앤다(에너지는 늘지 않는다, 올린 위치 에너지만큼 미세하게 는다)
float World::hf_height(double x, double y) const {   // (x, y)를 덮는 높이장(창 여럿이면 그중 하나, 경계는 같은 높이, A75)
	for (auto &kv : hfs) {
		const HF &f = kv.second; float o = -0.5f * f.cell * (f.n - 1); double u = (x - f.ox - o) / f.cell, v = (y - f.oy - o) / f.cell;
		if (!(u >= 0 && v >= 0 && u <= f.n - 1 && v <= f.n - 1)) continue;   // NaN도 건너뛴다(A157: NaN이 int로 바뀌어 배열 밖을 읽었다)
		int i = std::min(int(u), f.n - 2), j = std::min(int(v), f.n - 2); float a = float(u - i), b = float(v - j);
		auto H = [&](int jj, int ii) { return f.h[size_t(jj) * f.n + ii]; };
		return (1 - a) * (1 - b) * H(j, i) + a * (1 - b) * H(j, i + 1) + (1 - a) * b * H(j + 1, i) + a * b * H(j + 1, i + 1);
	}
	return -FLT_MAX;
}

// NaN 지킴(A157): 스텝 뒤 자세·속도가 유한하지 않은 동적 몸체는 스텝 전 자세로 되돌리고 멈춘다(그대로 두면 접촉으로 번지고 땅 밑 지킴이 배열 밖을 읽었다).
// shortcut: 원인(손을 아무렇게나 움직인 긴 실행에서 묶인 몸체 섬 하나가 한 스텝에 터진다)은 아직 못 찾았다. 셈은 nan_rescues, 0이 아니면 원인을 찾는다
void World::nan_guard(const BodyIDVector &act) {
	const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
	auto fin = [](Vec3 v) { return std::isfinite(v.GetX()) && std::isfinite(v.GetY()) && std::isfinite(v.GetZ()); };
	for (BodyID id : act) {
		Body *b = L.TryGetBody(id); if (!b || !b->IsDynamic()) continue;
		RVec3 p = b->GetPosition(); Quat q = b->GetRotation();
		if (fin(Vec3(p)) && fin(b->GetLinearVelocity()) && fin(b->GetAngularVelocity()) && std::isfinite(q.GetW()) && fin(q.GetXYZ())) continue;
		bi().SetPositionAndRotation(id, x_pre[id.GetIndex()], q_pre[id.GetIndex()], EActivation::DontActivate);
		b->SetLinearVelocity(Vec3::sZero()); b->SetAngularVelocity(Vec3::sZero()); b->ResetForce(); b->ResetTorque(); b->ResetSleepTimer(); bi().InvalidateContactCache(id); bi().DeactivateBody(id); ++nan_rescues;
	}
}

void World::ground_guard(const BodyIDVector &act) {
	if (hf_n == 0) return;
	const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
	for (BodyID id : act) {
		Body *b = L.TryGetBody(id); if (!b || !b->IsDynamic() || agent_ix[id.GetIndex()] >= 0) continue;
		RVec3 c = b->GetCenterOfMassPosition(); float h = hf_height(c.GetX(), c.GetY()); if (float(c.GetZ()) >= h) continue;
		float dz = h - b->GetWorldSpaceBounds().mMin.GetZ();
		bi().SetPosition(id, b->GetPosition() + RVec3(0, 0, dz), EActivation::DontActivate);
		Vec3 v = b->GetLinearVelocity(); if (v.GetZ() < 0) b->SetLinearVelocity(Vec3(v.GetX(), v.GetY(), 0));
		++ground_rescues;
	}
}

// 끼임 반복(A81, K03 D 정지 관통): light_mass보다 가벼운 동적 몸체가 이 스텝에 정적 몸체(땅·돌판)와 30배 넘게 무거운 동적 몸체 둘 다에 닿아 있으면
// 그 몸체(와 그 섬)의 속도·위치 반복을 60/30으로, 아니면 기본으로 되돌린다. 모든 가벼운 몸체에 늘리면 EXP03·EXP11의 결과가 바뀌었다(낀 경우만 고친다)
void World::squeeze_boost() {
	if (prm.light_mass <= 0 || !prm.squeeze_mode) return;
	const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
	std::map<uint32, std::pair<bool, float>> st;   // 가벼운 몸체 → (정적과 닿음, 닿은 동적 상대 가운데 가장 무거운 질량)
	for (auto &c : li) {
		float jn = 0; for (uint i = 0; i < c.mNumPoints; ++i) jn += c.mNonPenetrationLambda[i];
		if (!(jn > 0)) continue;
		const Body *a = L.TryGetBody(c.mBodyA), *b = L.TryGetBody(c.mBodyB); if (!a || !b) continue;
		for (int k = 0; k < 2; ++k) {
			const Body *x = k ? b : a, *y = k ? a : b; if (!x->IsDynamic()) continue;
			float mx = 1.0f / x->GetMotionProperties()->GetInverseMass(); if (mx >= prm.light_mass) continue;
			auto &e = st[x->GetID().GetIndexAndSequenceNumber()];
			if (y->IsStatic()) e.first = true;
			else if (y->IsDynamic()) e.second = std::max(e.second, 1.0f / y->GetMotionProperties()->GetInverseMass());
		}
	}
	std::fill(supported_ix.begin(), supported_ix.end(), 0);
	for (auto &kv : st) if (kv.second.first) supported_ix[BodyID(kv.first).GetIndex()] = 1;
	if (!(prm.squeeze_mode & 1)) return;
	std::vector<uint32> now_;
	for (auto &kv : st) { const Body *x = L.TryGetBody(BodyID(kv.first)); if (kv.second.first && kv.second.second >= 30.0f / x->GetMotionProperties()->GetInverseMass()) now_.push_back(kv.first); }
	std::sort(now_.begin(), now_.end());
	if (now_ == squeezed) return;
	for (uint32 id : squeezed) if (!std::binary_search(now_.begin(), now_.end(), id)) { Body *x = L.TryGetBody(BodyID(id)); if (x && x->IsDynamic()) { x->GetMotionProperties()->SetNumVelocityStepsOverride(0); x->GetMotionProperties()->SetNumPositionStepsOverride(0); } }
	for (uint32 id : now_) { Body *x = L.TryGetBody(BodyID(id)); x->GetMotionProperties()->SetNumVelocityStepsOverride(60); x->GetMotionProperties()->SetNumPositionStepsOverride(30); }
	squeezed = now_;
}
