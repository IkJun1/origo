// 세계 설정, 몸체·형상, 구속, 개체 등록
#include "core.h"
#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/CollisionCollectorImpl.h>
#include <Jolt/Physics/Body/BodyLockMulti.h>
#include <stdexcept>

static void init_jolt() {
	static bool done = false;
	if (done) return;
	RegisterDefaultAllocator(); Factory::sInstance = new Factory(); RegisterTypes(); done = true;
}

World::World(float dt_, int threads_, uint max_bodies_) : dt(dt_), threads(threads_), max_bodies(max_bodies_) {
	if (!(dt > 0) || !std::isfinite(dt)) throw std::invalid_argument("dt must be finite and > 0");
	init_jolt(); group_filter = new AgentGroupFilter;
	temp = std::make_unique<TempAllocatorImpl>(256 * 1024 * 1024);
	if (threads <= 1) jobs = std::make_unique<JobSystemSingleThreaded>(cMaxPhysicsJobs);
	else jobs = std::make_unique<JobSystemThreadPool>(cMaxPhysicsJobs, cMaxPhysicsBarriers, threads - 1);
	ps = std::make_unique<PhysicsSystem>();
	ps->Init(max_bodies, 0, 65536, 65536, bpli, ovbpf, olpf);
	ps->SetGravity(Vec3(0, 0, -9.81f));
	PhysicsSettings s = ps->GetPhysicsSettings();          // tight_nocache(EM 3.9, LESSONS_LEARNED 3절)
	s.mPenetrationSlop = 0.0005f; s.mMinVelocityForRestitution = 0.01f;
	s.mBodyPairCacheMaxDeltaPositionSq = 0.0f; s.mBodyPairCacheCosMaxDeltaRotationDiv2 = 1.0f;
	ps->SetPhysicsSettings(s);
	v_pre.resize(max_bodies); w_pre.resize(max_bodies); x_pre.resize(max_bodies); q_pre.resize(max_bodies); fwork.assign(max_bodies, 0.0);
	supported_ix.assign(max_bodies, 0); squeeze_listener.supported = &supported_ix; squeeze_listener.mode = &prm.squeeze_mode; ps->SetContactListener(&squeeze_listener);
	motion_ix.assign(max_bodies, 0); rolling_ix.assign(max_bodies, 0.0f); agent_ix.assign(max_bodies, -1); part_ix.assign(max_bodies, -1); temp_ix.assign(max_bodies, 293.15f);
}

RefConst<Shape> World::make_shape(const BodySpec &s) const {
	const auto &p = s.p;
	ShapeSettings::ShapeResult r;
	switch (s.kind) {
	case BOX: r = BoxShapeSettings(Vec3(p[0], p[1], p[2]), p[3]).Create(); break;
	case SPHERE: r = SphereShapeSettings(p[0]).Create(); break;
	case CAPSULE: {   // Jolt 캡슐 축은 Y. 몸체 좌표의 z축으로 돌려 둔다
		RefConst<Shape> cap = CapsuleShapeSettings(p[0], p[1]).Create().Get();
		float dz = p.size() > 2 ? p[2] : 0.0f;   // 쪼그린 몸통(M9): 캡슐을 위로 옮기고 질량 중심은 원점에 둔다(구속 점이 그대로)
		bool lying = p.size() > 3 && p[3] != 0.0f;   // 누운 몸통(B BD7): 축 = 몸체 x(앞)
		r = RotatedTranslatedShapeSettings(Vec3(0, 0, dz), lying ? Quat::sRotation(Vec3::sAxisZ(), -0.5f * JPH_PI) : Quat::sRotation(Vec3::sAxisX(), 0.5f * JPH_PI), cap).Create();
		if (dz != 0.0f) r = OffsetCenterOfMassShapeSettings(Vec3(0, 0, -dz), r.Get()).Create();
		break; }
	case HULL: {
		Array<Vec3> pts; for (size_t i = 1; i + 2 < p.size(); i += 3) pts.push_back(Vec3(p[i], p[i + 1], p[i + 2]));
		r = ConvexHullShapeSettings(pts, p[0]).Create(); break; }
	case COMPOUND: {   // 오목한 물체(그릇): 볼록 껍질 부품들을 몸체 좌표 그대로 묶는다
		StaticCompoundShapeSettings ss; size_t i = 2;
		for (int k = 0; k < int(p.at(1)); ++k) {
			int n = int(p.at(i++)); Array<Vec3> pts; for (int j = 0; j < n; ++j, i += 3) pts.push_back(Vec3(p.at(i), p.at(i + 1), p.at(i + 2)));
			ss.AddShape(Vec3::sZero(), Quat::sIdentity(), new ConvexHullShapeSettings(pts, p[0]));
		}
		r = ss.Create(); break; }
	case HEIGHTFIELD: {   // Jolt 높이장은 Y-up(J-8). 몸체를 X축 +90°로 돌리고 행 순서를 뒤집어 넣는다
		int n = int(p[0]); float cell = p[1]; std::vector<float> h(size_t(n) * n);
		for (int j = 0; j < n; ++j) for (int i = 0; i < n; ++i) h[size_t(j) * n + i] = p[2 + size_t(n - 1 - j) * n + i];
		HeightFieldShapeSettings ss(h.data(), Vec3(-0.5f * cell * (n - 1), 0, -0.5f * cell * (n - 1)), Vec3(cell, 1, cell), n);
		if (p.size() >= 4 + size_t(n) * n) { ss.mMinHeightValue = p[2 + size_t(n) * n]; ss.mMaxHeightValue = p[3 + size_t(n) * n]; }   // 고친 지형만 범위를 몸체 표에 둔다(복원해도 같은 양자화, A89). 고치지 않은 지형은 Jolt 기본(지난 실험과 비트 같음)   // 높이 범위(만들 때 정해 몸체 표에 둔다: 복원해도 같은 양자화, A89)
		ss.mBlockSize = 4; r = ss.Create(); break; }
	default: throw std::invalid_argument("unknown shape kind");
	}
	if (r.HasError()) throw std::runtime_error("shape: " + std::string(r.GetError().c_str()));
	return r.Get();
}

