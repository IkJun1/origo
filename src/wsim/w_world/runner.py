"""물리 프로세스의 바깥 고리(4.1절): 틱 진행, 프레임 쓰기, 렌더·소리·B 프로세스, 잠금 걸음(7.1절), 모듈별 타이머(8.3절)."""
import multiprocessing as mp
import time
import numpy as np
from ..o_optics.bus import Bus, WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, SOUND_READY, SOUND_DONE, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, OBS_READY
from ..i_interface import contract, body_spec as bs
from .clock import PERIODS
from ..m_matter.ledger import LedgerError

MAX_SLOTS = 16384


def slot(ids):
    return np.asarray(ids, np.uint32) & 0x7FFFFF        # Jolt BodyID의 인덱스 비트


FAKE = dict(      # 아직 없는 모듈은 8.1절 예산만큼 시간을 쓴다: (주기 틱, 1회 ms)
    water=(20, 0.28), heat=(50, 0.5), fire=(50, 0.5), air=(250, 9.4), shape_events=(500, 12.5), sound_rays=(500, 7.5))


def busy(ms):
    t = time.perf_counter() + ms * 1e-3
    while time.perf_counter() < t: pass


class Timers(dict):
    def add(self, k, dt): self[k] = self.get(k, 0.0) + dt


class Runner:
    def __init__(self, world, render=True, sound=True, b_procs=True, e_every=0, fake=FAKE, observer=None, delay_ticks=bs.DELAY_TICKS):
        self.delay_ctl = delay_ticks // PERIODS['control']
        self.w = world; self.t = Timers(); self.ctx = mp.get_context('spawn'); self.procs = []
        n = len(world.agents)
        self.bus = Bus(MAX_SLOTS, n, bs.CAMERA['res'])          # 칸 = Jolt 몸체 인덱스
        self.ids = np.array(world.core.ids(), np.uint32)
        self.render = render; self.sound = sound; self.b_procs = b_procs; self.observer = observer
        self.fake = fake or {}
        for name, (period, ms) in self.fake.items():
            world.periodic.append((period, lambda tick, ms=ms, name=name: self._fake(name, ms)))
        world.on_frame.append(self._frame)
        self.prev = np.zeros(0, np.uint32); self.first_frame = True
        self.queue = []                                   # B 명령 대기열(7.1절 지연)
        self.S = np.zeros(n, contract.SENSE)
        self.rejected = 0; self.frame_tick = -1; self.kicks = None
        if render:
            a, b = self.ctx.Pipe(); from ..o_optics import render as R
            p = self.ctx.Process(target=R.main, args=(self.bus.args(), b, e_every), daemon=True); p.start(); self.procs.append(p); self.rconn = a
            a.send(self.package())
        if sound:
            a, b = self.ctx.Pipe(); from ..a_acoustics import sound as S
            p = self.ctx.Process(target=S.main, args=(self.bus.args(), b), daemon=True); p.start(); self.procs.append(p); self.sconn = a
        self.bconn = []
        if b_procs:
            from ..i_interface import b_mock
            for k in range(n):
                a, b = self.ctx.Pipe(); p = self.ctx.Process(target=b_mock.main, args=(k, b, self.bus.args() if render else None, render), daemon=True); p.start(); self.procs.append(p); self.bconn.append(a)
        t0 = time.perf_counter()
        while (render and not self.bus.ctr[RENDER_READY]) or (sound and not self.bus.ctr[SOUND_READY]):
            if time.perf_counter() - t0 > 300: raise RuntimeError('render/sound process did not start')
            time.sleep(0.01)

    def package(self):
        c = self.w.core
        meshes = {slot(b): (c.spec(b)['rev'], c.triangles(b)) for b in self.ids if b != self.w.terrain_body}
        torso = [slot(a['torso']) for a in self.w.agents]
        return dict(terrain=c.triangles(self.w.terrain_body), meshes=meshes, torso_slots=torso)

    def _fake(self, name, ms):
        t = time.perf_counter(); busy(ms); self.t.add('fake_' + name, time.perf_counter() - t)

    def _frame(self, tick):
        """시각 경계: 앞 프레임을 렌더가 가져갈 때까지 기다린 뒤(한 프레임 겹침) 깨어 있는 몸체와 막 잠든 몸체의 자세를 쓴다. NaN 검사."""
        t = time.perf_counter()
        if self.render:
            while self.bus.ctr[TAKEN] < self.bus.ctr[WRITTEN] and not self.bus.ctr[STOP]:
                if not self.procs[0].is_alive(): raise RuntimeError('render process died')
                time.sleep(0)
        t1 = time.perf_counter(); self.t.add('wait_render', t1 - t)
        act = self.w.core.active_ids()
        ids = np.array(self.w.core.ids(), np.uint32) if self.first_frame else np.union1d(act, self.prev)   # 깨어 있는 몸체 + 막 잠든 몸체
        self.first_frame = False; self.prev = act
        P = np.empty((len(ids), 7), np.float32); R = np.empty(len(ids), np.uint32); A = np.empty(len(ids), np.uint8)
        self.w.core.poses_into(ids, P, R, A)
        self.w.check_state((P,))                     # 정지 규칙: 프레임마다
        sl = slot(ids); self.bus.pose[sl] = P; self.bus.rev[sl] = R; self.bus.active[sl] = A
        self.bus.ctr[WRITTEN] = tick; self.frame_tick = tick
        self.t.add('frame_export', time.perf_counter() - t1)

    def control_tick(self):
        w = self.w; k = w.clock.tick; n = len(w.agents)
        t = time.perf_counter()
        # 1) 감각 묶음 S_k를 보낸다(B가 있으면)
        if self.b_procs:
            S = contract.build_senses(w, k, max(self.frame_tick, 0), self.S)
            mv = memoryview(S.view(np.uint8)); sz = contract.SENSE.itemsize
            for i, cn in enumerate(self.bconn): cn.send_bytes(mv[i * sz:(i + 1) * sz])
            self.queue.append(k)
        t1 = time.perf_counter(); self.t.add('sense_build', t1 - t)
        # 2) 지연 40 ms가 지난 명령 C_{k-20틱}를 받는다(오지 않았으면 기다린다: 결정론)
        rows = np.stack([contract.zero_row()] * n); grips = [(0, 0)] * n
        if self.b_procs and len(self.queue) > self.delay_ctl:
            kk = self.queue.pop(0)
            for i, cn in enumerate(self.bconn):
                while not cn.poll(1.0):
                    if not all(p.is_alive() for p in self.procs): raise RuntimeError('a child process died')
                rows[i], grips[i], why = contract.unpack_cmd(cn.recv_bytes(), kk)
                if why: self.rejected += 1
        t2 = time.perf_counter(); self.t.add('wait_b', t2 - t1)
        for i, (gl, gr) in enumerate(grips):
            for h, g in enumerate((gl, gr)):
                if g == 1: w.core.grip(i, h)
                elif g == 2: w.core.release(i, h)
        if self.kicks: self.kicks(k)
        t3 = time.perf_counter(); self.t.add('ctl_python', t3 - t2)
        tj0 = w.core.timers()
        w.control_tick(rows)
        tj1 = w.core.timers()
        self.t.add('jolt', tj1['jolt_s'] - tj0['jolt_s']); self.t.add('step_hook', tj1['hook_s'] - tj0['hook_s']); self.t.add('contact_read', tj1['read_s'] - tj0['read_s'])
        n_ev = sum(len(e) for e in w.events['start'])
        if self.sound: self.sconn.send((w.clock.tick, n_ev))
        self.t.add('control_tick_total', time.perf_counter() - t3)

    def run(self, sim_s):
        n = int(round(sim_s / 0.01)); t0 = time.perf_counter()
        for _ in range(n): self.control_tick()
        if self.render:
            while self.bus.ctr[RENDERED] < self.bus.ctr[WRITTEN]: time.sleep(0)
        return time.perf_counter() - t0

    def close(self):
        self.bus.ctr[STOP] = 1
        for cn in self.bconn: cn.send_bytes(b'')
        for p in self.procs: p.join(10)
        for p in self.procs:
            if p.is_alive(): p.terminate()
        self.bus.close()
