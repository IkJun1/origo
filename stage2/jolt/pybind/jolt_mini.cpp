// 가장 작은 Jolt Python 바인딩: 몸체 만들기, 재우기, 스텝, 자세·접촉(충격량 포함)을 numpy 배열로, 상태 저장·복원.
// 개체(관절)·구속 API는 넣지 않았다. 실제 A에 필요한 바인딩은 이보다 크다(구속, 형상 교체, 리스너, 질의).
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include "common.h"
namespace py = pybind11;

struct PyWorld {
	std::unique_ptr<World> w; double t_step = 0; Array<ContactConstraintManager::LastContactImpulse> li;
	PyWorld(float dt, int threads) { w = std::make_unique<World>(dt, threads, &variants()[3], 16384); }   // tight_nocache(K1: 몸체 쌍 캐시 끔)
	uint32 body(BodyCreationSettings &b, bool active) { return w->bi().CreateAndAddBody(b, active ? EActivation::Activate : EActivation::DontActivate).GetIndexAndSequenceNumber(); }
	uint32 add_box(py::array_t<float> half, py::array_t<double> pos, float rho, float mu, bool dynamic) {
		auto h = half.unchecked<1>(); auto p = pos.unchecked<1>(); Vec3 hh(h(0), h(1), h(2));
		BoxShapeSettings ss(hh, std::min(0.002f, 0.5f * std::min(hh.GetX(), std::min(hh.GetY(), hh.GetZ())))); ss.SetDensity(rho);
		BodyCreationSettings b(ss.Create().Get(), RVec3(p(0), p(1), p(2)), Quat::sIdentity(), dynamic ? EMotionType::Dynamic : EMotionType::Static, dynamic ? L::MOVING : L::STATIC); b.mFriction = mu;
		return body(b, dynamic);
	}
	uint32 add_hull(py::array_t<float> pts, py::array_t<double> pos, float rho, float mu) {
		auto a = pts.unchecked<2>(); auto p = pos.unchecked<1>(); Array<Vec3> v; for (py::ssize_t i = 0; i < a.shape(0); ++i) v.push_back(Vec3(a(i, 0), a(i, 1), a(i, 2)));
		ConvexHullShapeSettings ss(v, 0.001f); ss.SetDensity(rho);
		BodyCreationSettings b(ss.Create().Get(), RVec3(p(0), p(1), p(2)), Quat::sIdentity(), EMotionType::Dynamic, L::MOVING); b.mFriction = mu; return body(b, true);
	}
	void add_heightfield(py::array_t<float> h, int n, float cell, float mu) { std::vector<float> v(h.data(), h.data() + h.size()); add_heightfield_(v, n, cell, mu); }
	void add_heightfield_(const std::vector<float> &v, int n, float cell, float mu) { ::add_heightfield(*w, v, n, cell, mu); }
	void set_allow_sleep(uint32 id, bool s) { BodyLockWrite lk(w->ps->GetBodyLockInterfaceNoLock(), BodyID(id)); lk.GetBody().SetAllowSleeping(s); }
	void deactivate(uint32 id) { w->bi().DeactivateBody(BodyID(id)); }
	void add_velocity(uint32 id, float x, float y, float z) { w->bi().AddLinearVelocity(BodyID(id), Vec3(x, y, z)); }
	void optimize() { w->ps->OptimizeBroadPhase(); }
	void step() { double t0 = now(); w->step(); t_step += now() - t0; }
	py::array_t<float> poses(py::array_t<uint32> ids) {
		auto a = ids.unchecked<1>(); py::array_t<float> out({a.shape(0), py::ssize_t(7)}); auto o = out.mutable_unchecked<2>();
		for (py::ssize_t i = 0; i < a.shape(0); ++i) { RVec3 p; Quat q; w->bi().GetPositionAndRotation(BodyID(a(i)), p, q); float v[7] = {float(p.GetX()), float(p.GetY()), float(p.GetZ()), q.GetW(), q.GetX(), q.GetY(), q.GetZ()}; for (int k = 0; k < 7; ++k) o(i, k) = v[k]; }
		return out;
	}
	py::array_t<float> contacts() {      // 행: 점 xyz, 법선 xyz, 법선 충격량, 마찰 충격량 크기
		w->ps->GetContactManager().GetLastContactImpulses(li);
		size_t n = 0; for (auto &c : li) n += c.mNumPoints;
		py::array_t<float> out({py::ssize_t(n), py::ssize_t(8)}); auto o = out.mutable_unchecked<2>(); size_t r = 0;
		for (auto &c : li) {
			RMat44 T1 = w->bi().GetCenterOfMassTransform(c.mBodyA), T2 = w->bi().GetCenterOfMassTransform(c.mBodyB); Vec3 nn = T2.Multiply3x3(Vec3(c.mNormalInB)).Normalized();
			float fr = std::hypot(c.mFrictionLambda[0], c.mFrictionLambda[1]);
			for (uint k = 0; k < c.mNumPoints; ++k, ++r) { RVec3 p = T1 * Vec3(c.mPosition1[k]); float v[8] = {float(p.GetX()), float(p.GetY()), float(p.GetZ()), nn.GetX(), nn.GetY(), nn.GetZ(), c.mNonPenetrationLambda[k], fr}; for (int q = 0; q < 8; ++q) o(r, q) = v[q]; }
		}
		return out;
	}
	py::bytes save() { StateRecorderImpl s; w->ps->SaveState(s); return py::bytes(s.GetData()); }
	bool restore(py::bytes b) { StateRecorderImpl s; std::string d = b; s.WriteBytes(d.data(), d.size()); s.Rewind(); return w->ps->RestoreState(s); }
};

PYBIND11_MODULE(jolt_mini, m) {
	py::class_<PyWorld>(m, "World").def(py::init<float, int>())
		.def("add_box", &PyWorld::add_box).def("add_hull", &PyWorld::add_hull).def("add_heightfield", &PyWorld::add_heightfield)
		.def("set_allow_sleep", &PyWorld::set_allow_sleep).def("deactivate", &PyWorld::deactivate).def("add_velocity", &PyWorld::add_velocity).def("optimize", &PyWorld::optimize)
		.def("step", &PyWorld::step).def("poses", &PyWorld::poses).def("contacts", &PyWorld::contacts).def("save", &PyWorld::save).def("restore", &PyWorld::restore)
		.def_readonly("t_step", &PyWorld::t_step);
}
