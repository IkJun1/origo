"""물리 프로세스의 바깥 고리(4.1절): 틱 진행, 프레임 쓰기, 렌더·소리·B 프로세스, 잠금 걸음(7.1절), 모듈별 타이머(8.3절)."""
import multiprocessing as mp
import time
import numpy as np
from ..o_optics.bus import Bus, WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, SOUND_READY, SOUND_DONE, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, OBS_READY, SENSE_SEQ, RING
from ..i_interface import contract, body_spec as bs
from .clock import PERIODS
from ..m_matter.ledger import LedgerError

MAX_SLOTS = 16384
SUN_TICKS = 30_000


def slot(ids):
    return np.asarray(ids, np.uint32) & 0x7FFFFF        # Jolt BodyID의 인덱스 비트


FAKE = dict()      # 아직 없는 모듈은 8.1절 예산만큼 시간을 쓴다: 이름 -> (주기 틱, 1회 ms). 형상 사건은 EXP01, 열·불·공기는 EXP03, 물은 ①에서 실제 모듈로 바꿨다


def busy(ms):
    t = time.perf_counter() + ms * 1e-3
    while time.perf_counter() < t: pass


def terrain_pkg(w):
    """지형 그림(세계 좌표): 자연 세계는 풀 덮임 색 단계, 아니면 흙 한 색."""
    from ..m_matter import materials
    soil = materials.get('soil')['color']; T = w.all_terrain_tris()
    return w.nature.terrain_bins(T, soil) if w.nature.enabled else [(T, soil)]


def skin_kinds(w):
    """칸 -> 겉모습 종류(A134): 개체 몸(몸통·위팔·아래팔·손)과 통째 동물(산 것·사체, 토끼·사슴·표범)."""
    k = {}
    for a, p in zip(w.agents, w.person_of):
        for name in ('torso', 'upper', 'fore', 'hand'):
            for b in np.atleast_1d(a[name]): k[int(slot(b))] = f'{name}/{p}'   # 사람마다 겉모습 묶음(A135, skin.LOOKS)
    for o, st in w.animals.a.items():
        b = w.objects.get(o, {}).get('body')
        if b is not None: k[int(slot(b))] = 'deer' if st['sp'].startswith('deer') else 'leopard' if st['sp'] == 'leopard' else 'hare'
    return k


def package(w):
    """렌더·관찰자 프로세스에 보낼 전체 장면: 칸별 (revision, 충돌 형상 삼각형), 지형(세계 좌표), 색, 개체 몸통 칸."""
    c = w.core; ids = np.array(c.ids(), np.uint32)
    meshes = {int(slot(b)): (c.spec(b)['rev'], c.triangles(b)) for b in ids if b != w.terrain_body}
    torso = [int(slot(a['torso'])) for a in w.agents]
    from ..m_matter import materials
    colors = {int(slot(v['body'])): w.fire.colors.get(o, materials.get(v['material'])['color']) for o, v in w.objects.items() if v['body'] is not None}   # 물체별 색(익음·썩음·털빛)이 먼저(A162)
    for a in w.agents:
        for b in [a['torso'], *a['upper'], *a['fore'], *a['hand']]: colors[int(slot(b))] = materials.SKIN
    marks = {int(slot(w.objects[o]['body'])): w.marks.mesh(o) for o in w.marks.segs if w.objects[o]['body'] is not None}
    return dict(terrain=w.all_terrain_tris(), terrain_color=materials.get('soil')['color'], meshes=meshes, torso_slots=torso, colors=colors, skins=skin_kinds(w), water=w.water.mesh(force=True), ice=w.ice.mesh(force=True), snow=w.water.snow_mesh(force=True), marks=marks, sun=w.sky.light(w.clock.tick - w.clock.tick % SUN_TICKS),   # 해는 SUN_TICKS마다 바꾼다: 복원한 장면도 같은 해(복원 뒤 영상이 비트 같게)
                
                **(dict(terrain_bins=w.nature.terrain_bins(w.all_terrain_tris(), materials.get('soil')['color']), far=w.chunks.far_mesh(), sky=True) if w.nature.enabled else {}))


class Timers(dict):
    def add(self, k, dt): self[k] = self.get(k, 0.0) + dt


