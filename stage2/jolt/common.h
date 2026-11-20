// stage2 Jolt 벤치 공통부(버리는 코드). 장면 값은 inputs/(gen_inputs.py가 scenes.py에서 만든다)에서 읽는다.
#pragma once
#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Physics/PhysicsSettings.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/Physics/Collision/Shape/CapsuleShape.h>
#include <Jolt/Physics/Collision/Shape/ConvexHullShape.h>
#include <Jolt/Physics/Collision/Shape/HeightFieldShape.h>
#include <Jolt/Physics/Collision/Shape/RotatedTranslatedShape.h>
#include <Jolt/Physics/Collision/Shape/StaticCompoundShape.h>
#include <Jolt/Physics/Collision/ContactListener.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/StateRecorderImpl.h>
#include <Jolt/Physics/Constraints/FixedConstraint.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Constraints/SixDOFConstraint.h>
#include <Jolt/Physics/Constraints/PointConstraint.h>
#include <Jolt/Physics/Constraints/SwingTwistConstraint.h>
#include <Jolt/Physics/Constraints/ContactConstraintManager.h>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <memory>
#include <mutex>
#include <sstream>
#include <string>
#include <vector>

using namespace JPH;

#ifndef STAGE2_DIR
#define STAGE2_DIR ".."
#endif

namespace L { static constexpr ObjectLayer STATIC = 0, MOVING = 1, AGENT = 2, HELD = 3, NUM = 4; }

// 층: 개체 몸(AGENT)끼리는 부딪치지 않는다. 쥔 물체(HELD)는 개체 몸과 부딪치지 않는다(두 엔진 장면과 같음)
class OLPF : public ObjectLayerPairFilter {
public:
	bool ShouldCollide(ObjectLayer a, ObjectLayer b) const override {
		if (a == L::STATIC) return b != L::STATIC;
		if (b == L::STATIC) return true;
		if ((a == L::AGENT && b == L::AGENT) || (a == L::AGENT && b == L::HELD) || (a == L::HELD && b == L::AGENT)) return false;
		return true;
	}
};
class BPLI : public BroadPhaseLayerInterface {
public:
	uint GetNumBroadPhaseLayers() const override { return 2; }
	BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer l) const override { return BroadPhaseLayer(l == L::STATIC ? 0 : 1); }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
	const char *GetBroadPhaseLayerName(BroadPhaseLayer l) const override { return l.GetValue() == 0 ? "STATIC" : "MOVING"; }
#endif
};
class OVBPF : public ObjectVsBroadPhaseLayerFilter {
public:
	bool ShouldCollide(ObjectLayer a, BroadPhaseLayer b) const override { return !(a == L::STATIC && b.GetValue() == 0); }
};

inline void init_jolt() {
	static bool done = false;
	if (done) return;
	RegisterDefaultAllocator();
	Factory::sInstance = new Factory();
	RegisterTypes();
	done = true;
}

// 설정 변형: default = Jolt 기본값. tight = 침투 허용 0.5 mm(기본 2 cm는 정지 관통 기준 1 mm의 20배), 반발 최소 속도 0.01 m/s
struct Variant { std::string name; float slop = 0.02f, spec = 0.02f, min_rest_v = 1.0f; uint vel_steps = 10, pos_steps = 2; float convex_r = 0.05f; bool no_pair_cache = false; };
inline std::vector<Variant> variants() {
	Variant d; d.name = "default";
	Variant t; t.name = "tight"; t.slop = 0.0005f; t.min_rest_v = 0.01f; t.convex_r = 0.002f;
	Variant t2 = t; t2.name = "tight_iter20"; t2.vel_steps = 20; t2.pos_steps = 4;
	Variant t3 = t; t3.name = "tight_nocache"; t3.no_pair_cache = true;   // 몸체 쌍 접촉 캐시 끔(J-1 원인 확인, K1)
	return {d, t, t2, t3};
}

