// advance(n)와 스텝 훅: 구동기(7.2절), 접촉 사건(3.1), 마찰 일(3.3), 쥐기 창 판정(3.5), 구름 저항(3.6), 촉각 칸
#include "core.h"
#include <chrono>
#include <cmath>
#include <stdexcept>

static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static Vec3 V(const float *a) { return Vec3(a[0], a[1], a[2]); }

void World::advance(int n) {
	if (n < 0) throw std::invalid_argument("advance: n must be >= 0");
	std::fill(touch.begin(), touch.end(), 0.0f); for (uint32 id : fwork_ids) fwork[BodyID(id).GetIndex()] = 0; fwork_ids.clear(); ev_start.clear(); ev_end.clear(); ev_release.clear();
	for (auto &a : agents) a.sat[0] = a.sat[1] = 0;
	steps_in_advance = n;
	BodyIDVector act;
	for (int s = 0; s < n; ++s) {
		double t0 = now();
		for (auto &pt : pending_torque) { Body *b = ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(pt.first)); if (b && b->IsActive()) b->AddTorque(pt.second); }
		pending_torque.clear();
		actuate();
		ps->GetActiveBodies(EBodyType::RigidBody, act);
		for (BodyID b : act) { const Body *x = ps->GetBodyLockInterfaceNoLock().TryGetBody(b); v_pre[b.GetIndex()] = x->GetLinearVelocity(); w_pre[b.GetIndex()] = x->GetAngularVelocity(); }
		double t1 = now();
		ps->Update(dt, 1, temp.get(), jobs.get());
		double t2 = now();
		++tick; hook();
		t_jolt += t2 - t1; t_hook += (t1 - t0) + (now() - t2);
	}
}

void World::actuate() {   // 개체 몸체는 잠들지 않는다(allow_sleep 끔). Body 포인터로 직접 읽고 쓴다
	const Vec3 g = ps->GetGravity(); const BodyLockInterfaceNoLock &L = ps->GetBodyLockInterfaceNoLock();
	for (auto &ag : agents) {
		Body *torso = L.TryGetBody(BodyID(ag.torso)); RMat44 T = torso->GetCenterOfMassTransform(); Quat qt = torso->GetRotation();
		Vec3 vt = torso->GetLinearVelocity();
		auto *base = static_cast<SixDOFConstraint *>(cons[ag.base].c.GetPtr());
		Vec3 vc = qt * Vec3(ag.cmd.v[0], ag.cmd.v[1], 0); float sp = vc.Length(); if (sp > ag.vmax) vc *= ag.vmax / sp;
		base->SetTargetVelocityCS(vc); base->SetTargetAngularVelocityCS(Vec3(0, 0, ag.cmd.v[2]));
		for (int h = 0; h < 2; ++h) {
			Body *hand = L.TryGetBody(BodyID(ag.hand[h])), *fore = L.TryGetBody(BodyID(ag.fore[h])), *upper = L.TryGetBody(BodyID(ag.upper[h]));
			RVec3 sh = T * V(ag.shoulder[h]);
			// 자기 팔 무게는 A가 받친다(근육이 팔을 드는 몫). 쥔 물체 무게는 받치지 않는다(3.5절)
			float m = 0; for (Body *l : {upper, fore, hand}) { float ml = 1.0f / l->GetMotionProperties()->GetInverseMass(); l->AddForce(-ml * g); m += ml; }
			torso->AddForce(m * g, sh);
			float s = std::clamp(ag.cmd.stiff[h], 0.0f, 1.0f);
			Vec3 x = Vec3(hand->GetCenterOfMassPosition() - T * V(ag.cmd.x[h])), v = hand->GetLinearVelocity();
			Vec3 vstar = vt + qt * V(ag.cmd.xv[h]);
			Vec3 F = s * (-prm.K * x + prm.D * (vstar - v)) + qt * V(ag.cmd.ff[h]);   // 감쇠도 강성 비율을 곱한다: s = 0이면 앞먹임 힘만 남는다
			float fn = F.Length(); if (fn > prm.Fmax) { F *= prm.Fmax / fn; ag.sat[h] = 1; }
			float P = F.Dot(v - vt); if (P > prm.Pmax) { F *= prm.Pmax / P; ag.sat[h] = 1; }
			hand->AddForce(F); torso->AddForce(-F, sh);   // 작용·반작용(A11)
			F.StoreFloat3(reinterpret_cast<Float3 *>(ag.force[h]));
			// 손목: 명시적 회전 PD 토크(J-10과 같은 이유로 구속 모터 대신), 토크 상한
			Quat qe = (qt * Quat(ag.cmd.q[h][1], ag.cmd.q[h][2], ag.cmd.q[h][3], ag.cmd.q[h][0]).Normalized()) * hand->GetRotation().Conjugated();
			if (qe.GetW() < 0) qe = -qe;
			Vec3 ax; float ang; qe.GetAxisAngle(ax, ang);
			float Imin = 1.0f / hand->GetMotionProperties()->GetInverseInertiaDiagonal().ReduceMax();
			float Dr = std::min(2.0f * std::sqrt(prm.Kr * Imin), 0.5f * Imin / dt);   // 명시적 감쇠가 dt에서 안정한 한도
			Vec3 tau = s * (prm.Kr * ang * ax - Dr * (hand->GetAngularVelocity() - fore->GetAngularVelocity()));
			float tn = tau.Length(); if (tn > prm.Tmax) tau *= prm.Tmax / tn;
			hand->AddTorque(tau); fore->AddTorque(-tau);
		}
	}
}

