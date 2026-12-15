// origo._core: 매 스텝 도는 일(ARCHITECTURE 4.3절). Jolt 객체는 이 모듈 밖으로 나가지 않는다.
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
#include <algorithm>
#include <Jolt/Physics/Collision/Shape/RotatedTranslatedShape.h>
#include <Jolt/Physics/Collision/Shape/StaticCompoundShape.h>
#include <Jolt/Physics/Collision/Shape/OffsetCenterOfMassShape.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/TransformedShape.h>
#include <Jolt/Physics/StateRecorderImpl.h>
#include <Jolt/Physics/Constraints/FixedConstraint.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Constraints/PointConstraint.h>
#include <Jolt/Physics/Constraints/SixDOFConstraint.h>
#include <Jolt/Physics/Constraints/ContactConstraintManager.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/ContactListener.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <array>
#include <deque>
#include <map>
#include <memory>
#include <string>
#include <vector>

using namespace JPH;

namespace L { static constexpr ObjectLayer STATIC = 0, MOVING = 1, AGENT = 2, NUM = 3; }   // 개체 몸끼리는 부딪치지 않는다

// 몸체 표의 한 행(5절): 같은 몸체를 같은 ID로 다시 만드는 데 필요한 전부
enum Kind : int { BOX = 0, SPHERE = 1, CAPSULE = 2, HULL = 3, HEIGHTFIELD = 4, COMPOUND = 5 };
struct BodySpec {
	uint32 id = 0; int kind = 0; std::vector<float> p;     // 형상 인자: box(hx hy hz r) sphere(r) capsule(반길이 r [z 중심 이동], 축 = 로컬 z, 질량 중심은 몸체 원점) hull(r, 점...) heightfield(n cell 높이...) compound(r, 부품 수, [점 수, 점...]...: 볼록 부품 여럿, 용기)
	int motion = 2; int layer = L::MOVING; float friction = 0.5f, restitution = 0.0f, rolling = 0.0f;
	float mass = 0; std::array<float, 9> inertia{};          // 질량 중심 기준 관성(외부에서 계산해 덮어씀, A1)
	bool allow_sleep = true, linear_cast = false; uint32 rev = 0; int64_t object = -1; int group = -1, sub = 0, bind = 0; bool upright = false;   // upright: 기울지 않는다(이동 셋 + z축 회전만, 동물 몸, G03)   // group: 개체 번호, sub 0 = 몸, 1 = 쥔 물체. bind: 감기 묶음 번호(같은 묶음끼리 부딪치지 않는다, 쥐어도 유지)
	double pos[3] = {0, 0, 0}; float rot[4] = {1, 0, 0, 0}; // 만들 때 자세(w x y z). 저장 때 현재 자세로 갱신
};
// 구속 표의 한 행. 설정은 몸체 질량 중심 좌표로 바꿔 둔다(복원 때 같은 구속이 된다)
enum CKind : int { C_FIXED = 0, C_POINT = 1, C_HINGE = 2, C_BASE = 3, C_ELASTIC = 4, C_GLUE = 5 };   // GLUE: 고정 구속 + 접착 상한(당김·전단만, 압축은 상한 없음, S06)   // ELASTIC: 이동 고정 + 회전 스프링(휘는 막대 마디, S01)
struct ConSpec {
	int kind = 0; uint32 a = 0, b = 0; std::vector<float> p; bool alive = true;
	float fmax = 0, tmax = 0; int agent = -1, hand = -1;   // 쥐기: 유지 상한(창 평균), 누구의 손
	int bind = -1;                                          // 묶음 번호(감기 결합, 같은 번호의 구속은 함께 풀린다)
	std::deque<std::array<float, 6>> win;                  // 쥐기 창 버퍼(스텝별 위치·회전 충격량)
	Ref<Constraint> c;
};
struct Command {   // 제어 틱마다 바뀌는 구동기 명령(몸통 기준 좌표)
	float v[3] = {0, 0, 0};                                 // 몸통 목표 속도 vx vy (몸 기준), 회전 속도
	float x[2][3] = {}, q[2][4] = {{1, 0, 0, 0}, {1, 0, 0, 0}}, xv[2][3] = {}, stiff[2] = {0, 0}, ff[2][3] = {};
};
constexpr int TOUCH_FINE = 384;   // 촉각 가는 칸(개체마다): 몸통·팔 거친 칸 48 × 6 + 손 거친 칸 48 × 2
struct Agent {
	uint32 torso, upper[2], fore[2], hand[2]; int base = -1; int grip[2] = {-1, -1};
	float shoulder[2][3];                                   // 어깨 점(몸통 몸체 좌표)
	float vmax = 5.0f, vlim = 5.0f; float depth = 0, squat = 0;   // vmax: 자세 상한(B 쪽 몸, 서기 = 달리기 5 m/s, 쪼그림 0.3), vlim: 비탈·짐 상한(I05, A82)
	         // 쪼그리기(M9): 몸통을 지금 depth만큼 낮췄고 squat까지 squat_rate로 간다
	float ground0 = 0, zoff = 0, zterr = 0; bool follow = false;   // 지형 추종(A77): 만들 때 땅 높이, 지금 건 z 이동(땅 차이 − depth), 마지막 땅 차이(높이장 밖이면 그대로 쓴다)
	Command cmd; uint8 sat[2] = {0, 0}; float force[2][3] = {};   // force: 마지막 스텝에 손에 건 힘(세계)
	float vprev[3] = {}, wprev[3] = {}, rest_x[2][3] = {}, rest_q[2][4] = {{1, 0, 0, 0}, {1, 0, 0, 0}}; uint8 rest_on[2] = {0, 0};   // 몸통 지난 스텝 속도(따라 들기), 근긴장이 잡은 손 자리·자세(몸통 기준, A124)
	float sw_phi[2] = {0, 0}; uint8 sw_has[2] = {0, 0};   // 지난 스텝 팔꿈치 돌림 각과 그 값이 있는가(A128: 돌림 속도 = 각 차분)
	uint8 hold = 0; float hold_p[3] = {};   // 선 자리 지키기(A112): 이동 명령이 0일 때 잡은 몸통 x, y, yaw
	double work[2] = {0, 0}; uint8 limp = 0; float cap[2] = {1, 1}; float tens[2][2] = {};   // tens: 손마다 이번 advance의 Σ 구동 힘 |F|(N), Σ 손목 토크 |τ|(N·m)(근육 긴장, B 사람 사양)   // work: 손마다 구동기가 한 양의 기계 일(J, take_work가 비운다, 생리 B BP1). limp: 의식 잃음·죽음(명령을 영으로 본다). cap: 손마다 힘·일률 상한 배율(피로·부상 BM5·BM6)
};
struct BodyPart { int agent = -1, part = -1; };              // part: 0 몸통, 1·2 위팔 L·R, 3·4 아래팔, 5·6 손
struct PairState {     // 접촉 사건 누적(3.1절)
	int64_t start = 0; int quiet = 0; double jn = 0, jwin = 0, work = 0, slip = 0, v0 = 0;
	double p[3] = {0, 0, 0}, n[3] = {0, 0, 0}; std::deque<float> win;
	uint32 ida = 0, idb = 0; bool sent = false; double j1 = 0, p1[3] = {0, 0, 0}, n1[3] = {0, 0, 0}, vrel[3] = {0, 0, 0}, pose[14] = {};   // pose: 시작 스텝의 두 몸체 원점·자세(w x y z)   // 충돌: 첫 10 ms 창(S02 입력)
	double adv_jn = 0, adv_work = 0, adv_slip = 0, adv_p[3] = {0, 0, 0}, adv_n[3] = {0, 0, 0}, adv_S[6] = {}; int adv_steps = 0;   // adv_S: Σ v_t v_tᵀ dt(미끄럼 축)   // 이번 advance 요약(절단·열 입력)
};
struct Params {        // 7.3절 값 중 코어가 쓰는 것(Python이 넣는다)
	float K = 3000, D = 110, Fmax = 300, Pmax = 500, Kr = 60, Tmax = 30, grip_F = 300, grip_T = 15, grip_reach = 0.005f, torso_force = 800, grip_window = 0.030f, grip_mu = 0.8f, held_I = 1e-4f, squat_rate = 0.7f, run = 5.0f, back = 0.6f, side = 0.7f, load_limit = 40.0f, light_mass = 0.01f, hold_k = 5.0f, swivel_rate = 2.0f, swivel_T = 10.0f, grip_break = 600, grip_fric = 200, grip_long = 0.35f, grip_round = 0.25f, tone = 0.3f;   // back·side: 뒷걸음·옆걸음 속도 상한의 앞 상한 대비 몫(A153, 사이 방향은 타원)   // grip_round: 자루로 볼 단면의 둥근 정도(단면 두 축 2차 모멘트의 작은/큰, A128. 0.25 = 폭 대 두께 2:1)   // tone: 기본 근긴장(A124). 명령 강성이 이보다 낮으면 모자란 몫으로 손을 몸통 기준 그 자리에 잡는다.   // 길쭉한 물체 쥐기(A123): 감싼 손이 버티는 힘(N), 축 방향 마찰 한계(N), 길쭉함 문턱(가장 작은 관성/가운데).   // 위팔 비틀림(팔꿈치 돌림, A122): 팔꿈치를 되돌리는 속도 이득(1/s)·그 근긴장 토크 상한(N·m). hold_k: 선 자리 되돌리는 속도 이득(1/s, 0이면 속도만 0, A112)
	int squeeze_mode = 3;   // squeeze_mode: 1 = 낀 몸체 반복 60/30, 2 = 땅에 받친 가벼운 몸체 쪽 질량비 10 상한(충격 전파), 3 = 둘 다   // light_mass: 이보다 가벼운 동적 몸체의 섬은 반복 60/30(A81)
	float palm[3] = {0, 0, -0.08f};                         // 손바닥 면 중심(손 몸체 좌표)
};