struct World {
	BPLI bpli; OVBPF ovbpf; OLPF olpf;
	std::unique_ptr<TempAllocatorImpl> temp;
	std::unique_ptr<JobSystem> jobs;
	std::unique_ptr<PhysicsSystem> ps;
	float dt = 0.002f;
	int threads = 1;
	World(float dt_, int threads_ = 1, const Variant *v = nullptr, uint max_bodies = 16384) : dt(dt_), threads(threads_) {
		init_jolt();
		temp = std::make_unique<TempAllocatorImpl>(256 * 1024 * 1024);
		if (threads <= 1) jobs = std::make_unique<JobSystemSingleThreaded>(cMaxPhysicsJobs);
		else jobs = std::make_unique<JobSystemThreadPool>(cMaxPhysicsJobs, cMaxPhysicsBarriers, threads - 1);   // 일꾼 threads-1 + 주 스레드
		ps = std::make_unique<PhysicsSystem>();
		ps->Init(max_bodies, 0, 65536, 65536, bpli, ovbpf, olpf);
		ps->SetGravity(Vec3(0, 0, -9.81f));
		if (v) {
			PhysicsSettings s = ps->GetPhysicsSettings();
			s.mPenetrationSlop = v->slop; s.mSpeculativeContactDistance = v->spec; s.mMinVelocityForRestitution = v->min_rest_v;
			s.mNumVelocitySteps = v->vel_steps; s.mNumPositionSteps = v->pos_steps;
			if (v->no_pair_cache) { s.mBodyPairCacheMaxDeltaPositionSq = 0.0f; s.mBodyPairCacheCosMaxDeltaRotationDiv2 = 1.0f; }
			ps->SetPhysicsSettings(s);
		}
	}
	BodyInterface &bi() { return ps->GetBodyInterfaceNoLock(); }
	void step(int collision_steps = 1) { ps->Update(dt, collision_steps, temp.get(), jobs.get()); }
};

inline float convex_radius(const Variant *v, Vec3 half) { float m = std::min(half.GetX(), std::min(half.GetY(), half.GetZ())); return std::min(v ? v->convex_r : 0.05f, 0.5f * m); }

inline BodyID add_box(World &w, Vec3 half, RVec3 pos, float rho, float mu, EMotionType mt = EMotionType::Dynamic, const Variant *v = nullptr, Quat q = Quat::sIdentity(), float e = 0.0f, ObjectLayer layer = L::MOVING) {
	BoxShapeSettings ss(half, convex_radius(v, half)); ss.SetDensity(rho);
	auto r = ss.Create();
	BodyCreationSettings bcs(r.Get(), pos, q, mt, mt == EMotionType::Static ? L::STATIC : layer);
	bcs.mFriction = mu; bcs.mRestitution = e;
	return w.bi().CreateAndAddBody(bcs, mt == EMotionType::Static ? EActivation::DontActivate : EActivation::Activate);
}
inline BodyID add_sphere(World &w, float r, RVec3 pos, float rho, float mu, float e = 0.0f, EMotionQuality mq = EMotionQuality::Discrete) {
	SphereShapeSettings ss(r); ss.SetDensity(rho);
	BodyCreationSettings bcs(ss.Create().Get(), pos, Quat::sIdentity(), EMotionType::Dynamic, L::MOVING);
	bcs.mFriction = mu; bcs.mRestitution = e; bcs.mMotionQuality = mq;
	return w.bi().CreateAndAddBody(bcs, EActivation::Activate);
}
inline BodyID add_hull(World &w, const std::vector<Vec3> &pts, RVec3 pos, float rho, float mu, EMotionType mt = EMotionType::Dynamic, float cr = 0.001f, ObjectLayer layer = L::MOVING) {
	Array<Vec3> a; for (const Vec3 &p : pts) a.push_back(p);
	ConvexHullShapeSettings ss(a, cr); ss.SetDensity(rho);
	auto r = ss.Create();
	if (r.HasError()) { fprintf(stderr, "hull error: %s\n", r.GetError().c_str()); return BodyID(); }
	BodyCreationSettings bcs(r.Get(), pos, Quat::sIdentity(), mt, mt == EMotionType::Static ? L::STATIC : layer);
	bcs.mFriction = mu;
	return w.bi().CreateAndAddBody(bcs, mt == EMotionType::Static ? EActivation::DontActivate : EActivation::Activate);
}
inline BodyID add_plane(World &w, float mu, float half = 50.0f) {   // 바닥: 두께 1 m 상자, 윗면 z = 0
	BoxShapeSettings ss(Vec3(half, half, 0.5f), 0.0f);
	BodyCreationSettings bcs(ss.Create().Get(), RVec3(0, 0, -0.5), Quat::sIdentity(), EMotionType::Static, L::STATIC);
	bcs.mFriction = mu;
	return w.bi().CreateAndAddBody(bcs, EActivation::DontActivate);
}

