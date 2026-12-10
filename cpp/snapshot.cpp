// 저장·복원(ARCHITECTURE 5절): 머리 + 몸체 표(인덱스 순) + 구속 표(Jolt 내부 순서) + 개체·사건 누적 + Jolt SaveState
#include "core.h"
#include <cstring>
#include <stdexcept>

static const uint32 FORMAT = 14;   // 13: 촉각 온도·마찰 자리·걷는 힘(A130), 14: 몸체 번호 매기기(A135)
std::string format_fingerprint() {
	return "origo-core f" + std::to_string(FORMAT) + " jolt " + std::to_string(JPH_VERSION_MAJOR) + "." + std::to_string(JPH_VERSION_MINOR) + "." + std::to_string(JPH_VERSION_PATCH) +
		"+contact_impulses built " __DATE__ " " __TIME__;
}

namespace {
struct Out {
	std::string s;
	template <class T> void put(const T &v) { s.append(reinterpret_cast<const char *>(&v), sizeof(T)); }
	template <class T> void vec(const std::vector<T> &v) { put(uint64(v.size())); s.append(reinterpret_cast<const char *>(v.data()), v.size() * sizeof(T)); }
	void str(const std::string &v) { put(uint64(v.size())); s += v; }
};
struct In {
	const std::string &s; size_t i = 0;
	template <class T> T get() { if (i + sizeof(T) > s.size()) throw std::runtime_error("snapshot truncated"); T v; std::memcpy(&v, s.data() + i, sizeof(T)); i += sizeof(T); return v; }
	template <class T> std::vector<T> vec() { uint64 n = get<uint64>(); std::vector<T> v(n); if (i + n * sizeof(T) > s.size()) throw std::runtime_error("snapshot truncated"); std::memcpy(v.data(), s.data() + i, n * sizeof(T)); i += n * sizeof(T); return v; }
	std::string str() { uint64 n = get<uint64>(); if (i + n > s.size()) throw std::runtime_error("snapshot truncated"); std::string v = s.substr(i, n); i += n; return v; }
};
}

std::string World::save() {
	Out o; o.put(FORMAT); o.str(format_fingerprint()); o.put(dt); o.put(tick); o.put(max_bodies); o.put(prm);
	std::vector<uint32> ids; for (auto &kv : bodies) ids.push_back(kv.first);
	std::sort(ids.begin(), ids.end(), [](uint32 a, uint32 b) { return BodyID(a).GetIndex() < BodyID(b).GetIndex(); });
	o.put(uint64(ids.size()));
	for (uint32 id : ids) {
		BodySpec &s = bodies[id]; RVec3 p; Quat q; bi().GetPositionAndRotation(BodyID(id), p, q);
		for (int k = 0; k < 3; ++k) s.pos[k] = p[k];
		s.rot[0] = q.GetW(); s.rot[1] = q.GetX(); s.rot[2] = q.GetY(); s.rot[3] = q.GetZ();
		o.put(s.id); o.put(s.kind); o.vec(s.p); o.put(s.motion); o.put(s.layer); o.put(s.friction); o.put(s.restitution); o.put(s.rolling);
		o.put(s.mass); o.put(s.inertia); o.put(s.allow_sleep); o.put(s.linear_cast); o.put(s.rev); o.put(s.object); o.put(s.group); o.put(s.sub); o.put(s.bind); o.put(s.upright); o.put(s.pos); o.put(s.rot);
	}
	o.put(uint64(cons.size()));
	for (auto &c : cons) {
		o.put(c.kind); o.put(c.a); o.put(c.b); o.vec(c.p); o.put(c.alive); o.put(c.fmax); o.put(c.tmax); o.put(c.agent); o.put(c.hand); o.put(c.bind);
		o.vec(std::vector<std::array<float, 6>>(c.win.begin(), c.win.end()));
	}
	std::vector<int> order;   // Jolt는 구속을 지울 때 마지막 것과 자리를 바꾼다. 복원은 이 순서로 더한다
	for (auto &r : ps->GetConstraints()) for (size_t h = 0; h < cons.size(); ++h) if (cons[h].alive && cons[h].c.GetPtr() == r.GetPtr()) order.push_back(int(h));
	o.vec(order);
	o.put(uint64(agents.size())); for (auto &a : agents) o.put(a);
	o.put(uint64(pairs.size()));
	for (auto &kv : pairs) { auto &s = kv.second; o.put(kv.first); o.put(s.start); o.put(s.quiet); o.put(s.jn); o.put(s.jwin); o.put(s.work); o.put(s.slip); o.put(s.v0); o.put(s.p); o.put(s.n); o.vec(std::vector<float>(s.win.begin(), s.win.end())); o.put(s.ida); o.put(s.idb); o.put(s.sent); o.put(s.j1); o.put(s.p1); o.put(s.n1); o.put(s.vrel); o.put(s.pose); }
	o.put(uint64(pending_torque.size())); for (auto &t : pending_torque) { o.put(t.first); Float3 f; t.second.StoreFloat3(&f); o.put(f); }
	o.vec(squeezed);
	o.vec(temp_ix); o.put(uint64(spot_ix.size())); for (auto &kv : spot_ix) { o.put(kv.first); o.put(kv.second); }   // 열 모듈은 50 스텝마다 보낸다: 복원 뒤 그때까지 상온을 느꼈다(A130)
	o.vec(push_force);   // 다음 제어 틱의 걷는 힘(동물): 제어 틱 끝에 걸어 둔다
	o.vec(seq_no); o.vec(free_ix); o.put(next_ix);
	StateRecorderImpl rec; ps->SaveState(rec, EStateRecorderState::All); o.str(rec.GetData());
	return o.s;
}