void World::set_mass(BodySpec &s, BodyCreationSettings &b) const {
	if (s.motion == int(EMotionType::Static) || s.mass <= 0) return;
	b.mOverrideMassProperties = EOverrideMassProperties::MassAndInertiaProvided;
	b.mMassPropertiesOverride.mMass = s.mass;
	Mat44 I = Mat44::sIdentity(); for (int r = 0; r < 3; ++r) for (int c = 0; c < 3; ++c) I(r, c) = s.inertia[r * 3 + c];
	b.mMassPropertiesOverride.mInertia = I;
}

uint32 World::add_body(BodySpec s, EActivation act, bool with_id) {
	HF hf_new; bool is_hf = s.kind == HEIGHTFIELD;
	if (is_hf) {
		size_t nn = size_t(s.p[0]) * size_t(s.p[0]);
		hf_new.n = int(s.p[0]); hf_new.cell = s.p[1]; hf_new.ox = s.pos[0]; hf_new.oy = s.pos[1]; hf_new.h.assign(s.p.begin() + 2, s.p.begin() + 2 + nn);
	}
	if (s.kind == HEIGHTFIELD) { s.motion = int(EMotionType::Static); s.layer = L::STATIC; s.rot[0] = std::cos(0.25f * JPH_PI); s.rot[1] = std::sin(0.25f * JPH_PI); s.rot[2] = s.rot[3] = 0; }
	Quat q(s.rot[1], s.rot[2], s.rot[3], s.rot[0]); if (!q.IsNormalized()) q = q.Normalized();   // 이미 단위면 그대로(되살린 몸체의 비트 유지)
	BodyCreationSettings b(make_shape(s), RVec3(s.pos[0], s.pos[1], s.pos[2]), q, EMotionType(s.motion), ObjectLayer(s.layer));
	b.mFriction = s.friction; b.mRestitution = s.restitution; b.mLinearDamping = 0; b.mAngularDamping = 0;   // J-4
	b.mCollisionGroup = make_group(s);
	b.mAllowSleeping = s.allow_sleep; b.mMotionQuality = s.linear_cast ? EMotionQuality::LinearCast : EMotionQuality::Discrete;
	set_mass(s, b); b.mAllowedDOFs = dofs(s);
	if (s.kind == COMPOUND) b.mUseManifoldReduction = false;   // 부품 여럿(그릇)의 접촉을 합치면 바닥판 접점이 빠져 3.6~8 mm 가라앉았다(A81)
	if (seq_no.size() < max_bodies) seq_no.resize(max_bodies, 0);
	if (!with_id) {
		uint32 ix; if (!free_ix.empty()) { ix = free_ix.back(); free_ix.pop_back(); } else ix = next_ix++;
		if (ix >= max_bodies) throw std::runtime_error("body limit reached");
		s.id = BodyID(ix, ++seq_no[ix]).GetIndexAndSequenceNumber();
	} else { BodyID w(s.id); seq_no[w.GetIndex()] = w.GetSequenceNumber(); next_ix = std::max(next_ix, w.GetIndex() + 1); }
	Body *body = bi().CreateBodyWithID(BodyID(s.id), b);
	if (!body) throw std::runtime_error("body limit reached");
	s.id = body->GetID().GetIndexAndSequenceNumber();
	bi().AddBody(body->GetID(), s.motion == int(EMotionType::Static) ? EActivation::DontActivate : act);
	if (is_hf) { hfs[s.id] = std::move(hf_new); hf_n = int(hfs.size()); }
	bodies[s.id] = s; uint32 ix = body->GetID().GetIndex(); motion_ix[ix] = uint8(s.motion); rolling_ix[ix] = s.rolling;
	return s.id;
}

