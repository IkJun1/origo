// pybind11 경계: numpy 배열만 주고받는다. Python은 Jolt 객체를 만지지 않는다(1절)
#include "core.h"
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>
namespace py = pybind11;
using F32 = py::array_t<float, py::array::c_style | py::array::forcecast>;
using F64 = py::array_t<double, py::array::c_style | py::array::forcecast>;
using U32 = py::array_t<uint32, py::array::c_style | py::array::forcecast>;

static std::vector<float> vecf(const F32 &a) { return std::vector<float>(a.data(), a.data() + a.size()); }
static py::array_t<double> rows(const std::vector<double> &v, py::ssize_t cols) { py::array_t<double> o({py::ssize_t(v.size()) / cols, cols}); std::copy(v.begin(), v.end(), o.mutable_data()); return o; }

struct PyWorld {
	std::unique_ptr<World> w;
	PyWorld(float dt, int threads, uint max_bodies) : w(std::make_unique<World>(dt, threads, max_bodies)) {}
	explicit PyWorld(std::unique_ptr<World> x) : w(std::move(x)) {}
	uint32 add_body(int kind, F32 p, F64 pos, F32 rot, int motion, int layer, float mu, float e, float rolling, float mass, F32 inertia, bool allow_sleep, bool linear_cast, int64_t object, bool active) {
		BodySpec s; s.kind = kind; s.p = vecf(p); s.motion = motion; s.layer = layer; s.friction = mu; s.restitution = e; s.rolling = rolling; s.mass = mass;
		if (inertia.size() != 9 || pos.size() != 3 || rot.size() != 4) throw std::invalid_argument("pos(3), rot(4: w x y z), inertia(3x3)");
		std::copy(inertia.data(), inertia.data() + 9, s.inertia.begin()); std::copy(pos.data(), pos.data() + 3, s.pos); std::copy(rot.data(), rot.data() + 4, s.rot);
		s.allow_sleep = allow_sleep; s.linear_cast = linear_cast; s.object = object;
		return w->add_body(s, active ? EActivation::Activate : EActivation::DontActivate);
	}
	void set_shape(uint32 id, F32 hull, float mass, F32 inertia) { std::array<float, 9> I; std::copy(inertia.data(), inertia.data() + 9, I.begin()); w->set_shape(id, vecf(hull), mass, I); }
	py::array_t<float> triangles(uint32 id) { auto t = w->triangles(id); py::array_t<float> o({py::ssize_t(t.size() / 9), py::ssize_t(3), py::ssize_t(3)}); std::copy(t.begin(), t.end(), o.mutable_data()); return o; }
	int add_agent(uint32 torso, U32 up, U32 fo, U32 ha, int base, F32 shoulder) {
		Agent a; a.torso = torso; a.base = base;
		{ RVec3 c = w->bi().GetCenterOfMassPosition(BodyID(torso)); float h = w->hf_height(c.GetX(), c.GetY()); a.follow = h > -FLT_MAX; a.ground0 = a.follow ? h : 0.0f; }   // 지형 추종의 기준(A77)
		for (int h = 0; h < 2; ++h) { a.upper[h] = up.at(h); a.fore[h] = fo.at(h); a.hand[h] = ha.at(h); for (int k = 0; k < 3; ++k) a.shoulder[h][k] = shoulder.data()[h * 3 + k]; }
		return w->add_agent(a);
	}
	// 명령 한 행 31개: v(3) x(2x3) q(2x4: w x y z) xv(2x3) stiff(2) ff(2x3)
	void set_commands(F32 c) {
		if (c.ndim() != 2 || size_t(c.shape(0)) != w->agents.size() || c.shape(1) != 31) throw std::invalid_argument("commands: (n_agents, 31)");
		for (size_t k = 0; k < w->agents.size(); ++k) {
			const float *r = c.data() + k * 31; Command &m = w->agents[k].cmd;
			std::copy(r, r + 3, m.v); std::copy(r + 3, r + 9, &m.x[0][0]); std::copy(r + 9, r + 17, &m.q[0][0]); std::copy(r + 17, r + 23, &m.xv[0][0]); std::copy(r + 23, r + 25, m.stiff); std::copy(r + 25, r + 31, &m.ff[0][0]);
		}
	}
	py::dict advance(int n) {
		w->advance(n);
		py::dict d; d["start"] = rows(w->ev_start, 11); d["end"] = rows(w->ev_end, 15); d["release"] = rows(w->ev_release, 5); d["impact"] = rows(w->ev_impact, 30); d["pairs"] = rows(w->ev_pairs, 18);
		std::vector<uint32> fi = w->fwork_ids; std::sort(fi.begin(), fi.end());
		std::vector<double> fw; for (uint32 id : fi) fw.insert(fw.end(), {double(id), w->fwork[BodyID(id).GetIndex()]}); d["fwork"] = rows(fw, 2);
		py::array_t<float> t({py::ssize_t(w->agents.size()), py::ssize_t(TOUCH_FINE), py::ssize_t(4)}); float *tp = t.mutable_data();
		for (size_t i = 0; i < w->touch.size(); ++i) tp[i] = n > 0 ? w->touch[i] / n : 0.0f;   // 가는 칸의 스텝 평균(셋째: 힘 × 닿은 표면 온도, 넷째: 진동 제곱 평균)
		d["touch"] = t;
		py::array_t<float> te({py::ssize_t(w->agents.size()), py::ssize_t(2), py::ssize_t(2)}); float *tep = te.mutable_data();
		for (size_t k = 0; k < w->agents.size(); ++k) for (int h = 0; h < 2; ++h) for (int j = 0; j < 2; ++j) tep[k * 4 + h * 2 + j] = n > 0 ? w->agents[k].tens[h][j] / n : 0.0f;
		d["tension"] = te;
		py::array_t<uint8> s({py::ssize_t(w->agents.size()), py::ssize_t(2)}); for (size_t k = 0; k < w->agents.size(); ++k) for (int h = 0; h < 2; ++h) s.mutable_data()[k * 2 + h] = w->agents[k].sat[h];
		d["sat"] = s; return d;
	}
	// 자세(x y z qw qx qy qz, 몸체 원점), revision, 깨어 있음. out 배열(공유 메모리일 수 있음)에 바로 쓴다
	void poses_into(U32 ids, py::array_t<float> P, py::array_t<uint32> R, py::array_t<uint8> A) {
		auto p = P.mutable_unchecked<2>(); auto r = R.mutable_unchecked<1>(); auto a = A.mutable_unchecked<1>(); const uint32 *id = ids.data();
		for (py::ssize_t i = 0; i < ids.size(); ++i) {
			RVec3 x; Quat q; BodyID b(id[i]); w->bi().GetPositionAndRotation(b, x, q);
			float v[7] = {float(x.GetX()), float(x.GetY()), float(x.GetZ()), q.GetW(), q.GetX(), q.GetY(), q.GetZ()}; for (int k = 0; k < 7; ++k) p(i, k) = v[k];
			r(i) = w->bodies.at(id[i]).rev; a(i) = w->bi().IsActive(b);
		}
	}
	py::array_t<double> poses64(U32 ids) {   // 배정밀도 자세(E 검사·해시용)
		py::array_t<double> o({ids.size(), py::ssize_t(13)}); auto p = o.mutable_unchecked<2>();
		for (py::ssize_t i = 0; i < ids.size(); ++i) { BodyID b(ids.data()[i]); RVec3 x; Quat q; w->bi().GetPositionAndRotation(b, x, q); Vec3 v = w->bi().GetLinearVelocity(b), av = w->bi().GetAngularVelocity(b);
			double r[13] = {x.GetX(), x.GetY(), x.GetZ(), q.GetW(), q.GetX(), q.GetY(), q.GetZ(), v.GetX(), v.GetY(), v.GetZ(), av.GetX(), av.GetY(), av.GetZ()}; for (int k = 0; k < 13; ++k) p(i, k) = r[k]; }
		return o;
	}
	py::array_t<float> grip_info() {   // 개체 × 손 × (쥠, 창 평균 힘 xyz, 토크 xyz) 세계 좌표
		py::array_t<float> o({py::ssize_t(w->agents.size()), py::ssize_t(2), py::ssize_t(7)}); float *p = o.mutable_data(); std::fill(p, p + o.size(), 0.0f);
		for (size_t k = 0; k < w->agents.size(); ++k) for (int h = 0; h < 2; ++h) {
			int g = w->agents[k].grip[h]; if (g < 0) continue; auto &c = w->cons[g]; float *q = p + (k * 2 + h) * 7; q[0] = 1;
			float span = std::max<size_t>(1, c.win.size()) * w->dt; for (auto &e : c.win) for (int j = 0; j < 6; ++j) q[1 + j] += e[j] / span;
		}
		return o;
	}
	// 고유감각(7.1절, 몸통 기준·손 기준) 개체마다 57개: 몸통 속도(vx vy wz) 3, 어깨 q 2x4, 팔꿈치 2, 손목 q 2x4, 손 위치 2x3, 손 q 2x4, 손 속도 2x3,
	// 쥠 2, 쥐기 반력 2x3(손 기준), 반력 토크 2x3, 포화 2
	py::array_t<float> proprio() {
		World &W = *w; const BodyLockInterfaceNoLock &L = W.ps->GetBodyLockInterfaceNoLock();
		py::array_t<float> o({py::ssize_t(W.agents.size()), py::ssize_t(57)}); float *out = o.mutable_data();
		auto q4 = [](float *&p, Quat q) { *p++ = q.GetW(); *p++ = q.GetX(); *p++ = q.GetY(); *p++ = q.GetZ(); };
		auto v3 = [](float *&p, Vec3 v) { *p++ = v.GetX(); *p++ = v.GetY(); *p++ = v.GetZ(); };
		for (size_t k = 0; k < W.agents.size(); ++k) {
			Agent &a = W.agents[k]; float *p = out + k * 57;
			const Body *t = L.TryGetBody(BodyID(a.torso)); Quat qt = t->GetRotation(), qi = qt.Conjugated(); RVec3 pt = t->GetCenterOfMassPosition(); Vec3 vt = t->GetLinearVelocity();
			Vec3 vb = qi * vt; *p++ = vb.GetX(); *p++ = vb.GetY(); *p++ = t->GetAngularVelocity().GetZ();
			const Body *U[2], *F[2], *H[2]; for (int h = 0; h < 2; ++h) { U[h] = L.TryGetBody(BodyID(a.upper[h])); F[h] = L.TryGetBody(BodyID(a.fore[h])); H[h] = L.TryGetBody(BodyID(a.hand[h])); }
			for (int h = 0; h < 2; ++h) q4(p, qi * U[h]->GetRotation());
			for (int h = 0; h < 2; ++h) *p++ = std::acos(std::clamp((U[h]->GetRotation() * Vec3::sAxisZ()).Dot(F[h]->GetRotation() * Vec3::sAxisZ()), -1.0f, 1.0f));
			for (int h = 0; h < 2; ++h) q4(p, F[h]->GetRotation().Conjugated() * H[h]->GetRotation());
			for (int h = 0; h < 2; ++h) v3(p, qi * Vec3(H[h]->GetCenterOfMassPosition() - pt));
			for (int h = 0; h < 2; ++h) q4(p, qi * H[h]->GetRotation());
			for (int h = 0; h < 2; ++h) v3(p, qi * (H[h]->GetLinearVelocity() - vt));
			Vec3 gf[2], gt[2];
			for (int h = 0; h < 2; ++h) {
				int g = a.grip[h]; *p++ = g >= 0; gf[h] = gt[h] = Vec3::sZero(); if (g < 0) continue;
				auto &c = W.cons[g]; float span = std::max<size_t>(1, c.win.size()) * W.dt;
				for (auto &e : c.win) { gf[h] += Vec3(e[0], e[1], e[2]) / span; gt[h] += Vec3(e[3], e[4], e[5]) / span; }
			}
			for (int h = 0; h < 2; ++h) v3(p, H[h]->GetRotation().Conjugated() * gf[h]);
			for (int h = 0; h < 2; ++h) v3(p, H[h]->GetRotation().Conjugated() * gt[h]);
			for (int h = 0; h < 2; ++h) *p++ = a.sat[h];
		}
		return o;
	}
	std::vector<uint32> ids() const { std::vector<uint32> v; for (auto &kv : w->bodies) v.push_back(kv.first); std::sort(v.begin(), v.end(), [](uint32 a, uint32 b) { return BodyID(a).GetIndex() < BodyID(b).GetIndex(); }); return v; }
	py::dict spec(uint32 id) { auto &s = w->bodies.at(id); py::dict d; d["kind"] = s.kind; d["p"] = s.p; d["motion"] = s.motion; d["layer"] = s.layer; d["mass"] = s.mass; d["inertia"] = std::vector<float>(s.inertia.begin(), s.inertia.end()); d["rev"] = s.rev; d["object"] = s.object; d["rolling"] = s.rolling; d["friction"] = s.friction; d["restitution"] = s.restitution; d["allow_sleep"] = s.allow_sleep; d["linear_cast"] = s.linear_cast; return d; }
	py::dict timers() { py::dict d; d["jolt_s"] = w->t_jolt; d["hook_s"] = w->t_hook; d["read_s"] = w->t_read; return d; }
	void add_impulse(uint32 id, F32 J, F64 P) { w->bi().AddImpulse(BodyID(id), Vec3(J.at(0), J.at(1), J.at(2)), RVec3(P.at(0), P.at(1), P.at(2))); }
	// 광선 묶음(소리 가림, 닫힌 부피): 시작점 o, 끝점 e(세계). ignore의 몸체는 무시. 반환 (맞은 비율 0~1, 1 = 안 맞음), 맞은 몸체 id
	py::tuple cast_rays(F64 o, F64 e, U32 ignore) {
		size_t n = size_t(o.shape(0)); py::array_t<float> frac{py::ssize_t(n)}; py::array_t<uint32> hit{py::ssize_t(n)};
		std::vector<BodyID> ig; for (py::ssize_t i = 0; i < ignore.size(); ++i) ig.push_back(BodyID(ignore.data()[i]));
		struct F : public BodyFilter { const std::vector<BodyID> *ig; bool ShouldCollide(const BodyID &b) const override { for (auto &x : *ig) if (x == b) return false; return true; } } filt; filt.ig = &ig;
		const NarrowPhaseQuery &q = w->ps->GetNarrowPhaseQuery();
		for (size_t i = 0; i < n; ++i) {
			RVec3 a(o.data()[3 * i], o.data()[3 * i + 1], o.data()[3 * i + 2]); Vec3 d(float(e.data()[3 * i] - a.GetX()), float(e.data()[3 * i + 1] - a.GetY()), float(e.data()[3 * i + 2] - a.GetZ()));
			RRayCast ray(a, d); RayCastResult r;
			if (q.CastRay(ray, r, {}, {}, filt)) { frac.mutable_data()[i] = r.mFraction; hit.mutable_data()[i] = r.mBodyID.GetIndexAndSequenceNumber(); }
			else { frac.mutable_data()[i] = 1.0f; hit.mutable_data()[i] = 0xFFFFFFFFu; }
		}
		return py::make_tuple(frac, hit);
	}
	void set_mass_props(uint32 id, float mass, F32 inertia) {   // 형상은 그대로 질량·관성만(타서 가벼워진 물체). revision은 바뀌지 않는다
		BodySpec &s = w->bodies.at(id); if (s.motion != int(EMotionType::Dynamic)) return;
		s.mass = mass; std::copy(inertia.data(), inertia.data() + 9, s.inertia.begin());
		w->refresh_inertia(id);
	}
	void set_fluid(U32 ids, F32 P) {   // P: (n, 12) 수면 점, 법선, 물 속도, 밀도, 선형 항력, 회전 항력. 빈 배열이면 물에 닿은 몸체 없음
		if (P.ndim() != 2 || P.shape(1) != 12 || P.shape(0) != ids.size()) throw std::invalid_argument("set_fluid: P must be (n, 12)");
		w->fluid_ids.assign(ids.data(), ids.data() + ids.size()); w->fluid.resize(ids.size());
		for (py::ssize_t i = 0; i < ids.size(); ++i) for (int k = 0; k < 12; ++k) w->fluid[i][k] = P.data()[i * 12 + k];
	}
	py::array_t<double> submerged(U32 ids, F64 point, F64 normal) {   // 몸체마다 (형상 부피, 평면 아래 잠긴 부피) m³: 용기 수위(F02)
		py::array_t<double> o({py::ssize_t(ids.size()), py::ssize_t(2)}); const BodyLockInterfaceNoLock &L = w->ps->GetBodyLockInterfaceNoLock();
		RVec3 P(point.at(0), point.at(1), point.at(2)); Vec3 N = Vec3(float(normal.at(0)), float(normal.at(1)), float(normal.at(2))).NormalizedOr(Vec3::sAxisZ());
		for (py::ssize_t i = 0; i < ids.size(); ++i) {
			const Body *b = L.TryGetBody(BodyID(ids.data()[i])); float tv = 0, sv = 0; Vec3 c;
			if (b) b->GetSubmergedVolume(P, N, tv, sv, c);
			o.mutable_data()[2 * i] = tv; o.mutable_data()[2 * i + 1] = sv;
		}
		return o;
	}
	void push(uint32 id, F32 F, F64 P) { w->push_force.push_back({id, {F.at(0), F.at(1), F.at(2), float(P.at(0)), float(P.at(1)), float(P.at(2))}}); }   // clear_push까지 스텝마다 힘(시험 하중)
	void set_temps(U32 ids, F32 T) { for (py::ssize_t i = 0; i < ids.size(); ++i) w->temp_ix[BodyID(ids.data()[i]).GetIndex()] = T.data()[i]; }
	void set_spots(U32 ids, F32 S) {   // S: 몸체마다 (온도, a 3, b 3, 반지름). 반지름 ≤ 0이면 자리를 지운다(A128)
		if (S.ndim() != 2 || S.shape(0) != ids.size() || S.shape(1) != 8) throw std::invalid_argument("spots must be (n, 8)");
		for (py::ssize_t i = 0; i < ids.size(); ++i) { uint32 ix = BodyID(ids.data()[i]).GetIndex(); const float *v = S.data() + 8 * i;
			if (v[7] > 0) { std::array<float, 8> a; std::copy(v, v + 8, a.begin()); w->spot_ix[ix] = a; } else w->spot_ix.erase(ix); } }
	void set_velocity(uint32 id, F32 v, F32 a) { w->bi().SetLinearAndAngularVelocity(BodyID(id), Vec3(v.at(0), v.at(1), v.at(2)), Vec3(a.at(0), a.at(1), a.at(2))); }
	void add_velocity(uint32 id, F32 v) { w->bi().AddLinearVelocity(BodyID(id), Vec3(v.at(0), v.at(1), v.at(2))); }
	void activate_box(F64 lo, F64 hi) { w->bi().ActivateBodiesInAABox(AABox(Vec3(float(lo.at(0)), float(lo.at(1)), float(lo.at(2))), Vec3(float(hi.at(0)), float(hi.at(1)), float(hi.at(2)))), {}, {}); }
	void set_params(py::dict d) {
		Params &p = w->prm;
		for (auto kv : d) { std::string k = py::str(kv.first); float v = kv.second.cast<float>();
			if (k == "K") p.K = v; else if (k == "D") p.D = v; else if (k == "Fmax") p.Fmax = v; else if (k == "Pmax") p.Pmax = v; else if (k == "Kr") p.Kr = v; else if (k == "Tmax") p.Tmax = v;
			else if (k == "grip_F") p.grip_F = v; else if (k == "grip_T") p.grip_T = v; else if (k == "grip_reach") p.grip_reach = v; else if (k == "torso_force") p.torso_force = v; else if (k == "grip_window") p.grip_window = v; else if (k == "grip_mu") p.grip_mu = v; else if (k == "held_I") p.held_I = v; else if (k == "squat_rate") p.squat_rate = v; else if (k == "run") p.run = v; else if (k == "back") p.back = v; else if (k == "side") p.side = v; else if (k == "load_limit") p.load_limit = v; else if (k == "light_mass") p.light_mass = v; else if (k == "hold_k") p.hold_k = v; else if (k == "swivel_rate") p.swivel_rate = v; else if (k == "swivel_T") p.swivel_T = v; else if (k == "grip_break") p.grip_break = v; else if (k == "grip_fric") p.grip_fric = v; else if (k == "grip_long") p.grip_long = v; else if (k == "grip_round") p.grip_round = v; else if (k == "tone") p.tone = v; else if (k == "squeeze_mode") p.squeeze_mode = int(v);
			else if (k == "palm_z") p.palm[2] = v; else throw std::invalid_argument("unknown param " + k); }
	}
};

