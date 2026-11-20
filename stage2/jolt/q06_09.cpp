// 질문 6(조각 추가 비용, 잠든 물체 유지, 받침 제거 우회), 8(평면 절단 100회 + 저장 -> 복원), 9(재현). 1.1절 기준.
#include "common.h"
#include <map>
#include <random>
#include <functional>
#include <Jolt/Physics/Collision/Shape/ConvexHullShape.h>

static void no_sleep(World &w, BodyID b) { BodyLockWrite lk(w.ps->GetBodyLockInterfaceNoLock(), b); lk.GetBody().SetAllowSleeping(false); }

static std::vector<std::vector<Vec3>> frag_hulls() {
	std::vector<std::vector<Vec3>> out;
	for (auto &r : read_rows("frag_hulls.txt")) { std::vector<Vec3> p; int n = int(r[0]); for (int i = 0; i < n; ++i) p.push_back(Vec3(float(r[1 + 3 * i]), float(r[2 + 3 * i]), float(r[3 + 3 * i]))); out.push_back(p); }
	return out;
}

// 몸체 상태 해시: 위치·회전·선속도·각속도(단정밀도 비트)
static uint64 state_hash(World &w, const std::vector<BodyID> &ids) {
	uint64 h = 1469598103934665603ull;
	auto mix = [&](const void *p, size_t n) { const unsigned char *c = (const unsigned char *)p; for (size_t i = 0; i < n; ++i) { h ^= c[i]; h *= 1099511628211ull; } };
	for (auto id : ids) {
		RVec3 p = w.bi().GetPosition(id); Quat q = w.bi().GetRotation(id); Vec3 v = w.bi().GetLinearVelocity(id), a = w.bi().GetAngularVelocity(id);
		float f[13] = {float(p.GetX()), float(p.GetY()), float(p.GetZ()), q.GetX(), q.GetY(), q.GetZ(), q.GetW(), v.GetX(), v.GetY(), v.GetZ(), a.GetX(), a.GetY(), a.GetZ()};
		mix(f, sizeof(f));
	}
	return h;
}

// ---- 질문 8: 볼록 점 집합을 평면으로 자른다(꼭짓점 + 교차하는 쌍의 교점 -> 엔진이 껍질을 만든다) ----
static void split_points(const std::vector<Vec3> &P, Vec3 n, float c, std::vector<Vec3> &A, std::vector<Vec3> &B) {
	for (auto &p : P) { float s = n.Dot(p) - c; if (s >= 0) A.push_back(p); if (s <= 0) B.push_back(p); }
	for (size_t i = 0; i < P.size(); ++i) for (size_t j = i + 1; j < P.size(); ++j) {
		float si = n.Dot(P[i]) - c, sj = n.Dot(P[j]) - c;
		if ((si > 0 && sj < 0) || (si < 0 && sj > 0)) { Vec3 x = P[i] + (P[j] - P[i]) * (si / (si - sj)); A.push_back(x); B.push_back(x); }
	}
}
struct Piece { std::vector<Vec3> local; std::vector<Vec3> hull_com; };   // local: 생성에 쓴 점(몸체 원점 기준, 복원용), hull_com: 엔진 껍질 꼭짓점(질량 중심 기준, 절단용)

static float HULL_CR = 0.001f, HULL_TOL = 1.0e-3f;   // Jolt 기본 허용 오차 1 mm. 인자 'exact'면 둥근 반지름 0, 허용 0.1 mm
static BodyCreationSettings hull_settings(const std::vector<Vec3> &local, RVec3 pos, float rho, float mu) {
	Array<Vec3> a; for (auto &p : local) a.push_back(p);
	ConvexHullShapeSettings ss(a, HULL_CR); ss.mHullTolerance = HULL_TOL; ss.SetDensity(rho);
	auto r = ss.Create(); if (r.HasError()) { fprintf(stderr, "hull: %s\n", r.GetError().c_str()); exit(1); }
	BodyCreationSettings bcs(r.Get(), pos, Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); bcs.mFriction = mu; bcs.mLinearDamping = 0; bcs.mAngularDamping = 0;
	return bcs;
}