void World::remove_body(uint32 id) {
	auto it = bodies.find(id); if (it == bodies.end()) throw std::invalid_argument("no such body");
	for (size_t a = 0; a < agents.size(); ++a) for (int h = 0; h < 2; ++h) if (agents[a].grip[h] >= 0 && cons[agents[a].grip[h]].b == id) release(int(a), h, 2);
	for (size_t j = 0; j < cons.size(); ++j) if (cons[j].alive && (cons[j].a == id || cons[j].b == id)) remove_constraint(int(j));   // A157: 남기면 Jolt 구속이 지운 몸체 메모리를 읽는다(창을 옮기며 지운 지형에 묶인 나무: NaN·세그폴트)
	BodyID b(id); AABox box = bi().GetTransformedShape(b).GetWorldSpaceBounds(); box.ExpandBy(Vec3::sReplicate(0.01f));
	hfs.erase(id); hf_n = int(hfs.size());
	bi().RemoveBody(b); bi().DestroyBody(b); free_ix.push_back(b.GetIndex()); bodies.erase(it); motion_ix[b.GetIndex()] = 0; rolling_ix[b.GetIndex()] = 0; agent_ix[b.GetIndex()] = part_ix[b.GetIndex()] = -1; spot_ix.erase(b.GetIndex());
	// 번호에 매인 곁 상태를 비운다(A130): Jolt는 지운 번호를 다음 새 몸체에 바로 준다. 남기면 새 몸체가 옛 촉각 온도를 지니고(700 K로 탄 장작 자리의 찬 열매에 손이 덴다),
	// 바로 같은 상대에 닿으면 옛 접촉 쌍에 이어 붙어 시작·충돌 사건이 없고 쌍 사건에 지운 몸체 번호가 실렸다(사체 만들기)
	temp_ix[b.GetIndex()] = 293.15f;
	for (auto it = pairs.begin(); it != pairs.end();) it = (uint32(it->first >> 32) == b.GetIndex() || uint32(it->first) == b.GetIndex()) ? pairs.erase(it) : std::next(it);
	bi().ActivateBodiesInAABox(box, {}, {});   // J-6: 받침을 지우면 위의 잠든 몸체를 깨운다
}

void World::set_shape(uint32 id, const std::vector<float> &hull, float mass, const std::array<float, 9> &inertia) {
	BodySpec &s = bodies.at(id); s.kind = HULL; s.p = hull; s.mass = mass; s.inertia = inertia; ++s.rev;
	BodyID b(id); AABox before = bi().GetTransformedShape(b).GetWorldSpaceBounds();
	bi().SetShape(b, make_shape(s), false, s.motion == int(EMotionType::Static) ? EActivation::DontActivate : EActivation::Activate);
	if (s.motion == int(EMotionType::Static)) { before.ExpandBy(Vec3::sReplicate(0.01f)); bi().ActivateBodiesInAABox(before, {}, {}); return; }   // 정적 몸체에는 질량이 없다
	BodyLockWrite lk(ps->GetBodyLockInterfaceNoLock(), b);
	MassProperties mp; mp.mMass = mass; mp.mInertia = Mat44::sIdentity();
	for (int r = 0; r < 3; ++r) for (int c = 0; c < 3; ++c) mp.mInertia(r, c) = inertia[r * 3 + c];
	lk.GetBody().GetMotionProperties()->SetMassProperties(dofs(bodies.at(id)), mp);
	lk.ReleaseLock();
	refresh_inertia(id);   // 쥔 물체(그 감기 묶음 포함)·묶인 물체는 하한을 다시 건다: 덮어쓰면 복원(하한을 다시 건다)과 어긋났다(A103)
	before.ExpandBy(Vec3::sReplicate(0.01f)); bi().ActivateBodiesInAABox(before, {}, {});   // 작아진 형상 위의 잠든 몸체(J-6)
}

