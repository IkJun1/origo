// Per-call contact impulse accumulator for Chrono SMC (K02 contact record contract, NUMERICS K2-rec).
// Called once per substep from Python through ctypes; it sums every contact force x substep into one
// slot per pair of physics items, so Python work does not grow with contacts x substeps.
// Chrono reports the force on B in the contact frame (X = normal from A to B). Slots are keyed by
// item pointer order; a swapped report flips force and normal so a slot keeps one orientation.
#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "chrono/physics/ChBody.h"
#include "chrono/physics/ChContactContainer.h"
#include "chrono/physics/ChPhysicsItem.h"
#include "chrono/physics/ChSystemSMC.h"

using namespace chrono;

namespace {

// J[3] force-on-B impulse, Jn normal impulse, P[3] point x |Fn|h, N[3] normal x |Fn|h,
// U5 sum sqrt(R) delta^2.5 at the last reported substep, count, last substep, max overlap,
// W sum |Fn|h (weight of P and N), unweighted point sum[3], normal sum[3] and report count
// (for pairs that overlap with zero clamped force), contact work on the pair sum F_B.(u_B-u_A)h.
constexpr int kValues = 23;

struct BodyState {
    ChVector3d x, v, w;
};

struct Slot {
    std::string a, b;
    std::array<double, kValues> v{};
    int last_substep = -1;
};

class Accumulator : public ChContactContainer::ReportContactCallback {
  public:
    double h = 0.;
    int substep = 0;
    std::map<std::pair<const void*, const void*>, int> index;
    std::vector<Slot> slots;
    // Body states after the previous substep: the work of a substep impulse uses the mean of the
    // point velocity before and after it (exact for one impulse), not the end velocity alone.
    std::unordered_map<const ChContactable*, BodyState> previous;

    ChVector3d mean_speed(ChContactable* obj, const ChVector3d& p) const {
        if (!obj)
            return ChVector3d(0, 0, 0);
        ChVector3d now = obj->GetContactPointSpeed(p);
        auto it = previous.find(obj);
        if (it == previous.end())
            return now;
        const BodyState& b = it->second;
        return (now + b.v + b.w.Cross(p - b.x)) * 0.5;
    }

    void remember(ChSystem& system) {
        previous.clear();
        for (const auto& body : system.GetBodies())
            previous[static_cast<const ChContactable*>(body.get())] = {body->GetPos(), body->GetPosDt(),
                                                                      body->GetAngVelParent()};
    }

    bool OnReportContact(const ChVector3d& pA, const ChVector3d& pB, const ChMatrix33<>& plane,
                         double distance, double eff_radius, const ChVector3d& force,
                         const ChVector3d& torque, ChContactable* objA, ChContactable* objB,
                         int offset) override {
        const ChPhysicsItem* ia = objA ? objA->GetPhysicsItem() : nullptr;
        const ChPhysicsItem* ib = objB ? objB->GetPhysicsItem() : nullptr;
        double sign = 1.;
        if (std::less<const void*>()(ib, ia)) {
            std::swap(ia, ib);
            sign = -1.;
        }
        auto key = std::make_pair(static_cast<const void*>(ia), static_cast<const void*>(ib));
        auto found = index.find(key);
        int k;
        if (found == index.end()) {
            k = static_cast<int>(slots.size());
            index.emplace(key, k);
            slots.emplace_back();
            slots[k].a = ia ? ia->GetName() : "";
            slots[k].b = ib ? ib->GetName() : "";
        } else {
            k = found->second;
        }
        Slot& s = slots[k];
        ChVector3d n = plane.GetAxisX() * sign;
        ChVector3d f = (plane * force) * sign;  // world-frame force on the slot's B
        double fn = force.x() * h;
        double w = std::abs(fn);
        ChVector3d mid = (pA + pB) * 0.5;
        double overlap = std::max(-distance, 0.);
        if (s.last_substep != substep) {
            s.v[10] = 0.;  // elastic term describes only the latest substep the pair touched
            s.v[11] += 1.;
            s.last_substep = substep;
        }
        for (int i = 0; i < 3; ++i) {
            s.v[i] += f[i] * h;
            s.v[4 + i] += mid[i] * w;
            s.v[7 + i] += n[i] * w;
        }
        s.v[3] += fn;
        s.v[10] += std::sqrt(std::max(eff_radius, 0.)) * std::pow(overlap, 2.5);
        s.v[12] = substep;
        s.v[13] = std::max(s.v[13], overlap);
        s.v[14] += w;
        for (int i = 0; i < 3; ++i) {
            s.v[15 + i] += mid[i];
            s.v[18 + i] += n[i];
        }
        s.v[21] += 1.;
        ChVector3d ua = mean_speed(objA, pA);
        ChVector3d ub = mean_speed(objB, pB);
        // f is on the slot's B; objA/objB are the reported (unswapped) objects.
        ChVector3d rel = sign > 0 ? ub - ua : ua - ub;
        s.v[22] += f.Dot(rel) * h;
        return true;
    }
};

struct Handle {
    std::shared_ptr<Accumulator> acc = std::make_shared<Accumulator>();
};

}  // namespace

extern "C" {

void* acc_new() { return new Handle(); }

void acc_free(void* handle) { delete static_cast<Handle*>(handle); }

void acc_clear(void* handle) {
    auto& acc = *static_cast<Handle*>(handle)->acc;
    acc.index.clear();
    acc.slots.clear();
}

// system_holder is the SWIG `this` of a pychrono ChSystemSMC: a std::shared_ptr<ChSystemSMC>*.
int acc_report(void* handle, void* system_holder, double h, int substep) {
    try {
        auto& acc = static_cast<Handle*>(handle)->acc;
        auto& system = *static_cast<std::shared_ptr<ChSystemSMC>*>(system_holder);
        acc->h = h;
        acc->substep = substep;
        system->GetContactContainer()->ReportAllContacts(acc);
        acc->remember(*system);
        return static_cast<int>(acc->slots.size());
    } catch (...) {
        return -1;
    }
}

int acc_size(void* handle) { return static_cast<int>(static_cast<Handle*>(handle)->acc->slots.size()); }

int acc_width() { return kValues; }

void acc_values(void* handle, double* out) {
    const auto& slots = static_cast<Handle*>(handle)->acc->slots;
    for (size_t k = 0; k < slots.size(); ++k)
        std::copy(slots[k].v.begin(), slots[k].v.end(), out + k * kValues);
}

const char* acc_name(void* handle, int slot, int side) {
    const auto& s = static_cast<Handle*>(handle)->acc->slots.at(slot);
    return side ? s.b.c_str() : s.a.c_str();
}

}  // extern "C"
