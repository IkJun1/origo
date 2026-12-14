"""렌더가 메시를 기다리는 동안 새 장면이 와도 멈추지 않는다(A152, human-mind 보고: 약 4만 결정 뒤 'stale mesh' 교착). 기준은 돌리기 전에 적었다:
- 사람 0이 죽어 눕기를 마치는 제어 틱(몸통 형상 판이 바뀌고 같은 틱에 사체가 되어 칸 표·새 장면을 보낸다)에 프레임이 든 때를 골라 렌더를 켜고 돌리면,
  사체가 생긴 뒤 50 제어 틱을 60초 안에 마치고 렌더 프로세스가 살아 있으며 그 뒤 프레임도 그린다(RENDERED가 사체 틱보다 크다).
  고치기 전에는 렌더가 그 프레임의 몸통 메시를 기다리다 새 장면을 버리고(메시는 새 장면에 들어 있어 따로 오지 않는다) 물리와 함께 멈췄다."""
import threading
import numpy as np
from origo.w_world.world import World
from origo.w_world.runner import Runner
from origo.o_optics.bus import RENDERED, STOP
from origo.i_interface import contract
from origo.b_body import physiology as P


def test_scene_reset_while_waiting_for_mesh():
    w = World(seed=0, threads=2)
    for i in range(2): w.add_agent(3.0 * i, 0.0, 0.0)
    for _ in range(21): w.control_tick(np.tile(contract.zero_row(), (2, 1)))   # 사체 틱이 (605, 610]: 프레임 608이 든다(눕기 마침 = 사체)
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None); hung = threading.Event()
    def stop(): hung.set(); r.bus.ctr[STOP] = 1
    t = threading.Timer(60.0, stop); t.start()
    try:
        w.physio.T[0] = P.COLD_DEAD - 1.0; w.physio.dead[0] = True; w.physio.out[0] = True
        while len(w.agents) == 2 and not hung.is_set(): r.control_tick()
        k0 = w.clock.tick; assert k0 == 610, k0
        for _ in range(50):
            if hung.is_set(): break
            r.control_tick()
        assert not hung.is_set(), 'physics and render stopped'
        assert r.procs[0].is_alive() and r.bus.ctr[RENDERED] > k0, (r.bus.ctr[RENDERED], k0)
    finally:
        t.cancel(); r.close()