void World::reshape(uint32 id, int kind, const std::vector<float> &p) {
	BodySpec &s = bodies.at(id); s.kind = kind; s.p = p; ++s.rev;
	BodyID b(id); AABox before = bi().GetTransformedShape(b).GetWorldSpaceBounds();
	bi().SetShape(b, make_shape(s), false, s.motion == int(EMotionType::Static) ? EActivation::DontActivate : EActivation::Activate);
	before.ExpandBy(Vec3::sReplicate(0.01f)); bi().ActivateBodiesInAABox(before, {}, {});
}

// 지형 높이 바꾸기(파기, A89): Python 쪽 배열(행 = y)의 (j0, i0)부터 ny × nx 표본을 새 높이로. Jolt 표본은 행이 뒤집혀 있고 4칸 블록 단위로만 고친다.
// 몸체 표(복원용)와 높이 표(땅 밑 지킴·지형 추종)도 같은 값으로 바꾸고, 그 둘레의 잠든 몸체를 깨운다
void World::set_terrain(uint32 id, int j0, int i0, int ny, int nx, const float *v) {
	// 높이장을 몸체 표의 요청 높이에서 다시 만든다(Jolt SetHeights는 이웃 블록을 다시 압축해 새로 만든 형상과 비트가 달라 복원이 어긋났다).
	// 처음 고칠 때 지금 높이 범위를 몸체 표에 적고(그대로 양자화), 범위를 넘으면 ±2 m 여유로 넓힌다
	BodySpec &s = bodies.at(id); if (s.kind != HEIGHTFIELD) throw std::invalid_argument("set_terrain: not a heightfield");
	int n = int(s.p[0]); if (j0 < 0 || i0 < 0 || j0 + ny > n || i0 + nx > n) throw std::invalid_argument("set_terrain: out of range");
	size_t nn = size_t(n) * n;
	if (s.p.size() < 4 + nn) { auto *hf0 = static_cast<const HeightFieldShape *>(bi().GetShape(BodyID(id)).GetPtr()); float lo = hf0->GetMinHeightValue(), hi = hf0->GetMaxHeightValue(); s.p.resize(2 + nn); s.p.push_back(lo); s.p.push_back(hi); }
	for (int jj = 0; jj < ny; ++jj) for (int ii = 0; ii < nx; ++ii) s.p[2 + size_t(j0 + jj) * n + (i0 + ii)] = v[size_t(jj) * nx + ii];
	auto mm = std::minmax_element(s.p.begin() + 2, s.p.begin() + 2 + nn);
	if (*mm.first < s.p[2 + nn] || *mm.second > s.p[3 + nn]) { s.p[2 + nn] = *mm.first - 2.0f; s.p[3 + nn] = *mm.second + 2.0f; }
	HF &f = hfs.at(id); f.h.assign(s.p.begin() + 2, s.p.begin() + 2 + nn); ++s.rev;
	bi().SetShape(BodyID(id), make_shape(s), false, EActivation::DontActivate);
	float o = -0.5f * f.cell * (n - 1);
	AABox box(Vec3(float(f.ox + o + i0 * f.cell) - 0.5f, float(f.oy + o + j0 * f.cell) - 0.5f, -1000.0f), Vec3(float(f.ox + o + (i0 + nx) * f.cell) + 0.5f, float(f.oy + o + (j0 + ny) * f.cell) + 0.5f, 1000.0f));
	bi().ActivateBodiesInAABox(box, {}, {});
}

std::vector<float> World::triangles(uint32 id) const {
	RefConst<Shape> sh = ps->GetBodyInterfaceNoLock().GetShape(BodyID(id));
	// 몸체 좌표. 감싼 형상(돌린 캡슐)은 잎 형상을 모아 각각 꺼낸다(감싼 형상에 바로 부르면 Jolt가 거부한다)
	AllHitCollisionCollector<TransformedShapeCollector> leaves;
	sh->CollectTransformedShapes(AABox::sBiggest(), sh->GetCenterOfMass(), Quat::sIdentity(), Vec3::sOne(), SubShapeIDCreator(), leaves, {});
	std::vector<float> out; Float3 buf[3 * 256];
	for (auto &ts : leaves.mHits) {
		Shape::GetTrianglesContext ctx; ts.GetTrianglesStart(ctx, AABox::sBiggest(), RVec3::sZero());
		for (;;) { int n = ts.GetTrianglesNext(ctx, 256, buf); if (n == 0) break; for (int i = 0; i < 3 * n; ++i) out.insert(out.end(), {buf[i].x, buf[i].y, buf[i].z}); }
	}
	return out;
}

