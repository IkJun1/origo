"""실험용 스크립트 제어기(MANIPULATION_LEVELS M5: B가 생기기 전 A 시험 코드의 대용).
계획에는 정답 자세(물체 위치)를 읽는다(사람이 관찰자로 보고 조종하는 것과 같다). 내는 것은 B 명령뿐이다:
몸통 속도, 손 목표 위치·자세·속도(몸통 기준), 강성 비율, 앞먹임 힘, 쥐기·놓기. 동작은 생성기로 짠다(제어 틱마다 yield)."""
import numpy as np
from . import contract, body_spec as bs
from ..o_optics.scene import quat_mat


def qmul(a, b):
    w1, x1, y1, z1 = a; w2, x2, y2, z2 = b
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def qconj(q):
    return np.array([q[0], -q[1], -q[2], -q[3]])


def axis_angle(axis, ang):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a)
    return np.array([np.cos(ang / 2), *(np.sin(ang / 2) * a)])


def minjerk(s):
    s = min(max(s, 0.0), 1.0); return 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5, 30 * s ** 2 - 60 * s ** 3 + 30 * s ** 4


class Puppet:
    def __init__(self, world, k):
        self.gaze_angle = 0.0; self.gaze_yaw = 0.0; self.posture = 0; self.noise_seed = None      # 실행 잡음 시드(None: 세계 시드). 세계는 그대로 두고 잡음만 바꿔 보려고
        self.w, self.k = world, k; self.row = contract.zero_row(); self.row[23:25] = 1.0
        self.grips = [0, 0]; self.voice = np.zeros(160, np.float32); self.wraps = [None, None]; self.throws = [None, None]
        for h in range(2): self.hold(h)

    # ---- 정답 읽기(계획용) ----
    def pose(self, b):
        X = self.w.core.poses64(np.array([b], np.uint32))[0]; return X[:3], X[3:7], X[7:10]

    def torso(self):
        x, q, _ = self.pose(self.w.agents[self.k]['torso']); return x, q

    def hand_pose(self, h):
        return self.pose(self.w.agents[self.k]['hand'][h])

    def held(self, h):
        b = self.w.core.gripped(self.k, h); return None if b < 0 else int(b)

    # ---- B 명령 ----
    def set_hand(self, h, x_world, v_world=(0, 0, 0), q_world=None, stiff=1.0, ff_world=(0, 0, 0)):
        c, qt = self.torso(); Rt = quat_mat(np.asarray(qt)[None])[0]
        self.row[3 + 3 * h:6 + 3 * h] = Rt.T @ (np.asarray(x_world, float) - c)
        self.row[17 + 3 * h:20 + 3 * h] = Rt.T @ np.asarray(v_world, float)
        if q_world is not None: self.row[9 + 4 * h:13 + 4 * h] = qmul(qconj(qt), q_world)
        self.row[23 + h] = stiff; self.row[25 + 3 * h:28 + 3 * h] = Rt.T @ np.asarray(ff_world, float)

    def hold(self, h):
        """손을 지금 자리에 둔다."""
        x, q, _ = self.hand_pose(h); self.set_hand(h, x, q_world=q)

    def grip(self, h): self.grips[h] = 1
    def wrap(self, h, pos_hand, turns, pull): self.wraps[h] = (np.asarray(pos_hand, float), turns, pull)   # 감기(손 기준 점, 감은 수, 당기는 힘)
    def release(self, h): self.grips[h] = 2
    def throw(self, h, v_body): self.throws[h] = np.asarray(v_body, float)   # 던지기 놓기(몸통 기준 속도, A166)

    def apply(self):
        """제어 틱 직전: 쥐기 명령과 명령 행을 낸다(B가 보낼 것과 같은 꼴)."""
        for h in range(2):
            if self.grips[h] == 1: self.w.core.grip(self.k, h)
            elif self.grips[h] == 2: self.w.core.release(self.k, h)
        self.grips = [0, 0]
        if np.any(self.voice):                            # 발성(입 1 m 앞 음압 파형, B 명령)
            if self.w.voice_in is None: self.w.voice_in = np.zeros((len(self.w.agents), 160), np.float32)
            self.w.voice_in[self.k] = self.voice
        for h in range(2):
            if self.wraps[h] is not None: self.last_wrap = self.w.wrap(self.k, h, *self.wraps[h]); self.wraps[h] = None
            if self.throws[h] is not None: self.last_throw = self.w.throw(self.k, h, self.throws[h]); self.throws[h] = None
        self.w.turn_head(self.gaze_angle, self.gaze_yaw * self.w.head_turn, self.k)   # 고개 숙임·좌우(B 명령 gaze·gaze_yaw, A125), 목 속도 상한(A159). 좌우 스위치가 꺼졌으면 0(A144)
        self.w.posture[self.k] = self.posture                      # 자세(B 명령 posture)
        return self.row.copy()

    def look(self, angle):
        """고개를 숙인다(rad, + 아래). 작업대 위 손일을 보려면 0.5~0.8."""
        self.gaze_angle = float(np.clip(angle, -0.6, 1.2))

    def turn_head(self, yaw):
        """고개를 좌우로 돌린다(rad, + 왼쪽, ±1.3). 몸통은 그대로다(A125)."""
        self.gaze_yaw = float(np.clip(yaw, -1.3, 1.3))

    def squat(self, on=True):
        """쪼그리기(1)·서기(0)를 명령하고 몸통이 다 내려가거나 올라갈 때까지 기다린다. 손은 몸통 기준 자리를 따라가되 땅 위(손 중심이 땅 + 0.1 m)에 둔다:
        늘어뜨린 손 목표가 땅 밑으로 가면 손이 땅에 박혀 비틀렸다(손목 반작용이 몸통으로 가면서(A122) 혼자 풀리지 않는다)."""
        self.posture = int(on); goal = bs.SQUAT['depth'] if on else 0.0
        for _ in range(400):
            c, qt = self.torso(); R = quat_mat(np.asarray(qt)[None])[0]
            for h in range(2):
                x = c + R @ self.row[3 + 3 * h:6 + 3 * h]; lift = self.w.ground(x[0], x[1]) + 0.1 - x[2]
                if lift > 0: self.row[3 + 3 * h:6 + 3 * h] += R.T @ [0, 0, lift]
            yield
            if self.w.core.squat_depth(self.k) == goal: break
        yield from self.wait(0.2)

    # ---- 동작(생성기) ----
    def wait(self, sec):
        for _ in range(int(round(sec / 0.01))): yield

    def goto(self, h, x, q=None, T=0.6, tool_point=None):
        """손(또는 쥔 물체의 점 tool_point, 세계 좌표로 지금 위치)을 최소 저크로 x에 옮긴다. q: 손 자세(세계)."""
        x0, q0, _ = self.hand_pose(h)
        R0 = quat_mat(np.asarray(q0)[None])[0]
        off = np.zeros(3) if tool_point is None else R0.T @ (np.asarray(tool_point, float) - x0)   # 손 좌표의 도구 점
        q1 = q0 if q is None else np.asarray(q, float)
        n = max(1, int(round(T / 0.01)))
        for i in range(1, n + 1):
            s, ds = minjerk(i / n); qs = slerp(q0, q1, s); Rs = quat_mat(qs[None])[0]
            target = np.asarray(x, float) - Rs @ off
            start = x0
            xs = start + (target - start) * s; vs = (target - start) * ds / T
            self.set_hand(h, xs, vs, qs); yield
        self.set_hand(h, np.asarray(x, float) - quat_mat(q1[None])[0] @ off, q_world=q1)

    def l2(self, kind, args, h=1, noise=True):
        """L2 동작 형태를 B 실행기(b_body/l2.py)로 한다(B_REQUIREMENTS BM3): 인자는 몸통 기준(도구 점은 손 기준). 실행기가 낸 그 손의 명령을
        틱마다 이 꼭두각시 명령에 옮긴다. 실행기는 자기 몸 감각만 쓴다(정답 되먹임 없음). 끝나면 손을 그 자리에 둔다."""
        from ..b_body.bbody import BBody, act_from_rows
        from ..b_body import contract_c as CC
        w, k = self.w, self.k; n = len(w.agents)
        if getattr(self, 'b', None) is None or self.b.n != n: self.b = BBody(n, seed=w.seed if self.noise_seed is None else self.noise_seed, motor_noise=noise)
        self.b.l2.noise = noise; first = True
        try:
            yield from self._l2_loop(kind, args, h, k, n)
        finally:
            self.b.l2.run[k] = None                                       # 부른 쪽이 중간에 끊어도(널이 잘림 등) 실행기를 멈추고
            if kind != 3: self.hold(h)                                    # 손을 그 자리에 세운다(밀던 목표가 남으면 잘린 뒤 날이 튀어 쥐기가 풀렸다). 감기는 C의 목표(끈을 눌러 둠)를 둔다

    def _l2_loop(self, kind, args, h, k, n):
        from ..b_body.bbody import act_from_rows
        from ..b_body import contract_c as CC
        w = self.w; first = True
        while True:
            a = CC.still(n); a[k] = act_from_rows([self.row], [(0, 0)])[0]
            if first: a['l2'][k] = kind; a['l2_hand'][k] = h; a['l2_args'][k] = 0; a['l2_args'][k, :len(args)] = args
            C = self.b.act(a, contract.build_senses(w, w.clock.tick, -1))
            if self.b.rejected[k]: raise ValueError(f'L2 command rejected: {self.b.why[k]}, l2 {a["l2"][k]} args {np.round(a["l2_args"][k], 3)} row {np.round(self.row, 3)}')
            if not first and self.b.l2.run[k] is None and not C['grip'][k, h] == 2 and not C['throw'][k, 0] > 0: break
            self.row[3 + 3 * h:6 + 3 * h] = C['hand_x'][k, h]; self.row[9 + 4 * h:13 + 4 * h] = C['hand_q'][k, h]; self.row[17 + 3 * h:20 + 3 * h] = C['hand_v'][k, h]
            self.row[23 + h] = C['stiff'][k, h]; self.row[25 + 3 * h:28 + 3 * h] = C['ff'][k, h]
            if C['grip'][k, h] == 2: self.release(h)
            if C['throw'][k, 0] > 0: self.throw(int(C['throw'][k, 0]) - 1, C['throw'][k, 1:])
            if C['wrap'][k, 3] >= 1: self.wrap(h, C['wrap'][k, :3].astype(float), int(C['wrap'][k, 3]), float(C['wrap'][k, 4]))
            first = False
            yield

    def to_body(self, p_world):
        """세계 점 → 몸통 기준(C 대용이 겨냥 점을 넘길 때)."""
        c, qt = self.torso(); return quat_mat(np.asarray(qt)[None])[0].T @ (np.asarray(p_world, float) - c)

    def dir_body(self, d_world):
        return quat_mat(np.asarray(self.torso()[1])[None])[0].T @ np.asarray(d_world, float)

    def in_hand(self, p_world, h=1):
        """세계 점 → 손 기준(쥔 도구의 점: C가 눈으로 어림한 값의 대용)."""
        x, q, _ = self.hand_pose(h); return quat_mat(np.asarray(q)[None])[0].T @ (np.asarray(p_world, float) - x)

    def walk_to(self, x, y, yaw, vmax=0.8, wmax=1.2, tol=0.01, carry=()):
        """L1 걷기: 몸통 목표 속도(몸 기준)와 회전 속도만 낸다. 손은 몸통 기준 자리를 유지한다(carry: 그대로 둘 손)."""
        rel = {h: self.row[3 + 3 * h:6 + 3 * h].copy() for h in range(2)}
        for _ in range(3000):
            c, qt = self.torso(); Rt = quat_mat(np.asarray(qt)[None])[0]
            e = np.array([x - c[0], y - c[1], 0.0]); ya = np.arctan2(Rt[1, 0], Rt[0, 0]); ey = (yaw - ya + np.pi) % (2 * np.pi) - np.pi
            if np.linalg.norm(e) < tol and abs(ey) < 0.02: break
            v = Rt.T @ e * 3.0; sp = np.linalg.norm(v[:2])
            if sp > vmax: v *= vmax / sp
            self.row[0:3] = [v[0], v[1], float(np.clip(3.0 * ey, -wmax, wmax))]
            for h in range(2): self.row[3 + 3 * h:6 + 3 * h] = rel[h]; self.row[17 + 3 * h:20 + 3 * h] = 0
            yield
        self.row[0:3] = 0
        yield from self.wait(0.3)

    def tool_world(self, h, off_hand):
        x, q, _ = self.hand_pose(h); return x + quat_mat(np.asarray(q)[None])[0] @ off_hand


def slerp(a, b, s):
    a = np.asarray(a, float); b = np.asarray(b, float); d = a @ b
    if d < 0: b = -b; d = -d
    if d > 0.9995: r = a + s * (b - a); return r / np.linalg.norm(r)
    th = np.arccos(d); return (np.sin((1 - s) * th) * a + np.sin(s * th) * b) / np.sin(th)


def run(world, puppets, script):
    """스크립트를 세계에서 바로 돌린다(지연 없음, 한 프로세스). B 계약 경로는 Runner(driver)로 돌린다."""
    for _ in script:
        world.control_tick(np.stack([p.apply() for p in puppets]))