namespace swe { std::pair<int, double> step(double *, double *, double *, const double *, int, int, double, double, double, const bool[4], double); }

PYBIND11_MODULE(_core, m) {
	m.doc() = "origo C++ core: Jolt 5.6 + contact impulse patch";
	m.attr("FINGERPRINT") = format_fingerprint();
	// 지표수 한 갱신(water.cpp): h hu hv를 제자리에서 바꾼다(C 연속 float64, 쓰기 가능). (부분 스텝 수, 열린 경계로 나간 부피 m³)
	m.def("swe_step", [](py::array_t<double, py::array::c_style> h, py::array_t<double, py::array::c_style> hu, py::array_t<double, py::array::c_style> hv, F64 z,
	                     double cell, double n_man, double dt_total, std::array<bool, 4> open, double cfl) {
		if (h.ndim() != 2 || hu.ndim() != 2 || hv.ndim() != 2 || z.ndim() != 2) throw std::invalid_argument("swe_step: 2D arrays");
		int ny = int(h.shape(0)), nx = int(h.shape(1));
		for (auto *a : {&hu, &hv}) if (a->shape(0) != ny || a->shape(1) != nx) throw std::invalid_argument("swe_step: shape mismatch");
		if (z.shape(0) != ny || z.shape(1) != nx) throw std::invalid_argument("swe_step: shape mismatch");
		bool o[4] = {open[0], open[1], open[2], open[3]};
		return swe::step(h.mutable_data(), hu.mutable_data(), hv.mutable_data(), z.data(), ny, nx, cell, n_man, dt_total, o, cfl);
	});
	py::class_<PyWorld>(m, "World")
		.def(py::init<float, int, uint>(), py::arg("dt"), py::arg("threads"), py::arg("max_bodies") = 16384)
		.def("add_body", &PyWorld::add_body)
		.def("remove_body", [](PyWorld &s, uint32 id) { s.w->remove_body(id); })
		.def("set_shape", &PyWorld::set_shape).def("triangles", &PyWorld::triangles)
		.def("add_constraint", [](PyWorld &s, int kind, uint32 a, uint32 b, F32 p, float fmax, float tmax) { return s.w->add_constraint(kind, a, b, vecf(p), fmax, tmax); }, py::arg("kind"), py::arg("a"), py::arg("b"), py::arg("params"), py::arg("fmax") = 0, py::arg("tmax") = 0)
		.def("remove_constraint", [](PyWorld &s, int h) { s.w->remove_constraint(h); })
		.def("bind", [](PyWorld &s, uint32 a, uint32 b, F64 point, float fmax, float tmax, int group) {   // 감기 결합: 상한 있는 고정 구속(묶음 번호)
			int h = s.w->add_constraint(C_FIXED, a, b, {float(point.at(0)), float(point.at(1)), float(point.at(2))}, fmax, tmax); s.w->cons[h].bind = group; return h; })
		.def("glue", [](PyWorld &s, uint32 a, uint32 b, F64 point, F64 normal, float mu, float fmax, float tmax, int group) {   // 접착 이음(S06): 고정 구속, 당김·전단 상한(압축 상한 없음), normal은 a → b
			int h = s.w->add_constraint(C_GLUE, a, b, {float(point.at(0)), float(point.at(1)), float(point.at(2)), float(normal.at(0)), float(normal.at(1)), float(normal.at(2)), mu}, fmax, tmax); s.w->cons[h].bind = group; return h; })
		.def("elastic", [](PyWorld &s, uint32 a, uint32 b, F64 point, F64 axis, float k, float c, float fmax, float tmax, int group) {   // 휘는 막대 마디: 축(막대 방향) 둘레 비틀림은 고정, 굽힘 두 축은 회전 스프링, 상한(30 ms 창)을 넘으면 부러진다
			int h = s.w->add_constraint(C_ELASTIC, a, b, {float(point.at(0)), float(point.at(1)), float(point.at(2)), k, c, float(axis.at(0)), float(axis.at(1)), float(axis.at(2))}, fmax, tmax); s.w->cons[h].bind = group; return h; })
		.def("constraint_alive", [](PyWorld &s, int h) { return s.w->cons.at(h).alive; })
		.def("constraint_load", [](PyWorld &s, int h) {   // 묶음·접착 구속의 창(30 ms) 평균 힘·토크(세계, b에 건 쪽). 창이 비었으면 0
			auto &c = s.w->cons.at(h); std::array<double, 6> o{}; if (c.win.empty()) return o;
			for (auto &e : c.win) for (int i = 0; i < 6; ++i) o[i] += e[i];
			double span = double(c.win.size()) * s.w->dt; for (auto &x : o) x /= span; return o; })
		.def("add_agent", &PyWorld::add_agent).def("set_commands", &PyWorld::set_commands)
		.def("set_vmax", [](PyWorld &s, int k, float v) { s.w->agents.at(k).vmax = v; })
		.def("set_limp", [](PyWorld &s, int k, bool on) { s.w->agents.at(k).limp = on; })   // 의식 잃음·죽음: 구동기가 영 명령을 쓴다(B BP3·BP6)
		.def("take_work", [](PyWorld &s) { py::array_t<double> o({py::ssize_t(s.w->agents.size()), py::ssize_t(2)}); for (size_t k = 0; k < s.w->agents.size(); ++k) for (int h = 0; h < 2; ++h) { o.mutable_data()[k * 2 + h] = s.w->agents[k].work[h]; s.w->agents[k].work[h] = 0; } return o; })   // 손마다 양의 기계 일(J)을 꺼내고 비운다
		.def("set_cap", [](PyWorld &s, int k, int h, float c) { s.w->agents.at(k).cap[h] = c; })   // 손 힘·일률 상한 배율(피로·부상)
		.def("set_squat", [](PyWorld &s, int k, float d) { s.w->agents.at(k).squat = d; })   // 몸통을 낮출 목표 깊이(m, 0 = 서기). 코어가 squat_rate로 움직인다
		.def("speed_cap", [](PyWorld &s, int k) { auto &a = s.w->agents.at(k); return std::min(a.vmax, a.vlim); })   // 지금 이동 속도 상한(자세·비탈·짐)
		.def("squat_depth", [](PyWorld &s, int k) { return s.w->agents.at(k).depth; })
		.def("remove_last_agent", [](PyWorld &s) { s.w->remove_last_agent(); }).def("remove_agent", [](PyWorld &s, int k) { s.w->remove_agent(k); })
		.def("reshape", [](PyWorld &s, uint32 id, int kind, F32 p) { s.w->reshape(id, kind, vecf(p)); })
		.def("grip", [](PyWorld &s, int k, int h) { s.w->grip(k, h); }).def("release", [](PyWorld &s, int k, int h) { s.w->release(k, h, 0); })
		.def("gripped", [](PyWorld &s, int k, int h) -> int64_t { int g = s.w->agents.at(k).grip[h]; return g < 0 ? -1 : int64_t(s.w->cons[g].b); })
		.def("advance", &PyWorld::advance).def("poses_into", &PyWorld::poses_into).def("poses64", &PyWorld::poses64).def("grip_info", &PyWorld::grip_info).def("proprio", &PyWorld::proprio)
		.def("ids", &PyWorld::ids).def("spec", &PyWorld::spec).def("timers", &PyWorld::timers)
		.def("add_impulse", &PyWorld::add_impulse).def("set_velocity", &PyWorld::set_velocity).def("cast_rays", &PyWorld::cast_rays).def("set_mass_props", &PyWorld::set_mass_props).def("set_temps", &PyWorld::set_temps).def("set_spots", &PyWorld::set_spots).def("push", &PyWorld::push).def("clear_push", [](PyWorld &s) { s.w->push_force.clear(); }).def("set_fluid", &PyWorld::set_fluid).def("submerged", &PyWorld::submerged).def("add_velocity", &PyWorld::add_velocity).def("activate_box", &PyWorld::activate_box)
		.def("active_ids", [](PyWorld &s) { BodyIDVector v; s.w->ps->GetActiveBodies(EBodyType::RigidBody, v); py::array_t<uint32> o(py::ssize_t(v.size())); for (size_t i = 0; i < v.size(); ++i) o.mutable_data()[i] = v[i].GetIndexAndSequenceNumber(); std::sort(o.mutable_data(), o.mutable_data() + v.size()); return o; })
		.def("mass_props", [](PyWorld &s, uint32 id) {   // Jolt가 실제로 쓰는 질량과 질량 중심 기준 관성(로컬), 질량 중심(몸체 좌표)
			const Body *b = s.w->ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(id)); const MotionProperties *mp = b->GetMotionProperties();
			Mat44 Ii = mp->GetLocalSpaceInverseInertia(); Mat44 I = Ii.Inversed3x3(); py::array_t<double> o({py::ssize_t(3), py::ssize_t(3)});
			for (int r = 0; r < 3; ++r) for (int c = 0; c < 3; ++c) o.mutable_data()[r * 3 + c] = I(r, c);
			Vec3 com = b->GetShape()->GetCenterOfMass();
			return py::make_tuple(1.0 / mp->GetInverseMass(), o, std::vector<float>{com.GetX(), com.GetY(), com.GetZ()}); })
		.def("touch_cell", [](PyWorld &s, uint32 id, float x, float y, float z, float nx, float ny, float nz) { return s.w->touch_cell_of(id, x, y, z, nx, ny, nz); })
		.def("hand_forces", [](PyWorld &s) { py::array_t<float> o({py::ssize_t(s.w->agents.size()), py::ssize_t(2), py::ssize_t(3)}); for (size_t k = 0; k < s.w->agents.size(); ++k) std::copy(&s.w->agents[k].force[0][0], &s.w->agents[k].force[0][0] + 6, o.mutable_data() + k * 6); return o; })
		.def("set_rev", [](PyWorld &s, uint32 id, uint32 rev) { s.w->bodies.at(id).rev = rev; })   // 얼렸다가 되살린 몸체가 같은 revision을 갖게
		.def("set_group", [](PyWorld &s, uint32 id, int g, int sub) { s.w->set_group(id, g, sub); }, py::arg("id"), py::arg("g"), py::arg("sub") = 0)
		.def("set_upright", [](PyWorld &s, uint32 id, bool on) { s.w->bodies.at(id).upright = on; s.w->held_inertia(id, false); s.w->bi().ActivateBody(BodyID(id)); })   // 동물 몸(서 있음) ↔ 사체
		.def("group_bound", [](PyWorld &s, uint32 id, int g, int sub) { s.w->group_bound(id, g, sub); s.w->held_inertia_bound(id, g >= 0); })
		.def("set_bind", [](PyWorld &s, uint32 id, int bind) { BodySpec &b = s.w->bodies.at(id); b.bind = bind; s.w->bi().SetCollisionGroup(BodyID(id), s.w->make_group(b)); s.w->refresh_inertia(id); })   // 감기 묶음(0 = 없음)
		.def("set_pose", [](PyWorld &s, uint32 id, F64 x, F32 q) { s.w->bi().SetPositionAndRotation(BodyID(id), RVec3(x.at(0), x.at(1), x.at(2)), Quat(q.at(1), q.at(2), q.at(3), q.at(0)).Normalized(), EActivation::Activate); })
		.def("is_active", [](PyWorld &s, uint32 id) { return s.w->bi().IsActive(BodyID(id)); })
		.def("deactivate", [](PyWorld &s, uint32 id) { s.w->bi().DeactivateBody(BodyID(id)); })
		.def("optimize", [](PyWorld &s) { s.w->ps->OptimizeBroadPhase(); })
		.def("set_params", &PyWorld::set_params)
		.def("save", [](PyWorld &s) { return py::bytes(s.w->save()); })
		.def_static("restore", [](py::bytes b, int threads) { return new PyWorld(World::restore(std::string(b), threads)); })
		.def_property_readonly("tick", [](PyWorld &s) { return s.w->tick; })
		.def("solver_steps", [](PyWorld &s, int v, int p) { PhysicsSettings ps = s.w->ps->GetPhysicsSettings(); ps.mNumVelocitySteps = v; ps.mNumPositionSteps = p; s.w->ps->SetPhysicsSettings(ps); })   // 실험용
		.def_property_readonly("ground_rescues", [](PyWorld &s) { return s.w->ground_rescues; })
		.def_property_readonly("nan_rescues", [](PyWorld &s) { return s.w->nan_rescues; })
		.def("set_allow_sleep", [](PyWorld &s, uint32 id, bool on) { s.w->bodies.at(id).allow_sleep = on; Body *b = s.w->ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(id)); if (b) b->SetAllowSleeping(on); })   // 몸체 잠들 수 있음(죽은 동물, A85)
		.def("set_terrain", [](PyWorld &s, uint32 id, int j0, int i0, py::array_t<float, py::array::c_style | py::array::forcecast> v) { if (v.ndim() != 2) throw std::invalid_argument("set_terrain: 2D"); s.w->set_terrain(id, j0, i0, int(v.shape(0)), int(v.shape(1)), v.data()); })   // 파기(A89)
		.def("skip_ticks", [](PyWorld &s, int64_t n) { if (n < 0) throw std::invalid_argument("skip_ticks: n >= 0"); s.w->tick += n; })   // 빨리감기(P06): 물리 없이 시계만
		.def_property_readonly("dt", [](PyWorld &s) { return s.w->dt; })
		.def_property_readonly("n_agents", [](PyWorld &s) { return s.w->agents.size(); });
}