// world_params: fixed/point(점 xyz), hinge(점 xyz, 축 xyz, 최소각, 최대각), base(점 xyz). 몸체 질량 중심 좌표로 바꿔 저장한다
int World::add_constraint(int kind, uint32 a, uint32 b, const std::vector<float> &w, float fmax, float tmax) {
	ConSpec c; c.kind = kind; c.a = a; c.b = b; c.fmax = fmax; c.tmax = tmax;
	auto inv = [&](uint32 id) { return bi().GetCenterOfMassTransform(BodyID(id)).InversedRotationTranslation(); };
	RVec3 P(w.at(0), w.at(1), w.at(2)); RMat44 Ta = kind == C_BASE ? RMat44::sIdentity() : inv(a), Tb = inv(b);   // 몸통 구속의 첫 몸체는 세계
	Vec3 pa = Vec3(Ta * P), pb = Vec3(Tb * P);
	c.p = {pa.GetX(), pa.GetY(), pa.GetZ(), pb.GetX(), pb.GetY(), pb.GetZ()};
	Vec3 X = Vec3::sAxisX(), Y = Vec3::sAxisY();
	if (kind == C_HINGE) { X = Vec3(w.at(3), w.at(4), w.at(5)).Normalized(); Y = X.GetNormalizedPerpendicular(); }
	if (kind == C_ELASTIC) { X = Vec3(w.at(5), w.at(6), w.at(7)).Normalized(); Y = X.GetNormalizedPerpendicular(); }   // X = 막대 축
	for (const RMat44 *T : {&Ta, &Tb}) { Vec3 x = T->Multiply3x3(X), y = T->Multiply3x3(Y); c.p.insert(c.p.end(), {x.GetX(), x.GetY(), x.GetZ(), y.GetX(), y.GetY(), y.GetZ()}); }
	if (kind == C_HINGE) c.p.insert(c.p.end(), {w.at(6), w.at(7)});
	if (kind == C_ELASTIC) c.p.insert(c.p.end(), {w.at(3), w.at(4)});   // 회전 강성 N·m/rad, 감쇠 N·m·s/rad
	if (kind == C_GLUE) { Vec3 n = Ta.Multiply3x3(Vec3(w.at(3), w.at(4), w.at(5))).Normalized(); c.p.insert(c.p.end(), {n.GetX(), n.GetY(), n.GetZ(), w.at(6)}); }   // 이음 법선(a 몸체 좌표, a → b), 마찰 계수
	c.c = make_constraint(c); ps->AddConstraint(c.c);
	cons.push_back(c); return int(cons.size()) - 1;
}

