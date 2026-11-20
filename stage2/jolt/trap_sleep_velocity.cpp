// 함정 확인: 잠든 몸체에 SetLinearVelocity를 쓰면 깨는가.
#include "common.h"
int main() {
	Out o("trap_sleep_velocity");
	for (int activate = 0; activate < 2; ++activate) {
		World w(0.005f); add_plane(w, 0.5f);
		BodyID b = add_box(w, Vec3(0.1f, 0.1f, 0.1f), RVec3(0, 0, 0.1), 2650, 0.5f);
		for (int i = 0; i < 400; ++i) w.step();
		bool asleep = !w.bi().IsActive(b);
		if (activate) w.bi().ActivateBody(b);
		w.bi().SetLinearVelocity(b, Vec3(2, 0, 0));
		Vec3 v_after_set = w.bi().GetLinearVelocity(b);
		RVec3 p0 = w.bi().GetPosition(b);
		for (int i = 0; i < 100; ++i) w.step();
		Row r; r.kb("activate_first", activate).kb("asleep_before", asleep).kv("v_read_back", v_after_set.GetX()).kv("moved_m", (w.bi().GetPosition(b) - p0).Length()); o.add(r);
	}
}