// 촉각 칸 번호(개체마다 96칸): 몸통 0~15(방위 8 × 위아래), 위팔 L·R 16~31, 아래팔 32~47(방위 4 × 위아래), 손 L 48~71, R 72~95(6면 × 2 × 2)
static int touch_cell(int part, Vec3 p, const BodySpec &s) {
	if (part == 0 || part <= 4) {
		int sectors = part == 0 ? 8 : 4; float a = std::atan2(p.GetY(), p.GetX()) + JPH_PI;
		int k = std::min(sectors - 1, int(a / (2 * JPH_PI) * sectors)), up = p.GetZ() > 0;
		static const int off[5] = {0, 16, 24, 32, 40};
		return off[part] + k * 2 + up;
	}
	float r[3] = {p.GetX() / s.p[0], p.GetY() / s.p[1], p.GetZ() / s.p[2]};
	int ax = 0; for (int i = 1; i < 3; ++i) if (std::fabs(r[i]) > std::fabs(r[ax])) ax = i;
	int face = ax * 2 + (r[ax] > 0), u = r[(ax + 1) % 3] > 0, v = r[(ax + 2) % 3] > 0;
	return (part == 5 ? 48 : 72) + face * 4 + u * 2 + v;
}

void World::hook() {
	double t0 = now();
	ps->GetContactManager().GetLastContactImpulses(li);
	t_read += now() - t0;
	struct Acc { uint32 a, b; double jn = 0, work = 0, slip = 0, vn = 0, p[3] = {0, 0, 0}, n[3] = {0, 0, 0}; };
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
		for (int k = 0; k < 3; ++k) { q.p[k] += jn * P[k]; q.n[k] += jn * n[k]; }
		add_fwork(A, 0.5 * w); add_fwork(B, 0.5 * w);
		// 촉각
		for (BodyID X : {A, B}) {
			int ag = agent_ix[X.GetIndex()]; if (ag < 0) continue;
			Vec3 loc = Vec3((X == A ? ba : bb)->GetCenterOfMassTransform().InversedRotationTranslation() * P);
			int cell = touch_cell(part_ix[X.GetIndex()], loc, bodies[X.GetIndexAndSequenceNumber()]);
			float *tc = &touch[(size_t(ag) * 96 + cell) * 2]; tc[0] += jn / dt; tc[1] += lt.Length() / dt;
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
	std::sort(step.begin(), step.end(), [](auto &x, auto &y) { return x.first < y.first; });
	// 접촉 사건 누적: 충격량 > 0인 첫 스텝이 시작, 3스텝 연속으로 없으면 끝
	size_t W = std::max<size_t>(1, size_t(std::lround(prm.grip_window / dt)));
	for (auto &kv : step) {
		Acc &q = kv.second; auto it = pairs.find(kv.first);
		if (it == pairs.end()) {
			PairState s; s.start = tick; s.v0 = q.vn / q.jn; it = pairs.emplace(kv.first, s).first;
			ev_start.insert(ev_start.end(), {double(tick), double(q.a), double(q.b), q.p[0] / q.jn, q.p[1] / q.jn, q.p[2] / q.jn, q.n[0] / q.jn, q.n[1] / q.jn, q.n[2] / q.jn, s.v0, q.jn});
		}
		PairState &s = it->second; s.quiet = 0; s.jn += q.jn; s.work += q.work; s.slip += q.slip * dt;
		for (int k = 0; k < 3; ++k) { s.p[k] += q.p[k]; s.n[k] += q.n[k]; }
		s.win.push_back(float(q.jn)); if (s.win.size() > W) s.win.pop_front();
		double ws = 0; for (float x : s.win) ws += x; s.jwin = std::max(s.jwin, ws);
	}
	for (auto it = pairs.begin(); it != pairs.end();) {
		if (std::binary_search(step.begin(), step.end(), std::pair<uint64, Acc>{it->first, Acc()}, [](auto &x, auto &y) { return x.first < y.first; })) { ++it; continue; }
		PairState &s = it->second; s.win.push_back(0); if (s.win.size() > W) s.win.pop_front();
		if (++s.quiet < 3) { ++it; continue; }
		double a = double(it->first >> 32), b = double(it->first & 0xffffffffu), j = s.jn > 0 ? s.jn : 1;
		ev_end.insert(ev_end.end(), {double(s.start), double(tick), a, b, s.jn, s.jwin, s.p[0] / j, s.p[1] / j, s.p[2] / j, s.n[0] / j, s.n[1] / j, s.n[2] / j, s.work, s.slip, s.v0});
		it = pairs.erase(it);
	}
	// 쥐기 창 판정(3.5절): 10 ms 창의 평균 힘·토크가 상한을 넘으면 그 스텝에 풀린다
	for (size_t k = 0; k < agents.size(); ++k) for (int h = 0; h < 2; ++h) {
		int g = agents[k].grip[h]; if (g < 0) continue;
		ConSpec &c = cons[g]; auto *fc = static_cast<FixedConstraint *>(c.c.GetPtr());
		Vec3 lp = fc->GetTotalLambdaPosition(), lr = fc->GetTotalLambdaRotation();
		c.win.push_back({lp.GetX(), lp.GetY(), lp.GetZ(), lr.GetX(), lr.GetY(), lr.GetZ()}); if (c.win.size() > W) c.win.pop_front();
		Vec3 sp = Vec3::sZero(), sr = Vec3::sZero(); for (auto &e : c.win) { sp += Vec3(e[0], e[1], e[2]); sr += Vec3(e[3], e[4], e[5]); }
		float span = float(W) * dt;
		if (sp.Length() / span > c.fmax || sr.Length() / span > c.tmax) release(int(k), h, 1);
	}
}