std::unique_ptr<World> World::restore(const std::string &bytes, int threads) {
	In in{bytes};
	if (in.get<uint32>() != FORMAT) throw std::runtime_error("snapshot format version mismatch");
	in.str();
	float dt = in.get<float>(); int64_t tick = in.get<int64_t>(); uint mb = in.get<uint>();
	auto w = std::make_unique<World>(dt, threads, mb); w->tick = tick; w->prm = in.get<Params>();
	uint64 nb = in.get<uint64>();
	for (uint64 i = 0; i < nb; ++i) {
		BodySpec s; s.id = in.get<uint32>(); s.kind = in.get<int>(); s.p = in.vec<float>(); s.motion = in.get<int>(); s.layer = in.get<int>(); s.friction = in.get<float>(); s.restitution = in.get<float>(); s.rolling = in.get<float>();
		s.mass = in.get<float>(); s.inertia = in.get<std::array<float, 9>>(); s.allow_sleep = in.get<bool>(); s.linear_cast = in.get<bool>(); s.rev = in.get<uint32>(); s.object = in.get<int64_t>(); s.group = in.get<int>(); s.sub = in.get<int>(); s.bind = in.get<int>(); s.upright = in.get<bool>();
		auto pos = in.get<std::array<double, 3>>(); auto rot = in.get<std::array<float, 4>>(); std::copy(pos.begin(), pos.end(), s.pos); std::copy(rot.begin(), rot.end(), s.rot);
		uint32 rev = s.rev; w->add_body(s, EActivation::Activate, true); w->bodies[s.id].rev = rev;
	}
	uint64 nc = in.get<uint64>(); w->cons.resize(nc);
	for (auto &c : w->cons) {
		c.kind = in.get<int>(); c.a = in.get<uint32>(); c.b = in.get<uint32>(); c.p = in.vec<float>(); c.alive = in.get<bool>(); c.fmax = in.get<float>(); c.tmax = in.get<float>(); c.agent = in.get<int>(); c.hand = in.get<int>(); c.bind = in.get<int>();
		for (auto &e : in.vec<std::array<float, 6>>()) c.win.push_back(e);
	}
	for (int h : in.vec<int>()) { auto &c = w->cons[h]; c.c = w->make_constraint(c); w->ps->AddConstraint(c.c); }
	uint64 na = in.get<uint64>(); for (uint64 i = 0; i < na; ++i) w->add_agent(in.get<Agent>());
	for (auto &a : w->agents) { float z = a.zoff; a.zoff = 0; if (z != 0) { auto *base = static_cast<SixDOFConstraint *>(w->cons[a.base].c.GetPtr()); base->SetTranslationLimits(Vec3(-FLT_MAX, -FLT_MAX, z), Vec3(FLT_MAX, FLT_MAX, z)); a.zoff = z; } }   // 구속 한계는 Jolt 상태에 없다: 저장한 z 이동을 그대로
	for (auto &kv : w->bodies) if (kv.second.bind != 0) w->refresh_inertia(kv.first);   // 묶인 몸체 하한(A113)
	for (auto &a : w->agents) for (int h = 0; h < 2; ++h) if (a.grip[h] >= 0) w->held_inertia_bound(w->cons[a.grip[h]].b, true);   // RestoreState 전에(속도만 되살린다)
	uint64 np = in.get<uint64>();
	for (uint64 i = 0; i < np; ++i) {
		uint64 key = in.get<uint64>(); PairState s; s.start = in.get<int64_t>(); s.quiet = in.get<int>(); s.jn = in.get<double>(); s.jwin = in.get<double>(); s.work = in.get<double>(); s.slip = in.get<double>(); s.v0 = in.get<double>();
		auto p = in.get<std::array<double, 3>>(), n = in.get<std::array<double, 3>>(); std::copy(p.begin(), p.end(), s.p); std::copy(n.begin(), n.end(), s.n);
		for (float x : in.vec<float>()) s.win.push_back(x);
		s.ida = in.get<uint32>(); s.idb = in.get<uint32>(); s.sent = in.get<bool>(); s.j1 = in.get<double>();
		auto p1 = in.get<std::array<double, 3>>(), n1 = in.get<std::array<double, 3>>(); std::copy(p1.begin(), p1.end(), s.p1); std::copy(n1.begin(), n1.end(), s.n1); auto vr = in.get<std::array<double, 3>>(); std::copy(vr.begin(), vr.end(), s.vrel); auto ps_ = in.get<std::array<double, 14>>(); std::copy(ps_.begin(), ps_.end(), s.pose);
		w->pairs[key] = s;
	}
	uint64 nt = in.get<uint64>(); for (uint64 i = 0; i < nt; ++i) { uint32 id = in.get<uint32>(); Float3 f = in.get<Float3>(); w->pending_torque.push_back({id, Vec3(f)}); }
	w->squeezed = in.vec<uint32>(); for (uint32 id : w->squeezed) { Body *x = w->ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(id)); if (x && x->IsDynamic()) { x->GetMotionProperties()->SetNumVelocityStepsOverride(60); x->GetMotionProperties()->SetNumPositionStepsOverride(30); } }
	w->temp_ix = in.vec<float>(); uint64 nsp = in.get<uint64>(); for (uint64 i = 0; i < nsp; ++i) { uint32 k = in.get<uint32>(); w->spot_ix[k] = in.get<std::array<float, 8>>(); }
	w->push_force = in.vec<std::pair<uint32, std::array<float, 6>>>();
	w->seq_no = in.vec<uint8>(); w->free_ix = in.vec<uint32>(); w->next_ix = in.get<uint32>();   // 몸체를 되살리며 매긴 값을 저장한 값으로 덮는다(지운 칸 순서·순번)
	StateRecorderImpl rec; std::string js = in.str(); rec.WriteBytes(js.data(), js.size()); rec.Rewind();
	if (!w->ps->RestoreState(rec)) throw std::runtime_error("Jolt RestoreState failed");
	return w;
}