Ref<Constraint> World::make_constraint(const ConSpec &c) {
	const auto &p = c.p; Vec3 pa(p[0], p[1], p[2]), pb(p[3], p[4], p[5]), xa(p[6], p[7], p[8]), ya(p[9], p[10], p[11]), xb(p[12], p[13], p[14]), yb(p[15], p[16], p[17]);
	TwoBodyConstraintSettings *s = nullptr; Ref<TwoBodyConstraintSettings> keep;
	if (c.kind == C_FIXED || c.kind == C_GLUE) { auto *f = new FixedConstraintSettings; f->mSpace = EConstraintSpace::LocalToBodyCOM; f->mPoint1 = pa; f->mPoint2 = pb; f->mAxisX1 = xa; f->mAxisY1 = ya; f->mAxisX2 = xb; f->mAxisY2 = yb; s = f; }
	else if (c.kind == C_POINT) { auto *f = new PointConstraintSettings; f->mSpace = EConstraintSpace::LocalToBodyCOM; f->mPoint1 = pa; f->mPoint2 = pb; s = f; }
	else if (c.kind == C_HINGE) { auto *f = new HingeConstraintSettings; f->mSpace = EConstraintSpace::LocalToBodyCOM; f->mPoint1 = pa; f->mPoint2 = pb; f->mHingeAxis1 = xa; f->mNormalAxis1 = ya; f->mHingeAxis2 = xb; f->mNormalAxis2 = yb; f->mLimitsMin = p[18]; f->mLimitsMax = p[19]; s = f; }
	else if (c.kind == C_ELASTIC) {   // 휘는 막대 마디: 이동은 고정, 세 회전은 처음 상대 자세로 돌아가는 스프링(StiffnessAndDamping)
		auto *f = new SixDOFConstraintSettings; f->mSpace = EConstraintSpace::LocalToBodyCOM; f->mPosition1 = pa; f->mPosition2 = pb;
		f->mAxisX1 = xa; f->mAxisY1 = ya; f->mAxisX2 = xb; f->mAxisY2 = yb;
		using A = SixDOFConstraintSettings::EAxis;
		f->MakeFixedAxis(A::TranslationX); f->MakeFixedAxis(A::TranslationY); f->MakeFixedAxis(A::TranslationZ);
		f->mNumVelocityStepsOverride = 30;   // 단단한 스프링 사슬: 반복을 늘린다(기본 10/2에서 마디 11개가 발산했다)
		f->MakeFixedAxis(A::RotationX);   // 비틀림은 단단히(가는 마디의 축 둘레 관성 ~1e-7이 스프링과 함께 풀이를 발산시켰다)
		for (auto ax : {A::RotationY, A::RotationZ}) f->mMotorSettings[ax].mSpringSettings = SpringSettings(ESpringMode::StiffnessAndDamping, p[18], p[19]);
		keep = f;
		BodyID ids[2] = {BodyID(c.a), BodyID(c.b)}; BodyLockMultiWrite lk(ps->GetBodyLockInterfaceNoLock(), ids, 2);
		Ref<Constraint> r = f->Create(*lk.GetBody(0), *lk.GetBody(1)); auto *six = static_cast<SixDOFConstraint *>(r.GetPtr());
		for (auto ax : {A::RotationY, A::RotationZ}) six->SetMotorState(ax, EMotorState::Position);
		six->SetTargetOrientationCS(Quat::sIdentity());
		return r;
	}
	else {   // 몸통: 세계에 대해 z 이동과 x·y 회전을 고정, x·y 이동과 z 회전은 힘 상한이 있는 속도 구동(I05)
		auto *f = new SixDOFConstraintSettings; f->mSpace = EConstraintSpace::LocalToBodyCOM; f->mPosition1 = pa; f->mPosition2 = pb;
		using A = SixDOFConstraintSettings::EAxis;
		f->MakeFixedAxis(A::TranslationZ); f->MakeFixedAxis(A::RotationX); f->MakeFixedAxis(A::RotationY);
		f->mMotorSettings[A::TranslationX].SetForceLimit(prm.torso_force); f->mMotorSettings[A::TranslationY].SetForceLimit(prm.torso_force);
		f->mMotorSettings[A::RotationZ].SetTorqueLimit(prm.torso_force); s = f;
	}
	keep = s;
	BodyID ids[2] = {BodyID(c.a), BodyID(c.b)};
	if (c.kind == C_BASE) { BodyLockWrite lk(ps->GetBodyLockInterfaceNoLock(), ids[1]); Ref<Constraint> r = s->Create(Body::sFixedToWorld, lk.GetBody());
		auto *six = static_cast<SixDOFConstraint *>(r.GetPtr()); using A = SixDOFConstraintSettings::EAxis;
		for (auto ax : {A::TranslationX, A::TranslationY, A::RotationZ}) six->SetMotorState(ax, EMotorState::Velocity);
		return r; }
	BodyLockMultiWrite lk(ps->GetBodyLockInterfaceNoLock(), ids, 2);
	return s->Create(*lk.GetBody(0), *lk.GetBody(1));
}

void World::remove_constraint(int h) {
	ConSpec &c = cons.at(h); if (!c.alive) return;
	ps->RemoveConstraint(c.c); c.c = nullptr; c.alive = false; c.win.clear();
}

int World::add_agent(const Agent &a) {
	agents.push_back(a); int k = int(agents.size()) - 1;
	uint32 ids[7] = {a.torso, a.upper[0], a.upper[1], a.fore[0], a.fore[1], a.hand[0], a.hand[1]};
	for (int i = 0; i < 7; ++i) { parts[ids[i]] = {k, i}; agent_ix[BodyID(ids[i]).GetIndex()] = k; part_ix[BodyID(ids[i]).GetIndex()] = i; }
	touch_reset();
	return k;
}

// 개체가 세계를 떠난다(P06 빨리감기 전): 마지막 개체만. 쥔 것을 놓고 그 몸에 걸린 구속과 몸체를 지운다
// shortcut: 마지막 개체만 뺄 수 있다(개체 번호가 충돌 무리·감각 배열 순서라서). 가운데 개체를 빼야 하면 번호 다시 매기기를 넣는다
void World::remove_last_agent() { if (agents.empty()) throw std::invalid_argument("no agent"); remove_agent(int(agents.size()) - 1); }