class Runner:
    def __init__(self, world, render=True, sound=True, b_procs=True, e_every=0, fake=FAKE, observer=None, delay_ticks=bs.DELAY_TICKS, corrupt_every=0, b_voice=(), b_body=None, agent_slots=0):
        """b_body: B 프로세스(ARCHITECTURE 15.1절) 인자 dict(seed, spec, cring_args, policy). 없으면 개체마다 B 흉내(`b_mock`).
        agent_slots: 버스 개체 칸 수의 하한(관찰자로 개체 수가 다른 장면으로 바꿀 때, 남는 칸은 쓰지 않는다)."""
        self.delay_ctl = delay_ticks // PERIODS['control']
        self.w = world; self.t = Timers(); self.ctx = mp.get_context('spawn'); self.procs = []
        world.acoustics.remote = sound; world.acoustics.last_job = None; self.sent = []   # 앞서(장면 만들기) 그린 작업은 소리 프로세스에 없다
        n = len(world.agents); nb = max(n, agent_slots, 1 + max([p['seat'] for p in world.people], default=-1))   # 칸 = 사람 자리(A135): 죽은 사람 자리도 센다
        spec = (b_body or {}).get('spec', 'basic')
        self.bus = Bus(MAX_SLOTS, nb, bs.HUMAN['res'] if spec == 'human' else bs.CAMERA['res'], spec=spec)          # 칸 = Jolt 몸체 인덱스
        self.ids = np.array(world.core.ids(), np.uint32)
        self.render = render; self.sound = sound; self.b_procs = b_procs; self.observer = observer
        self.fake = fake or {}
        for name, (period, ms) in self.fake.items():
            world.periodic.append((period, lambda tick, ms=ms, name=name: self._fake(name, ms)))
        world.on_frame.append(self._frame)
        self.prev = np.zeros(0, np.uint32); self.first_frame = True; self.gone = set()   # gone: 앞 프레임 뒤 지운 칸(막 잠든 몸체 목록에서 뺀다)
        self.queue = []; self.seq = 0                     # B 명령 대기열(7.1절 지연): (묶음 번호, 틱)
        self.S = np.zeros(nb, self.bus.sense.dtype)
        self.slots = []; self.dead_eye = {}; self._seats()   # slots: 개체 번호 → 버스 칸(세계 사람 표의 자리, A135)
        self.rejected = 0; self.frame_tick = -1; self.prev_frame = -1; self.kicks = None; self.driver = None; self.voices = np.zeros((n, 160), np.float32)
        if render:
            a, b = self.ctx.Pipe(); from ..o_optics import render as R
            p = self.ctx.Process(target=R.main, args=(self.bus.args(), b, e_every), daemon=True); p.start(); b.close(); self.procs.append(p); self.rconn = a
            try: a.send(self.package())
            except BrokenPipeError: self.close(); raise RuntimeError('a child process died at start (see its traceback above)') from None
        self.oconn = None; self.paused = False; self.speed = None; self.saved = None; self.cam_chunk = None; self.map_tick = -1
        self.step_n = 0; self.status_wall = 0.0                # 정지 중 한 걸음(제어 틱 수), 관찰자 상태 줄을 마지막으로 보낸 벽시계
        self.on_restart = None    # 관찰자 '처음부터': 새 World를 돌려준다(실험 보기가 장면을 다시 만든다)
        self.on_world = None      # 복원으로 세계가 바뀐 뒤 부른다(새 World)
        self.status_extra = None  # 관찰자 상태 줄에 더할 dict를 돌려준다(실험 기록 등)
        self.on_command = None    # 실행기가 모르는 관찰자 명령(놓기·조종, A121): 알림 글을 돌려준다. 개체가 늘면 빈 버스 칸을 준다
        self.notes = []           # 관찰자 알림으로 보낼 글(놀이터 동작 결과 등)
        self.listen = None; self._abuf = []; self._lv = np.zeros((0, 2))   # 관찰자 듣기(후속 14): 고른 개체 두 귀 소리, 개체별 발성·귀 크기(상태 줄 사이 최대 Pa)
        self.view_only = False    # 관찰자는 보기만(Env: 세계는 C 행동 열로만 바뀌어야 기록·재생이 맞는다). 저장·복원·찌르기·놓기를 받지 않는다
        self._pace = None
        self.idle = None; self._resume = None; self._waiting = None; self.bconn = None   # Env 저장·복원(snapshot / load_snapshot)
        if observer:
            a, b = self.ctx.Pipe(); from ..i_interface import observer as O
            p = self.ctx.Process(target=O.main, args=(self.bus.args(), b), kwargs=observer, daemon=True); p.start(); b.close(); self.procs.append(p); self.oconn = a
            try: a.send(self.package())
            except BrokenPipeError: self.close(); raise RuntimeError('a child process died at start (see its traceback above)') from None
        if sound:
            a, b = self.ctx.Pipe(); from ..a_acoustics import sound as S
            p = self.ctx.Process(target=S.main, args=(self.bus.args(), b), daemon=True); p.start(); b.close(); self.procs.append(p); self.sconn = a; self.sproc = p
        self.bprocs = []
        if b_procs and b_body is not None:
            from ..b_body import process as BP
            self.bconn, bc = self.ctx.Pipe()                    # B 상태 묻기(스냅숏)
            p = self.ctx.Process(target=BP.main, args=(self.bus.args(),), kwargs=dict(b_body, wait_image=render, conn=bc), daemon=True); p.start(); bc.close(); self.procs.append(p); self.bprocs.append(p)
        elif b_procs:
            from ..i_interface import b_mock
            for k in range(n):
                p = self.ctx.Process(target=b_mock.main, args=(k, self.bus.args(), render, corrupt_every, k in b_voice), daemon=True); p.start(); self.procs.append(p); self.bprocs.append(p)
        t0 = time.perf_counter()
        while (render and not self.bus.ctr[RENDER_READY]) or (sound and not self.bus.ctr[SOUND_READY]) or (observer and not self.bus.ctr[OBS_READY]):
            if not all(p.is_alive() for p in self.procs): self.close(); raise RuntimeError('a child process died at start (render/sound/observer/B: see its traceback above)')
            if time.perf_counter() - t0 > 300: raise RuntimeError('render/sound process did not start')
            time.sleep(0.01)

    def package(self):
        self.w.changed.clear(); self.w.removed.clear()          # 전체 장면에 다 들어 있다
        pkg = package(self.w); t = [0] * len(self.S)             # 눈 카메라는 버스 칸 순서: 죽은 칸의 눈은 사체에 둔다(그 영상은 B가 버린다)
        for i, sl in enumerate(self.slots): t[sl] = pkg['torso_slots'][i]
        for sl, b in self.dead_eye.items(): t[sl] = b
        pkg['torso_slots'] = t; pkg['obs_torso'] = [t[sl] for sl in range(len(t)) if sl in self.slots or sl in self.dead_eye]   # 관찰자: 쓰지 않는 칸은 뺀다
        return pkg

    def mesh_changed(self):
        """형상이 바뀌었거나 새로 생긴 몸체의 메시, 지운 칸, 바뀐 색(탄 정도)을 렌더·관찰자에 보낸다(revision 규칙 5: 메시를 먼저)."""
        w = self.w; conns = [c for c in (self.rconn if self.render else None, self.oconn) if c is not None]
        self.gone |= w.removed
        if getattr(w, 'terrain_changed', False) and not getattr(w, 'scene_reset', False):   # 파기(A89): 지형만
            w.terrain_changed = False; t = terrain_pkg(w)
            for c in conns: c.send(('terrain', t))
        if getattr(w, 'scene_reset', False):                     # 창을 옮겼다(A79): 전체 장면
            w.terrain_changed = False
            w.scene_reset = False; pkg = self.package(); self.first_frame = True      # 새 창의 잠든·움직이지 않는 몸체 자세도 다음 프레임에 쓴다
            self.ids = np.array(w.core.ids(), np.uint32)
            for c in conns: c.send(('reset', pkg))
            return
        msgs = []
        if conns:
            from ..m_matter import materials
            col = {v['body']: w.fire.colors.get(o, materials.get(v['material'])['color']) for o, v in w.objects.items() if v['body'] in w.changed}
            msgs += [('remove', s) for s in sorted(w.removed)]
            sk = skin_kinds(w) if w.changed else {}
            msgs += [('mesh', int(slot(b)), w.core.spec(b)['rev'], w.core.triangles(b), col.get(b), sk.get(int(slot(b)))) for b in sorted(w.changed)]
            msgs += [('color', int(slot(w.objects[o]['body'])), w.fire.colors[o]) for o in sorted(w.recolor) if w.objects[o]['body'] is not None]
            msgs += [('marks', int(slot(w.objects[o]['body'])), w.marks.mesh(o)) for o in sorted(w.marks.changed) if w.objects[o]['body'] is not None]
            if w.clock.tick % SUN_TICKS == 0: msgs.append(('sun', w.sky.light(w.clock.tick)))   # 해 조명은 모의 1분마다(해가 0.25° 움직인다)
            if w.clock.tick % PERIODS['water'] == 0:
                wm = w.water.mesh()
                if wm is not None: msgs.append(('water', wm))
                im = w.ice.mesh()
                if im is not None: msgs.append(('ice_sheet', im))
                sm = w.water.snow_mesh()
                if sm is not None: msgs.append(('snow', sm))
        for c in conns:
            for m in msgs: c.send(m)
        w.changed.clear(); w.removed.clear(); w.recolor.clear(); w.marks.changed.clear()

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
        gone = self.gone | self.w.removed; self.gone = set()
        prev = self.prev[~np.isin(self.prev & 0x7FFFFF, np.fromiter(gone, np.uint32, len(gone)))] if gone else self.prev   # 그 사이 지운 몸체(빚은 점토, 다 탄 장작)는 읽지 않는다
        ids = np.array(self.w.core.ids(), np.uint32) if self.first_frame else np.union1d(act, prev)   # 깨어 있는 몸체 + 막 잠든 몸체
        self.first_frame = False; self.prev = act
        P = np.empty((len(ids), 7), np.float32); R = np.empty(len(ids), np.uint32); A = np.empty(len(ids), np.uint8)
        self.w.core.poses_into(ids, P, R, A)
        self.w.check_state((P,))                     # 정지 규칙: 프레임마다
        sl = slot(ids); self.bus.pose[sl] = P; self.bus.rev[sl] = R; self.bus.active[sl] = A
        self.bus.gaze[self.slots] = self.w.gaze; self.bus.gaze_yaw[self.slots] = self.w.gaze_yaw   # 눈 카메라 숙임·좌우(자세와 같은 프레임)
        self.bus.ctr[WRITTEN] = tick; self.prev_frame = self.frame_tick; self.frame_tick = tick
        self.t.add('frame_export', time.perf_counter() - t1)

    def observer_commands(self):
        """관찰자 명령(제어 틱 경계): 정지·배속·저장·복원·찌르기. 찌르기는 상한을 건 충격량이고 기록돼 재생된다."""
        from ..i_interface.observer import POKE_N_S
        from .world import World
        while self.oconn is not None and self.oconn.poll():
            m = self.oconn.recv()
            if m[0] == 'listen': self.listen = None if int(m[1]) < 0 else int(m[1]); self._abuf = []; continue   # 보기만이어도 된다(세계를 바꾸지 않는다)
            if self.view_only and m[0] not in ('pause', 'speed', 'step', 'cam'): self.notes.append('보기만 합니다(C가 조종하는 세계는 C 행동으로만 바뀐다)'); continue
            if m[0] == 'pause': self.paused = m[1]; self.step_n = 0
            elif m[0] == 'speed': self.speed = float(m[1])
            elif m[0] == 'step': self.step_n += int(m[1])
            elif m[0] == 'save': self.saved = self.w.save(); self.send_status('saved')
            elif m[0] == 'restore':
                if self.saved is None: self.send_status('no_save'); continue
                self.restore(self.saved)
                if self.on_world: self.on_world(self.w)
                self.send_status('restored')
            elif m[0] == 'restart':
                if self.on_restart is None: self.send_status('no_restart'); continue
                self._swap(self.on_restart(*m[1:])); self.saved = None; self.send_status('restarted')   # m[1]: 바꿀 장면 이름(없으면 같은 장면)
            elif m[0] == 'cam': self.cam_chunk = (int(np.floor((m[1] + 64.0) / 128.0)), int(np.floor((m[2] + 64.0) / 128.0)))
            elif m[0] == 'poke':
                b = int(self.ids[np.nonzero((self.ids & 0x7FFFFF) == m[1])[0][0]]) if (self.ids & 0x7FFFFF == m[1]).any() else None
                if b is None: continue
                J = np.asarray(m[2], np.float32); n = np.linalg.norm(J)
                if n > POKE_N_S: J *= POKE_N_S / n
                self.w.poke(b, J, np.asarray(m[3], float)); o = self.w.body_obj.get(b)
                self.send_status('poked:' + (self.w.objects[o]['material'] if o is not None else 'body'))
            elif self.on_command is not None:
                ev = self.on_command(m); self.first_frame = True; self.ids = np.array(self.w.core.ids(), np.uint32)   # 놓은 잠든 몸체(나무)의 자세도 쓴다, 찌르기 번호
                if self._seats(): self._rescene()
                if ev: self.notes.append(ev)

    def hear(self):
        """관찰자 소리(후속 14): 개체별 발성·귀 소리 크기의 최대(Pa, 상태 줄마다 비운다)를 모으고, 고른 개체(listen)의 두 귀 소리를 0.1초마다 보낸다
        (16비트 두 채널, 1 Pa = 전체 눈금의 0.1: 94 dB가 −20 dBFS). 모의 시간 그대로라 배속이면 빨라진다."""
        if self.oconn is None: return
        w = self.w; n = len(w.agents); out = w.acoustics.out
        if len(self._lv) != n: self._lv = np.zeros((n, 2))
        if len(self.voices) == n: self._lv[:, 0] = np.maximum(self._lv[:, 0], np.sqrt(np.mean(np.square(self.voices, dtype=float), 1)))
        if out is None or len(out) != n: return
        self._lv[:, 1] = np.maximum(self._lv[:, 1], np.sqrt(np.mean(np.square(out, dtype=float), (1, 2))))
        if self.listen is None or self.listen >= n: return
        self._abuf.append(out[self.listen])
        if len(self._abuf) >= 10:
            a = np.concatenate(self._abuf, 1); self._abuf = []
            self.oconn.send(('audio', out.shape[-1] * 100, (np.clip(a.T * 0.1, -1, 1) * 32767).astype('<i2').tobytes()))

    def send_status(self, event=None):
        """관찰자 상태 줄: 모의 시간, 저장 여부, 개체마다 손에 쥔 것(재료), 실행기가 더하는 것. event: 방금 한 일(알림)."""
        if self.oconn is None: return
        w = self.w; A = []
        for k in range(len(w.agents)):
            held = []
            for h in (0, 1):
                b = int(w.core.gripped(k, h)); o = w.body_obj.get(b) if b >= 0 else None
                held.append(None if o is None else w.objects[o]['material'])
            db = lambda pa: None if pa < 2e-4 else round(float(20 * np.log10(pa / 2e-5)))   # dB SPL, 20 dB(바람 없는 방) 밑은 없음
            sig = w.physio.sig[k] if k < len(w.physio.sig) else None
            A.append(dict(held=held, body=None if sig is None else [round(float(x), 3) for x in sig],
                          voice_db=db(self._lv[k, 0]) if k < len(self._lv) else None, ear_db=db(self._lv[k, 1]) if k < len(self._lv) else None))
        if event is None and self.notes: event = 'note:' + self.notes.pop(0)
        self._lv[:] = 0.0
        d = dict(t=float(w.clock.time), saved=self.saved is not None, restart=self.on_restart is not None, agents=A, event=event, sound=bool(self.sound), listen=self.listen)
        if self.status_extra: d.update(self.status_extra())
        self.oconn.send(('status', d)); self.status_wall = time.perf_counter()

    def follow_camera(self):
        """개체가 없는 세계: 상세 창이 자유 시점의 청크로 간다(A97). 창 밖에서 움직이던 물체는 그 자세로 언다(속도를 잃는다)."""
        w = self.w
        if self.cam_chunk is None or w.agents or tuple(self.cam_chunk) == tuple(w.detail_chunk): return
        from .chunks import HALF as CH
        if not all(0 <= c + CH < 2 * CH for c in self.cam_chunk): return
        if w.clock.tick % 5: return
        try: w.move_detail(self.cam_chunk, freeze_awake=True)                   # 창 밖에서 움직이던 물체(동물이 건드린 돌 등)는 그 자세로 언다
        except RuntimeError: pass                                         # 옮길 수 없는 때(깨어 있는 물체 등): 다음에 다시

    def send_map(self):
        """관찰자에 세계 지도 PNG(모의 10초마다)."""
        import cv2
        from .nature import lake_chunks
        w = self.w; img = w.chunks.map_rgb(detail=[w.detail_chunk, *w.side], cam=self.cam_chunk, streams=w.streams, lakes=lake_chunks(w.seed) if w.nature.enabled else ())
        self.oconn.send(('map', cv2.imencode('.png', cv2.cvtColor(img, cv2.COLOR_RGB2BGR))[1].tobytes()))

    def restore(self, blob):
        """세계를 스냅숏으로 바꾸고 렌더·관찰자에 전체 장면을 다시 보낸다(5절 복원 절차 7)."""
        from .world import World
        self._swap(World.restore(blob, self.w.threads))

    def _swap(self, w):
        """세계를 w(복원한 것이거나 새로 만든 같은 장면)로 바꾸고 렌더·관찰자에 전체 장면을 다시 보낸다."""
        periodic = self.w.periodic
        self.w = w; self.w.periodic = periodic; self.w.on_frame.append(self._frame)
        if self.sound: self.w.acoustics.remote = True; self.sconn.send(('replay', self.w.acoustics.jobs)); self.sent = [j['tick'] for j in self.w.acoustics.jobs[-2:]]
        self.ids = np.array(self.w.core.ids(), np.uint32); self.first_frame = True; self.frame_tick = self.prev_frame = -1   # 새 시간선: 앞 프레임이 없다
        self._seat_key = None; self._seats()                  # 칸 표는 세계 사람 표에서(복원한 세계도 같은 자리)
        # shortcut: 세계 blob 복원(관찰자 되돌리기)은 지연 안의 B 명령 대기열을 버린다. C 학습의 Env 스냅숏은 대기열을 담는다(load_snapshot, A115)
        if self.queue: self._wait_b(self.queue[-1][0])
        self.queue.clear()
        pkg = self.package()
        if self.render: self.rconn.send(('reset', pkg))
        if self.oconn: self.oconn.send(('reset', pkg))

    def snapshot(self):
        """잠금 걸음 쉼의 스냅숏(Env 저장, ARCHITECTURE 15.15): 물리가 명령 q를 기다리고(_wait_b 안에서만 부른다) B가 C의 행동 q를 기다리는 때.
        세계 + 실행기(지연 대기열, 묶음 번호, 프레임 시각) + B가 아직 읽지 않은 감각 묶음과 그 프레임 영상 + B 상태(관측 q 포함)."""
        from ..o_optics.bus import RENDERED, Bus as _B
        q, kk = self._waiting; bus = self.bus
        if self.render:
            while bus.ctr[RENDERED] < bus.ctr[WRITTEN] and not bus.ctr[STOP]: time.sleep(0)
        self.bconn.send('state'); b = self.bconn.recv()
        if b['seq'] != q: raise RuntimeError(f'snapshot: B waits for {b["seq"]}, physics for {q}')
        seqs = [q] + [x for x, _ in self.queue]
        # 영상은 B가 아직 읽지 않은 묶음(q 뒤)의 프레임만: q의 감각·관측은 B 상태에 있다. q의 프레임까지 넣으면 4프레임이 되어 고리(3)에서 이미 덮였을 수 있다
        fts = {int(bus.sense[x % RING]['frame_tick'][0]) for x in seqs[1:]} | {self.frame_tick, self.prev_frame}
        img = {}
        for ft in sorted(f for f in fts if f >= 0):
            sl = _B.img_slot(ft)
            if (bus.img_tick[sl] == ft).all(): img[ft] = bus.img[sl].copy()
            elif self.render and ft != self.frame_tick: raise RuntimeError(f'snapshot: frame {ft} image is gone')
        return dict(world=self.w.save(), waiting=(q, kk), queue=list(self.queue), seq=self.seq, prev_frame=self.prev_frame, frame_tick=self.frame_tick,
                    sense={x: bus.sense[x % RING].copy() for x in seqs}, img=img, gaze=bus.gaze.copy(), gaze_yaw=bus.gaze_yaw.copy(), b=b)

    def load_snapshot(self, snap):
        """snapshot을 이 실행기에 건다(세계는 World.restore(snap['world'])로 만들어 넘긴 뒤). 첫 control_tick은 명령 q 기다리기부터다."""
        from ..o_optics.bus import Bus as _B
        bus = self.bus; self._resume = tuple(snap['waiting']); self.queue = list(snap['queue']); self.seq = snap['seq']
        self.prev_frame = snap['prev_frame']; self.frame_tick = snap['frame_tick']
        for x, S in snap['sense'].items(): bus.sense[x % RING] = S
        for ft, im in snap['img'].items(): sl = _B.img_slot(ft); bus.img[sl] = im; bus.img_tick[sl] = ft
        bus.gaze[:] = snap['gaze']; bus.gaze_yaw[:] = snap.get('gaze_yaw', 0.0); bus.ctr[SENSE_SEQ] = self.seq - 1
        if self.sound: self.sconn.send(('replay', self.w.acoustics.jobs)); self.sent = [j['tick'] for j in self.w.acoustics.jobs[-2:]]

    def reload(self, snap):
        """Env 되돌리기(A147): 프로세스를 다시 띄우지 않고 스냅숏 snap(snapshot())으로. 물리가 명령을 기다리는 동안(idle) 부른다.
        렌더·소리를 비우고 카운터를 새 시간선으로 돌린 뒤 세계를 바꾸고(_swap), B에 상태를 넘긴다. 부른 쪽은 지금 제어 틱을 버린다(Reload)."""
        from .world import World
        bus = self.bus; alive = lambda: all(p.is_alive() for p in self.procs)
        while self.render and bus.ctr[RENDERED] < bus.ctr[WRITTEN] and not bus.ctr[STOP]:
            if not alive(): raise RuntimeError('a child process died')
            time.sleep(0)
        while self.sound and self.sent and bus.ctr[SOUND_DONE] < self.sent[-1] and not bus.ctr[STOP]:
            if not alive(): raise RuntimeError('a child process died')
            time.sleep(0)
        w = World.restore(snap['world'], self.w.threads)
        import gc; gc.collect()                              # 옛 세계는 순환 참조라 자동 수집이 늦다(파이썬 객체는 적고 코어 메모리가 크다): 되돌릴 때마다 쌓였다
        self.queue.clear()                                   # _swap이 B 명령을 기다리지 않게(대기열은 load_snapshot이 스냅숏 것으로)
        if self.render: bus.ctr[[WRITTEN, TAKEN, RENDERED]] = -1; bus.img_tick[:] = -1; bus.ctr[RENDER_READY] = 0
        if self.sound: bus.ctr[SOUND_DONE] = -1
        bus.cmd_seq[:] = snap['waiting'][0] - 1
        self._swap(w); self.load_snapshot(snap)
        while self.render and not bus.ctr[RENDER_READY] and not bus.ctr[STOP]:   # 렌더가 새 장면을 받기 전에 다음 프레임을 그리지 않게
            if not alive(): raise RuntimeError('a child process died')
            time.sleep(0)
        self.bconn.send(('load', snap['b']))

    def control_tick(self):
        self.observer_commands()
        if self.oconn is not None:
            self.follow_camera()
            if time.perf_counter() - self.status_wall > 0.2 or self.paused or self.notes: self.send_status()   # 정지 중 한 걸음은 틱마다
            if self.w.clock.tick // 5000 != self.map_tick: self.map_tick = self.w.clock.tick // 5000; self.send_map()
        w = self.w; k = w.clock.tick; n = len(w.agents)
        if n != len(self.slots): raise RuntimeError('agent count changed without a corpse record (runner keeps one bus slot per agent)')
        t = time.perf_counter()
        if self._resume is None:                              # 스냅숏에서 되살린 첫 틱은 감각을 이미 보냈다(명령 q를 기다리던 자리부터)
            # 1) 감각 묶음 S_k를 보낸다(B가 있으면). 청각은 앞 제어 틱 작업의 블록(소리 프로세스가 한 틱 동안 합성한다)
            if self.sound and len(self.sent) >= 2:                # 한 작업 앞 블록: 소리 프로세스가 물리 한 틱 동안 합성한다(청각 30 ms 늦음, A50)
                t_s = time.perf_counter(); need = self.sent[-2]
                while self.bus.ctr[SOUND_DONE] < need and not self.bus.ctr[STOP]:
                    if not self.sproc.is_alive(): raise RuntimeError("sound process died")
                    time.sleep(0)
                w.acoustics.out = self.bus.audio[(need // 5) % 2][:n].copy(); self.t.add('wait_sound', time.perf_counter() - t_s)
            if self.b_procs:
                if self.slots == list(range(len(self.S))): self.bus.sense[self.seq % RING] = contract.build_senses(w, k, self.prev_frame, self.S)   # 한 프레임 앞 영상(A57): 렌더 흔들림을 B가 기다리지 않는다
                else:                                                 # 죽은 칸: 살아 있음 0인 빈 묶음(B가 C 연결을 끊는다, BP6)
                    S = np.zeros(len(self.S), self.S.dtype); S['version'] = contract.VERSION; S['tick'] = k; S['frame_tick'] = self.prev_frame
                    if n: S[self.slots] = contract.build_senses(w, k, self.prev_frame)
                    self.bus.sense[self.seq % RING] = S
                self.bus.ctr[SENSE_SEQ] = self.seq; self.queue.append((self.seq, k)); self.seq += 1
        t1 = time.perf_counter(); self.t.add('sense_build', t1 - t)
        # 2) 지연 40 ms가 지난 명령 C_{k-20틱}를 받는다(오지 않았으면 기다린다: 결정론)
        rows = np.stack([contract.zero_row()] * n) if n else np.zeros((0, len(contract.zero_row())), np.float32); grips = [(0, 0)] * n; wraps = [None] * n; throws = np.zeros((0, 4)); self.voices = np.zeros((n, 160), np.float32)
        if self.b_procs and (self._resume is not None or len(self.queue) > self.delay_ctl):
            q, kk = self._resume or self.queue.pop(0); self._resume = None; self._wait_b(q, kk)
            C = self.bus.cmd[q % RING][self.slots].copy(); rows, G, wraps, self.voices, why = contract.unpack_cmds(C, kk); grips = [tuple(x) for x in G]
            ok = [y is None for y in why]; throws = contract.unpack_throw(C); throws[~np.array(ok, bool)] = 0.0
            w.turn_head(np.where(ok, contract.unpack_gaze(C), w.gaze), np.where(ok, contract.unpack_gaze_yaw(C) * w.head_turn, w.gaze_yaw))   # 목 속도 상한(A159). 좌우 스위치가 꺼졌으면 0으로(A144)
            w.posture[:] = np.where([y is None for y in why], contract.unpack_posture(C), w.posture)
            bw = w.bodywater; bw.eat = np.resize(bw.eat, len(why)); bw.eat[:] = np.where([y is None for y in why], contract.unpack_eat(C), bw.eat)
            self.rejected += sum(y is not None for y in why)
        elif self.driver is not None:                     # B 없이 스크립트 제어기(관찰자로 실험 보기): 같은 B 명령 꼴
            rows = self.driver()
        t2 = time.perf_counter(); self.t.add('wait_b', t2 - t1)
        for i, (gl, gr) in enumerate(grips):
            for h, g in enumerate((gl, gr)):
                if g == 1: w.core.grip(i, h)
                elif g == 2: w.core.release(i, h)
        for i, t in enumerate(throws):                    # 던지기 놓기(A166): 검사를 통과한 명령만
            if t[0] > 0: w.throw(i, int(t[0]) - 1, t[1:])
        for i, wr in enumerate(wraps):                    # 감기: 끈을 쥔 손(오른손 먼저)
            if wr is None: continue
            for h in (1, 0):
                if w.wrap(i, h, wr[:3], int(wr[3]), float(wr[4])) is not None: break
        if self.kicks: self.kicks(k)
        t3 = time.perf_counter(); self.t.add('ctl_python', t3 - t2)
        tj0 = w.core.timers()
        if np.any(self.voices): w.voice_in = self.voices
        w.control_tick(rows)
        self.hear()
        if self._seats(): self._rescene()                    # 죽음·도착(A135): 칸 표와 눈 카메라 배치를 다시 보낸다
        self.mesh_changed()
        tj1 = w.core.timers()
        for k_, v_ in w.t_mod.items(): self.t.add(k_, v_)
        w.t_mod.clear()
        self.t.add('jolt', tj1['jolt_s'] - tj0['jolt_s']); self.t.add('step_hook', tj1['hook_s'] - tj0['hook_s']); self.t.add('contact_read', tj1['read_s'] - tj0['read_s'])
        n_ev = sum(len(e) for e in w.events['start'])
        if self.sound: self.sconn.send(('job', w.acoustics.last_job)); self.sent = (self.sent + [w.acoustics.last_job['tick']])[-2:]   # 합성·지연 줄은 소리 프로세스(A49)
        self.t.add('control_tick_total', time.perf_counter() - t3)

    def _seats(self):
        """칸 표를 세계 사람 표에서 다시 읽는다(A135): 산 사람은 자기 자리, 산 사람이 없는 자리에 사체가 남았으면 그 눈은 사체에 둔다(그 영상은 B가 버린다).
        죽으면 칸이 빠지고(B가 살아 있음 0을 받는다), 보충·놀이터로 들어온 사람은 자기 자리를 쓴다. 반환: 바뀌었나."""
        w = self.w; key = (len(w.people), len(w.agents))
        if key == getattr(self, '_seat_key', None): return False
        slots = [w.people[p]['seat'] for p in w.person_of]; dead = {}
        for q in w.people:
            o = q.get('corpse')
            if q['died'] is not None and q['seat'] not in slots and o is not None and w.objects.get(o, {}).get('body') is not None: dead[q['seat']] = int(slot(w.objects[o]['body']))
        if max(slots + list(dead), default=-1) >= len(self.S): raise RuntimeError('no free bus slot for the new agent (Runner agent_slots)')
        self._seat_key = key; changed = (slots, dead) != (self.slots, self.dead_eye); self.slots, self.dead_eye = slots, dead
        return changed

    def _rescene(self):
        self.gone |= self.w.removed; pkg = self.package()   # package()가 지운 몸체 목록을 비운다: 프레임 쓰기가 지운 몸체를 읽지 않게 먼저 옮긴다
        if self.render:                                     # 렌더가 옛 프레임을 다 가져간 뒤에 새 장면을 보낸다(사체가 지운 몸통의 칸을 다시 써 옛 프레임의 형상 판과 어긋났다)
            while self.bus.ctr[TAKEN] < self.bus.ctr[WRITTEN] and not self.bus.ctr[STOP]:
                if not self.procs[0].is_alive(): raise RuntimeError('render process died')
                time.sleep(0)
        self.first_frame = True                             # 다음 프레임에 모든 몸체 자세를 다시 쓴다(복원과 같다)
        if self.render: self.rconn.send(('reset', pkg))
        if self.oconn: self.oconn.send(('reset', pkg))

    def _wait_b(self, q, kk=None):
        """모든 B가 묶음 q의 명령을 썼을 때까지 기다린다(A52: 공유 메모리 고리, 물리는 카운터만 본다). 기다리는 동안 idle(q)를 부른다(Env 저장)."""
        t0 = time.perf_counter(); self._waiting = (q, kk)
        while (self.bus.cmd_seq < q).any():
            if self.idle is not None: self.idle(q)
            if time.perf_counter() - t0 > 1.0:
                if not all(p.is_alive() for p in self.procs): raise RuntimeError('a child process died')
                t0 = time.perf_counter()
            time.sleep(0)

    def pace(self):
        """실시간 진행 한 걸음: 관찰자 배속(기본 1배)에 맞춰 벽시계를 기다리고, 이번에 틱을 진행해도 되면 True(정지 중이면 False)."""
        if self._pace is None: self._pace = [time.perf_counter(), 0.0, self.speed]   # 벽시계 기준, 그 뒤 모의 시간, 배속
        p = self._pace; self.observer_commands()
        if self.paused:
            p[0] = time.perf_counter(); p[1] = 0.0
            if self.step_n <= 0: time.sleep(0.005); return False
            self.step_n -= 1
        else:
            if self.speed != p[2]: p[:] = [time.perf_counter(), 0.0, self.speed]   # 배속을 바꾸면 기준을 새로 잡는다(옛 기준으로는 몰아 돌거나 오래 멈춘다)
            ahead = p[1] / (p[2] or 1.0) - (time.perf_counter() - p[0])
            if ahead > 0: time.sleep(ahead)
            elif ahead < -0.25: p[0] = time.perf_counter(); p[1] = 0.0   # 계산(또는 C)이 밀렸다: 따라잡느라 몰아 돌지 않는다
        p[1] += 0.01; return True

    def run(self, sim_s, realtime=False):
        """모의 sim_s초. realtime이면 관찰자의 배속(기본 1배)에 맞춰 벽시계를 따르고, 정지 중에는 틱을 진행하지 않는다."""
        n = int(round(sim_s / 0.01)); t0 = time.perf_counter(); done = 0; self._pace = None
        while done < n:
            if realtime and not self.pace(): continue
            self.control_tick(); done += 1
        if self.render:
            while self.bus.ctr[RENDERED] < self.bus.ctr[WRITTEN]: time.sleep(0)
        return time.perf_counter() - t0

    def close(self):
        self.bus.ctr[STOP] = 1
        for p in self.procs: p.join(10)
        for p in self.procs:
            if p.is_alive(): p.terminate()
        self.bus.close()