// 높이장: Jolt는 Y-up 로컬 좌표라 X축으로 +90도 돌려 Z-up 세계에 놓는다. heights[y][x], 격자 간격 cell, 중심이 원점
inline BodyID add_heightfield(World &w, const std::vector<float> &h, int n, float cell, float mu) {
	HeightFieldShapeSettings ss(h.data(), Vec3(-0.5f * cell * (n - 1), 0, -0.5f * cell * (n - 1)), Vec3(cell, 1, cell), n);
	ss.mBlockSize = 4;
	auto r = ss.Create();
	if (r.HasError()) { fprintf(stderr, "heightfield error: %s\n", r.GetError().c_str()); exit(1); }
	// 로컬 (x, h, y) -> 세계 (x, -?, ...): X축 +90도 회전은 로컬 Y를 세계 Z로, 로컬 Z를 세계 -Y로 보낸다. 그래서 로컬 z = -세계 y
	BodyCreationSettings bcs(r.Get(), RVec3::sZero(), Quat::sRotation(Vec3::sAxisX(), 0.5f * JPH_PI), EMotionType::Static, L::STATIC);
	bcs.mFriction = mu;
	return w.bi().CreateAndAddBody(bcs, EActivation::DontActivate);
}

// ---- 입력 ----
inline std::vector<std::vector<double>> read_rows(const std::string &name) {
	std::ifstream f(std::string(STAGE2_DIR) + "/jolt/inputs/" + name);
	if (!f) { fprintf(stderr, "missing input %s\n", name.c_str()); exit(1); }
	std::vector<std::vector<double>> rows; std::string line;
	while (std::getline(f, line)) { std::istringstream ss(line); std::vector<double> r; double x; while (ss >> x) r.push_back(x); if (!r.empty()) rows.push_back(r); }
	return rows;
}
inline std::vector<Vec3> read_points(const std::string &name) {
	std::vector<Vec3> p; for (auto &r : read_rows(name)) p.push_back(Vec3(float(r[0]), float(r[1]), float(r[2]))); return p;
}
struct Consts { double G, BOX, RHO, MU, INCLINE, BULLET_R, BULLET_V, PLATE_T, DROP_R, DROP_H, STEEL, PIT; };
inline Consts consts() { auto r = read_rows("consts.txt")[0]; return {r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11]}; }

// ---- 결과: 한 줄에 한 행(JSON) ----
struct Row {
	std::ostringstream s; bool first = true;
	template <class T> Row &kv(const std::string &k, T v) { s << (first ? "{" : ", ") << "\"" << k << "\": " << v; first = false; return *this; }
	Row &ks(const std::string &k, const std::string &v) { s << (first ? "{" : ", ") << "\"" << k << "\": \"" << v << "\""; first = false; return *this; }
	Row &kb(const std::string &k, bool v) { return kv(k, v ? "true" : "false"); }
	std::string str() const { return s.str() + "}"; }
};
struct Out {
	std::string name; std::vector<std::string> rows;
	explicit Out(std::string n) : name(std::move(n)) {}
	void add(const Row &r) { rows.push_back(r.str()); printf("%s\n", r.str().c_str()); fflush(stdout); }
	~Out() {
		std::ofstream f(std::string(STAGE2_DIR) + "/results/jolt/" + name + ".json");
		f << "{\"meta\": {\"engine\": \"jolt\", \"version\": \"5.6.0+contact_impulses.patch\"}, \"rows\": [\n";
		for (size_t i = 0; i < rows.size(); ++i) f << "  " << rows[i] << (i + 1 < rows.size() ? ",\n" : "\n");
		f << "]}\n";
	}
};
inline double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
inline const std::vector<float> &dts() { static std::vector<float> d{0.020f, 0.010f, 0.005f, 0.002f, 0.001f}; return d; }