// 개체 k를 뺀다(죽어 사체가 됨, B BP6): 뒤 개체의 번호를 하나씩 당긴다(부품 표·인덱스 표·쥐기 구속)
void World::remove_agent(int k) {
	if (k < 0 || k >= int(agents.size())) throw std::invalid_argument("remove_agent: bad index");
	Agent a = agents[k];
	for (int h = 0; h < 2; ++h) if (agents[k].grip[h] >= 0) release(k, h, 0);
	uint32 ids[7] = {a.torso, a.upper[0], a.upper[1], a.fore[0], a.fore[1], a.hand[0], a.hand[1]};
	for (size_t i = 0; i < cons.size(); ++i) if (cons[i].alive) for (uint32 id : ids) if (cons[i].a == id || cons[i].b == id) { remove_constraint(int(i)); break; }
	agents.erase(agents.begin() + k);
	for (uint32 id : ids) { parts.erase(id); remove_body(id); }
	for (auto &pp : parts) if (pp.second.agent > k) { --pp.second.agent; agent_ix[BodyID(pp.first).GetIndex()] = pp.second.agent; }
	for (auto &c : cons) if (c.alive && c.agent > k) --c.agent;
	touch_reset();
}

// 쪼그리기(M9): 몸통 구속의 z 이동을 −depth에 고정한다(서기 0)
// 지형 추종(A77): 몸통 높이 = 지금 발밑 땅 높이 + 0.9 m − depth(만들 때 땅 높이에 대한 z 이동으로 건다)
void World::apply_squat(Agent &a) {
	float z = -a.depth;
	if (a.follow) { const Body *t = ps->GetBodyLockInterfaceNoLock().TryGetBody(BodyID(a.torso)); RVec3 c = t->GetCenterOfMassPosition(); float h = hf_height(c.GetX(), c.GetY()); if (h > -FLT_MAX) a.zterr = h - a.ground0; z += a.zterr; }   // 높이장 밖(창 끝 너머)은 마지막 땅 높이
	if (z == a.zoff) return;
	a.zoff = z; auto *base = static_cast<SixDOFConstraint *>(cons[a.base].c.GetPtr());
	base->SetTranslationLimits(Vec3(-FLT_MAX, -FLT_MAX, z), Vec3(FLT_MAX, FLT_MAX, z));
}

// 쥐기(3.5절): 직전 스텝에 손과 충격량이 있었거나 손바닥 면에서 5 mm 안인 동적 물체 중 손바닥 중심에 가장 가까운 것
void World::grip(int k, int h) {
	Agent &ag = agents.at(k); if (ag.grip[h] >= 0) return;
	BodyID hand(ag.hand[h]); RMat44 T = bi().GetCenterOfMassTransform(hand);
	RVec3 palm = T * Vec3(prm.palm[0], prm.palm[1], prm.palm[2]);
	std::map<uint32, bool> cand;
	ps->GetContactManager().GetLastContactImpulses(li);
	for (auto &c : li) {
		float jn = 0; for (uint i = 0; i < c.mNumPoints; ++i) jn += c.mNonPenetrationLambda[i];
		if (jn <= 0) continue;
		if (c.mBodyA == hand) cand[c.mBodyB.GetIndexAndSequenceNumber()] = true;
		if (c.mBodyB == hand) cand[c.mBodyA.GetIndexAndSequenceNumber()] = true;
	}
	// 5 mm 안: 손 상자를 면마다 5 mm 키워 겹침을 본다. mMaxSeparationDistance는 2 mm 틈도 놓쳤다(J-13)
	// shortcut: 키운 상자의 모서리는 대각선으로 5 mm보다 조금 더 닿는다. 손 형상이 상자가 아니게 되면 바꾼다
	const BodySpec &hs = bodies.at(ag.hand[h]);
	Vec3 scale(1 + prm.grip_reach / hs.p[0], 1 + prm.grip_reach / hs.p[1], 1 + prm.grip_reach / hs.p[2]);
	CollideShapeSettings cs; AllHitCollisionCollector<CollideShapeCollector> hits;
	ps->GetNarrowPhaseQuery().CollideShape(bi().GetShape(hand).GetPtr(), scale, T, cs, RVec3::sZero(), hits);
	for (auto &hh : hits.mHits) cand[hh.mBodyID2.GetIndexAndSequenceNumber()] = true;
	uint32 best = 0; double bd = 1e30;
	for (auto &kv : cand) {
		auto it = bodies.find(kv.first); if (it == bodies.end() || it->second.motion != int(EMotionType::Dynamic) || it->second.layer == L::AGENT) continue;
		double d = (bi().GetCenterOfMassPosition(BodyID(kv.first)) - palm).Length();
		if (d < bd) { bd = d; best = kv.first; }
	}
	if (bd > 1e29) return;
	RVec3 P = bi().GetCenterOfMassPosition(hand);
	ag.grip[h] = add_constraint(C_FIXED, ag.hand[h], best, {float(P.GetX()), float(P.GetY()), float(P.GetZ())}, prm.grip_F, prm.grip_T);
	ConSpec &c = cons[ag.grip[h]]; c.agent = k; c.hand = h;
	group_bound(best, k, 1); held_inertia_bound(best, true);
}