// 개체 몸(sub 0)은 같은 개체의 몸·쥔 물체와 부딪치지 않는다(3.5절). 같은 개체가 두 손에 쥔 물체끼리는 부딪친다(몸돌 치기)
struct AgentGroupFilter : public GroupFilter {
	bool CanCollide(const CollisionGroup &a, const CollisionGroup &b) const override {
		// 부분 무리 번호 = 묶음 번호 << 2 | 쥠(0 몸, 1 쥔 물체). 같은 묶음은 부딪치지 않고, 그 밖은 개체 무리 규칙(A27)
		uint32 sa = a.GetSubGroupID(), sb = b.GetSubGroupID();
		if ((sa >> 2) != 0 && (sa >> 2) == (sb >> 2)) return false;
		return a.GetGroupID() == CollisionGroup::cInvalidGroup || b.GetGroupID() == CollisionGroup::cInvalidGroup || a.GetGroupID() != b.GetGroupID() || ((sa & 3) != 0 && (sb & 3) != 0); }
};
// 충격 전파(A81): 지난 스텝에 정적 몸체(땅)에 닿은 가벼운 몸체는 땅에 받쳐 있다고 보고, 그것과 무거운 동적 몸체의 접촉에서만
// 무거운 쪽 역질량을 키워 실효 질량비를 10으로 둔다(Guendelman 2003의 충격 전파와 같은 생각). 땅에 닿지 않은 접촉(도구·조각·묶인 끈)은 그대로다
struct SqueezeListener : public ContactListener {
	const std::vector<uint8> *supported = nullptr; const int *mode = nullptr;
	void limit(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &cs) const {
		if (!(*mode & 2) || !a.IsDynamic() || !b.IsDynamic()) return;
		bool sa = (*supported)[a.GetID().GetIndex()], sb = (*supported)[b.GetID().GetIndex()]; if (!sa && !sb) return;
		float ia = a.GetMotionProperties()->GetInverseMass(), ib = b.GetMotionProperties()->GetInverseMass(); if (ia <= 0 || ib <= 0) return;
		float nz = m.mWorldSpaceNormal.GetZ();                    // a → b 법선. 누르는 것은 위에 있는 무거운 몸체뿐(옆에 닿은 것은 끼임이 아니다)
		if (sa && ia > 10 * ib && nz > 0.5f) { float k = ia / (10 * ib); cs.mInvMassScale2 = k; cs.mInvInertiaScale2 = k; }        // a가 가볍고 받쳐 있고 b(무거움)가 위에서 누른다
		else if (sb && ib > 10 * ia && nz < -0.5f) { float k = ib / (10 * ia); cs.mInvMassScale1 = k; cs.mInvInertiaScale1 = k; }
	}
	void OnContactAdded(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &cs) override { limit(a, b, m, cs); }
	void OnContactPersisted(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &cs) override { limit(a, b, m, cs); }
};
struct World {
	SqueezeListener squeeze_listener; std::vector<uint8> supported_ix;   // 인덱스별: 지난 스텝 정적 몸체에 닿은 가벼운 동적 몸체
	Ref<AgentGroupFilter> group_filter;   // init_jolt 뒤에 만든다(Jolt 할당자)
	void set_group(uint32 id, int g, int sub = 0);
	CollisionGroup make_group(const BodySpec &s) const;
	static EAllowedDOFs dofs(const BodySpec &s) { return s.upright ? EAllowedDOFs::TranslationX | EAllowedDOFs::TranslationY | EAllowedDOFs::TranslationZ | EAllowedDOFs::RotationZ : EAllowedDOFs::All; }
	void group_bound(uint32 id, int g, int sub);   // 그 몸체와 같은 감기 묶음 전부에 개체 무리를 준다(쥔 도구에 묶인 날이 몸과 부딪치지 않게)
	struct BPLI : public BroadPhaseLayerInterface {
		uint GetNumBroadPhaseLayers() const override { return 2; }
		BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer l) const override { return BroadPhaseLayer(l == L::STATIC ? 0 : 1); }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
		const char *GetBroadPhaseLayerName(BroadPhaseLayer l) const override { return l.GetValue() == 0 ? "STATIC" : "MOVING"; }
#endif
	} bpli;
	struct OVBPF : public ObjectVsBroadPhaseLayerFilter {
		bool ShouldCollide(ObjectLayer a, BroadPhaseLayer b) const override { return !(a == L::STATIC && b.GetValue() == 0); }
	} ovbpf;
	struct OLPF : public ObjectLayerPairFilter {
		bool ShouldCollide(ObjectLayer a, ObjectLayer b) const override { return !(a == L::STATIC && b == L::STATIC) && !(a == L::AGENT && b == L::AGENT); }
	} olpf;
	std::unique_ptr<TempAllocatorImpl> temp; std::unique_ptr<JobSystem> jobs; std::unique_ptr<PhysicsSystem> ps;
	float dt; int threads; uint max_bodies; int64_t tick = 0; Params prm;
	std::map<uint32, BodySpec> bodies;                     // 열쇠 = 몸체 번호(인덱스·순번)
	std::vector<ConSpec> cons; std::vector<Agent> agents; std::map<uint32, BodyPart> parts;
	std::map<uint64, PairState> pairs;                      // 열쇠 = (작은 인덱스 << 32) | 큰 인덱스
	std::vector<double> fwork; std::vector<uint32> fwork_ids; // 몸체 인덱스별 마찰 일 누적(다음 advance가 비움)
	std::vector<uint8> motion_ix; std::vector<float> rolling_ix; std::vector<int> agent_ix, part_ix;   // 훅이 쓰는 인덱스별 표(지도 검색을 피한다)
	std::vector<std::pair<uint32, std::array<float, 6>>> push_force;   // clear_push까지 스텝마다 거는 힘(힘 3, 점 3): 시험 하중. World.control_tick이 제어 틱 끝에 비운다(한 제어 틱에 advance가 여러 번일 수 있다)
	std::vector<std::pair<uint32, Vec3>> pending_torque;    // 구름 저항: 이 스텝 충격량으로 계산해 다음 스텝에 건다
	std::vector<Vec3> v_pre, w_pre;                          // 스텝 직전 속도(접근 속도용, 인덱스별)
	std::vector<RVec3> x_pre; std::vector<Quat> q_pre;      // 스텝 직전 자세(NaN 지킴, A157)
	std::vector<float> touch;                                // 개체마다 384칸 × (법선 힘, 접선 힘, 법선 힘 × 상대 표면 온도, 진동 (2차 차분 법선 힘)²) 합(B BD6: 칸 수가 아니라 접촉점 수에 비례)
	std::vector<float> vib_cur, vib_v, vib_p1, vib_p2; std::vector<int> vib_n, vib_cell;   // vib_cur: 칸마다 이번 스텝 법선 힘. 나머지는 부위(개체 × 7)마다: 이번 스텝 닿은 상대 속도 합(3)·수, 앞·앞앞 스텝 상대 속도(3), 진동을 둘 칸
	void touch_reset() { size_t m = agents.size() * TOUCH_FINE, q = agents.size() * 7; touch.assign(m * 4, 0.0f); vib_cur.assign(m, 0.0f); vib_v.assign(q * 3, 0.0f); vib_p1.assign(q * 3, 0.0f); vib_p2.assign(q * 3, 0.0f); vib_n.assign(q, 0); vib_cell.assign(q, -1); }
	std::vector<uint8> seq_no; std::vector<uint32> free_ix; uint32 next_ix = 0;   // 몸체 번호는 코어가 매긴다(Jolt와 같은 순서: 지운 칸을 나중 것부터, 칸마다 순번 +1). 스냅숏에 담아 복원 뒤 새 몸체도 같은 번호(A135)
	std::vector<float> temp_ix;                              // 몸체 인덱스별 표면 온도(K, 열 모듈이 넣는다. 촉각 온도용)
	std::map<uint32, std::array<float, 8>> spot_ix;          // 몸체 인덱스 → 마찰 자리(온도 K, 몸체 좌표 선분 끝 a·b, 반지름 m, A128): 그 캡슐 안의 접촉점만 자리 온도를 느낀다
	std::vector<uint32> fluid_ids; std::vector<std::array<float, 12>> fluid;   // 물에 닿은 몸체: 수면 점 3, 법선 3, 물 속도 3, 밀도, 선형·회전 항력 계수(물 모듈이 40 ms마다 넣는다)
	std::vector<double> ev_start, ev_end, ev_release, ev_impact, ev_pairs;   // 이번 advance의 사건
	struct HF { int n = 0; float cell = 0; double ox = 0, oy = 0; std::vector<float> h; };
	std::map<uint32, HF> hfs;                                // 지형 높이장(창마다 하나, A84): 몸체 번호 → 표본
	int hf_n = 0;                                            // 높이장 수(0이면 땅 밑 지킴·지형 추종을 하지 않는다)
	int64_t ground_rescues = 0, nan_rescues = 0;
	std::vector<uint32> squeezed;                            // 끼임 반복(A81): 지금 반복을 늘린 가벼운 몸체(저장한다)
	void squeeze_boost();                              // 땅 밑으로 간 몸체를 밀어 올린 횟수(진단)
	float hf_height(double x, double y) const;
	void ground_guard(const BodyIDVector &act);
	void nan_guard(const BodyIDVector &act);
	int steps_in_advance = 0; double t_jolt = 0, t_hook = 0, t_read = 0;
	Array<ContactConstraintManager::LastContactImpulse> li;

	World(float dt, int threads, uint max_bodies);
	BodyInterface &bi() { return ps->GetBodyInterfaceNoLock(); }
	// 몸체·형상
	uint32 add_body(BodySpec s, EActivation act, bool with_id = false);
	RefConst<Shape> make_shape(const BodySpec &s) const;
	void remove_body(uint32 id);
	void set_shape(uint32 id, const std::vector<float> &hull, float mass, const std::array<float, 9> &inertia);
	void set_mass(BodySpec &s, BodyCreationSettings &b) const;
	std::vector<float> triangles(uint32 id) const;          // 그 revision의 충돌 형상 삼각형(몸체 좌표, 9 float/삼각형)
	// 구속
	int add_constraint(int kind, uint32 a, uint32 b, const std::vector<float> &world_params, float fmax = 0, float tmax = 0);
	Ref<Constraint> make_constraint(const ConSpec &c);
	void remove_constraint(int h);
	// 개체
	int add_agent(const Agent &a);
	int touch_cell_of(uint32 id, float x, float y, float z, float nx, float ny, float nz) const;   // 개체 몸체 좌표의 점 → 가는 촉각 칸(시험)
	void remove_last_agent();
	void remove_agent(int k);
	void reshape(uint32 id, int kind, const std::vector<float> &p);
	void set_terrain(uint32 id, int j0, int i0, int ny, int nx, const float *v);   // 형상만 바꾼다(질량·관성 그대로, revision + 1)
	void apply_squat(Agent &a);
	void grip(int agent, int hand);
	void release(int agent, int hand, int reason);
	void held_inertia(uint32 id, bool on);
	void held_inertia_bound(uint32 id, bool on);   // 같은 감기 묶음 전부(쥔 도구에 묶인 가벼운 날·끈, A36)
	void refresh_inertia(uint32 id);                 // 지금 쥠·묶음 상태대로 관성을 다시 건다(A36·A113)
	// 진행
	void advance(int n);
	void actuate();
	void apply_fluid();
	void hook();
	void emit_impact(PairState &s);
	void emit_pair(PairState &s);
	void add_fwork(BodyID b, double w) { uint32 i = b.GetIndex(); if (fwork[i] == 0) fwork_ids.push_back(b.GetIndexAndSequenceNumber()); fwork[i] += w; }
	// 저장·복원(snapshot.cpp)
	std::string save();
	static std::unique_ptr<World> restore(const std::string &bytes, int threads);
};
std::string format_fingerprint();