int main(int argc, char **argv) {
	Consts C = consts();
	const float MU = float(C.MU), RHO = float(C.RHO);
	std::string only = argc > 1 ? argv[1] : "";
	bool exact = argc > 2 && std::string(argv[2]) == "exact";
	if (exact) { HULL_CR = 0.0f; HULL_TOL = 1.0e-4f; }   // 1e-6은 "Hull building failed"(단정밀도)
	if (only == "child9") {      // 다른 프로세스에서 질문 9 장면을 돌려 해시만 찍는다
		int th = argc > 2 ? atoi(argv[2]) : 1;
		World w(0.002f, th); std::vector<BodyID> ids{add_plane(w, MU)};   // 첫 판은 바닥을 해시에서 빼 부모와 달랐다
		for (auto &r : read_rows("pile.txt")) ids.push_back(r[0] == 0 ? add_box(w, Vec3(float(r[1]), float(r[1]), float(r[1])), RVec3(r[2], r[3], r[4]), RHO, MU) : add_sphere(w, float(r[1]), RVec3(r[2], r[3], r[4]), RHO, MU));
		for (int i = 0; i < 1000; ++i) w.step();
		printf("%016llx\n", (unsigned long long)state_hash(w, ids)); return 0;
	}
	if (only.empty() || only == "6") {
		Out o("q06_add_fragments");
		auto fh = frag_hulls();
		const float S = 0.05f, DT = 0.005f;
		for (int threads : {1, 8}) for (int n_sleep : {0, 1000, 5000}) {
			World w(DT, threads); add_plane(w, MU, 200);
			int n = n_sleep + 200, side = int(std::ceil(std::sqrt(double(n))));
			std::vector<BodyID> sl;
			for (int i = 0; i < n; ++i) { BodyID b = add_box(w, Vec3(S, S, S), RVec3((i % side) * 0.3, (i / side) * 0.3, S), RHO, MU); if (i >= n_sleep) no_sleep(w, b); else sl.push_back(b); }
			for (int i = 0; i < int(2.0f / DT); ++i) w.step();
			int k = 0;
			for (int nadd : {1, 10, 1, 10}) {
				int asleep0 = 0; for (auto b : sl) asleep0 += !w.bi().IsActive(b);
				double t0 = now();
				for (int j = 0; j < nadd; ++j, ++k) w.bi().CreateAndAddBody(hull_settings(fh[k % fh.size()], RVec3(-1 - 0.1 * (k % 10), 0.1 * (k / 10), 0.05), RHO, MU), EActivation::Activate);
				double ms_add = (now() - t0) * 1e3;
				t0 = now(); w.step(); double ms_step = (now() - t0) * 1e3;
				int asleep1 = 0; for (auto b : sl) asleep1 += !w.bi().IsActive(b);
				Row r; r.kv("threads", threads).kv("bodies", n).kv("added", nadd).kv("ms_add", ms_add).kv("ms_first_step", ms_step).kv("asleep_before", asleep0).kv("asleep_after", asleep1)
					.kb("ok", ms_add + ms_step <= 50 && asleep1 >= asleep0); o.add(r);
			}
		}
		// 받침 제거: 그대로면 위 상자가 깨지 않는다(질문 4). 우회: 지운 몸체의 AABB 둘레를 깨운다
		{
			World w(DT); add_plane(w, MU);
			BodyID A = add_box(w, Vec3(S, S, S), RVec3(-1, 0, S), RHO, MU), Bb = add_box(w, Vec3(S, S, S), RVec3(-1, 0, 3 * S), RHO, MU);
			for (int i = 0; i < int(3.0f / DT); ++i) w.step();
			AABox box = w.bi().GetTransformedShape(A).GetWorldSpaceBounds(); box.ExpandBy(Vec3::sReplicate(0.01f));
			w.bi().RemoveBody(A); w.bi().DestroyBody(A);
			w.bi().ActivateBodiesInAABox(box, {}, {});
			for (int i = 0; i < int(1.0f / DT); ++i) w.step();
			Row r; r.ks("test", "support_removed_then_activate_aabb").kv("B_z", w.bi().GetPosition(Bb).GetZ()).kb("ok", w.bi().GetPosition(Bb).GetZ() < 2 * S); o.add(r);
		}
	}
	if (only.empty() || only == "8") {
		Out o(exact ? "q08_cuts_exact" : "q08_cuts");
		const float DT = 0.002f;
		auto P0 = read_points("stone_cut0.txt");
		World w(DT); BodyID ground = add_plane(w, MU);
		std::map<uint32, Piece> rec;          // BodyID 값 -> 몸체 기준 꼭짓점
		auto add_piece = [&](World &ww, const std::vector<Vec3> &world_pts, Vec3 v, Vec3 om, RVec3 c_parent) {
			Vec3 c = Vec3::sZero(); for (auto &p : world_pts) c += p; c /= float(world_pts.size());
			std::vector<Vec3> loc; for (auto &p : world_pts) loc.push_back(p - c);
			BodyID id = ww.bi().CreateAndAddBody(hull_settings(loc, RVec3(c), RHO, MU), EActivation::Activate);
			Vec3 com = Vec3(ww.bi().GetCenterOfMassPosition(id));
			ww.bi().SetLinearAndAngularVelocity(id, v + om.Cross(com - Vec3(c_parent)), om);
			std::vector<Vec3> hc; const ConvexHullShape *sh = static_cast<const ConvexHullShape *>(ww.bi().GetShape(id).GetPtr());
			for (uint i = 0; i < sh->GetNumPoints(); ++i) hc.push_back(sh->GetPoint(i));
			rec[id.GetIndexAndSequenceNumber()] = {loc, hc};       // 첫 판은 모든 교점을 들고 다녀 점 수가 절단마다 불어나 메모리가 넘쳤다
			return id;
		};
		std::vector<Vec3> start; for (auto &p : P0) start.push_back(p + Vec3(0, 0, 0.08f));
		add_piece(w, start, Vec3::sZero(), Vec3::sZero(), RVec3::sZero());
		for (int i = 0; i < 500; ++i) w.step();
		auto mass_of = [&](BodyID id) { BodyLockRead lk(w.ps->GetBodyLockInterfaceNoLock(), id); return 1.0 / lk.GetBody().GetMotionProperties()->GetInverseMass(); };
		auto vol_of = [&](BodyID id) { return double(w.bi().GetShape(id)->GetVolume()); };
		double V0 = 0; for (auto &kv : rec) V0 += vol_of(BodyID(kv.first));
		std::mt19937 rng(0); std::normal_distribution<float> nd;
		std::vector<double> cut_ms; double worst_cut_vol = 0;
		for (int k = 0; k < 100; ++k) {
			uint32 big = 0; double bv = -1; for (auto &kv : rec) { double v = vol_of(BodyID(kv.first)); if (v > bv) { bv = v; big = kv.first; } }
			BodyID id(big); RMat44 T = w.bi().GetCenterOfMassTransform(id); RVec3 com = w.bi().GetCenterOfMassPosition(id);
			Vec3 v = w.bi().GetLinearVelocity(id), om = w.bi().GetAngularVelocity(id);
			double t0 = now();
			std::vector<Vec3> W; for (auto &p : rec[big].hull_com) W.push_back(Vec3(T * p));
			Vec3 n(nd(rng), nd(rng), nd(rng)); n = n.Normalized();
			std::vector<Vec3> A, B; split_points(W, n, n.Dot(Vec3(com)), A, B);
			w.bi().RemoveBody(id); w.bi().DestroyBody(id); rec.erase(big);
			BodyID a = add_piece(w, A, v, om, com), b = add_piece(w, B, v, om, com);
			cut_ms.push_back((now() - t0) * 1e3);
			worst_cut_vol = std::max(worst_cut_vol, std::fabs((vol_of(a) + vol_of(b)) / bv - 1));
			for (int i = 0; i < 25; ++i) w.step();
		}
		double V1 = 0, M1 = 0; for (auto &kv : rec) { V1 += vol_of(BodyID(kv.first)); M1 += mass_of(BodyID(kv.first)); }
		for (int i = 0; i < 500; ++i) w.step();
		std::vector<BodyID> ids{ground}; for (auto &kv : rec) ids.push_back(BodyID(kv.first));
		StateRecorderImpl saved; w.ps->SaveState(saved);
		for (int i = 0; i < 500; ++i) w.step();
		uint64 ref = state_hash(w, ids);
		// (가) 같은 시스템에 되돌림
		saved.Rewind(); bool ok_a = w.ps->RestoreState(saved);
		for (int i = 0; i < 500; ++i) w.step();
		uint64 ha = state_hash(w, ids);
		// (나) 새 시스템: 같은 BodyID로 몸체를 다시 만들고 상태를 읽음
		World w2(DT);
		{ BoxShapeSettings gs(Vec3(50, 50, 0.5f), 0.0f); BodyCreationSettings gb(gs.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC); gb.mFriction = MU;
		  Body *g = w2.bi().CreateBodyWithID(ground, gb); w2.bi().AddBody(g->GetID(), EActivation::DontActivate); }
		for (auto &kv : rec) { Body *b = w2.bi().CreateBodyWithID(BodyID(kv.first), hull_settings(kv.second.local, RVec3::sZero(), RHO, MU)); w2.bi().AddBody(b->GetID(), EActivation::Activate); }
		saved.Rewind(); bool ok_b = w2.ps->RestoreState(saved);
		for (int i = 0; i < 500; ++i) w2.step();
		uint64 hb = state_hash(w2, ids);
		std::sort(cut_ms.begin(), cut_ms.end());
		Row r; r.kv("cuts", 100).kv("pieces", rec.size()).kv("cut_ms_median", cut_ms[50]).kv("cut_ms_max", cut_ms.back()).kv("vol_rel_err_total", std::fabs(V1 / V0 - 1))
			.kv("vol_rel_err_worst_cut", worst_cut_vol).kv("mass_rel_err_engine", std::fabs(M1 / (V0 * RHO) - 1)).kv("state_bytes", saved.GetDataSize())
			.kb("restore_same_system_ok", ok_a).kb("restore_same_system_bitwise", ha == ref).kb("restore_new_system_ok", ok_b).kb("restore_new_system_bitwise", hb == ref)
			.kb("ok", ha == ref && hb == ref); o.add(r);
	}
	if (only.empty() || only == "9") {
		Out o("q09_repro");
		const float DT = 0.002f; const int N = 1000;
		auto pile = read_rows("pile.txt");
		struct Cfg { std::string name; int threads; int save_at; bool new_system; int change_at; };
		auto run = [&](const Cfg &c) -> uint64 {
			auto build = [&](World &w, std::vector<BodyID> &ids) {
				ids.push_back(add_plane(w, MU));
				for (auto &r : pile) ids.push_back(r[0] == 0 ? add_box(w, Vec3(float(r[1]), float(r[1]), float(r[1])), RVec3(r[2], r[3], r[4]), RHO, MU) : add_sphere(w, float(r[1]), RVec3(r[2], r[3], r[4]), RHO, MU));
			};
			auto w = std::make_unique<World>(DT, c.threads); std::vector<BodyID> ids; build(*w, ids);
			BodyID extra; bool has_extra = false;
			for (int i = 0; i < N; ++i) {
				if (i == c.change_at) { extra = add_box(*w, Vec3(0.03f, 0.02f, 0.01f), RVec3(0, 0, 1.5), RHO, MU); has_extra = true; ids.push_back(extra); }
				if (i == c.save_at) {
					StateRecorderImpl s; w->ps->SaveState(s);
					if (c.new_system) {
						auto w2 = std::make_unique<World>(DT, c.threads); std::vector<BodyID> ids2; build(*w2, ids2);
						if (has_extra) { BoxShapeSettings ss(Vec3(0.03f, 0.02f, 0.01f), 0.05f * 0 + std::min(0.05f, 0.005f)); ss.SetDensity(RHO); BodyCreationSettings b(ss.Create().Get(), RVec3(0, 0, 1.5), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); b.mFriction = MU; Body *bb = w2->bi().CreateBodyWithID(extra, b); w2->bi().AddBody(bb->GetID(), EActivation::Activate); }
						s.Rewind(); if (!w2->ps->RestoreState(s)) return 0;
						w = std::move(w2);
					} else {
						for (int j = 0; j < 7; ++j) w->step();      // 조금 더 간 뒤
						s.Rewind(); if (!w->ps->RestoreState(s)) return 0;   // 되돌린다
					}
				}
				w->step();
			}
			return state_hash(*w, ids);
		};
		uint64 ref = run({"ref", 1, -1, false, -1});
		double t0 = now(); run({"ref", 1, -1, false, -1}); double wall = now() - t0;
		std::vector<Cfg> cs = {{"rerun", 1, -1, false, -1}, {"threads 4", 4, -1, false, -1}, {"threads 8", 8, -1, false, -1},
			{"save/restore same system (rollback)", 1, N / 2, false, -1}, {"save/restore new system (CreateBodyWithID)", 1, N / 2, true, -1},
			{"threads 8 + save/restore new system", 8, N / 2, true, -1}};
		for (auto &c : cs) { uint64 h = run(c); Row r; r.ks("case", c.name).kv("hash", h).kb("equal", h == ref); if (c.name == "rerun") r.kv("rtf", 2.0 / wall); o.add(r); }
		uint64 refc = run({"change", 1, -1, false, N / 5});
		for (auto c : std::vector<Cfg>{{"change rerun", 1, -1, false, N / 5}, {"change + save/restore new system", 1, N / 2, true, N / 5}, {"change + threads 8", 8, -1, false, N / 5}}) {
			uint64 h = run(c); Row r; r.ks("case", c.name).kv("hash", h).kb("equal", h == refc); o.add(r);
		}
		for (int th : {1, 8}) {
			std::string cmd = std::string(argv[0]) + " child9 " + std::to_string(th);
			FILE *p = popen(cmd.c_str(), "r"); char buf[64] = {0}; fgets(buf, 64, p); pclose(p);
			char refs[32]; snprintf(refs, 32, "%016llx", (unsigned long long)ref);
			Row r; r.ks("case", "separate process threads " + std::to_string(th)).kb("equal", std::string(buf).substr(0, 16) == refs); o.add(r);
		}
	}
	return 0;
}