constexpr float NEEDLE = 1e-3f, NEEDLE_TO = 0.25f;   // 묶인 바늘꼴 몸체: 축 관성이 자기 가장 큰 축의 NEEDLE 밑이면 NEEDLE_TO 몫으로 올린다(감는 끈 1:1300만 걸린다. 자루 1:42, 날·송진·조각은 1:5 안)

// 쥔 물체의 관성 하한(위임 결정 A36): 손(관성 ~1e-3)과 아주 작은 조각(~1e-7)을 고정 구속으로 이으면 반복 풀이가 수렴하지 않아
// 조각만 각속도 상한까지 돈다. 쥔 동안만 관성에 prm.held_I를 더한다(물체는 손과 함께 움직여 감각에 드러나지 않는다). 놓으면 되돌린다
void World::held_inertia(uint32 id, bool on) {
	BodySpec &s = bodies.at(id); if (s.motion != int(EMotionType::Dynamic)) return;
	BodyLockWrite lk(ps->GetBodyLockInterfaceNoLock(), BodyID(id)); if (!lk.Succeeded()) return;
	MassProperties mp; mp.mMass = s.mass; mp.mInertia = Mat44::sIdentity();
	for (int r = 0; r < 3; ++r) for (int c = 0; c < 3; ++c) mp.mInertia(r, c) = s.inertia[r * 3 + c] + (on && r == c ? prm.held_I : 0.0f);
	if (s.bind != 0) { float m = std::max({mp.mInertia(0, 0), mp.mInertia(1, 1), mp.mInertia(2, 2)}); for (int r = 0; r < 3; ++r) if (mp.mInertia(r, r) < NEEDLE * m) mp.mInertia(r, r) = NEEDLE_TO * m; }   // 묶인 동안 하한(A113): 끈(긴 축 3e-9, 다른 축 4e-6)이 놓인 묶음에서 47 rad/s로 돌며 도구에 에너지를 넣었다
	lk.GetBody().GetMotionProperties()->SetMassProperties(dofs(bodies.at(id)), mp);
}

void World::refresh_inertia(uint32 id) {
	bool on = false; int bd = bodies.at(id).bind;
	for (auto &ag : agents) for (int h = 0; h < 2; ++h)
		if (ag.grip[h] >= 0) { uint32 g = cons[ag.grip[h]].b; if (g == id || (bd != 0 && bodies.at(g).bind == bd)) on = true; }
	held_inertia(id, on);
}

void World::held_inertia_bound(uint32 id, bool on) {
	int b = bodies.at(id).bind;
	if (b == 0) { held_inertia(id, on); return; }
	for (auto &kv : bodies) if (kv.second.bind == b) held_inertia(kv.first, on);
}

CollisionGroup World::make_group(const BodySpec &s) const {
	if (s.group < 0 && s.bind == 0) return CollisionGroup();
	return CollisionGroup(group_filter, s.group < 0 ? CollisionGroup::cInvalidGroup : CollisionGroup::GroupID(s.group), CollisionGroup::SubGroupID((uint32(s.bind) << 2) | uint32(s.sub)));
}

void World::group_bound(uint32 id, int g, int sub) {
	int b = bodies.at(id).bind;
	if (b == 0) { set_group(id, g, sub); return; }
	for (auto &kv : bodies) if (kv.second.bind == b) set_group(kv.first, g, sub);
}

void World::set_group(uint32 id, int g, int sub) {
	BodySpec &s = bodies.at(id); s.group = g; s.sub = sub; bi().SetCollisionGroup(BodyID(id), make_group(s));
}

void World::release(int k, int h, int reason) {   // reason: 0 놓기 명령, 1 상한 초과, 2 물체 제거
	Agent &ag = agents.at(k); int g = ag.grip[h]; if (g < 0) return;
	ConSpec &c = cons[g];
	ev_release.insert(ev_release.end(), {double(tick), double(k), double(h), double(c.b), double(reason)});
	ps->GetBodyInterfaceNoLock().ActivateBody(BodyID(c.b));
	remove_constraint(g); ag.grip[h] = -1;
	bool still = false; for (int o = 0; o < 2; ++o) if (ag.grip[o] >= 0 && cons[ag.grip[o]].b == c.b) still = true;
	if (!still) { group_bound(c.b, -1, 0); held_inertia_bound(c.b, false); }
}
