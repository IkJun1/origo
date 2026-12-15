"""B 변환(B_REQUIREMENTS 3·4절 기본 사양, ARCHITECTURE 15.1절): A 감각 묶음 → C 관측, C 행동 → A 명령. 개체 n명을 배열로 묶는다.
- 잡음은 계수기 난수(Philox, 열쇠 = (시드, 감각 종류), 계수 = 틱 또는 영상 프레임 틱)라 상태가 없다. 같은 틱이면 언제 다시 만들어도 같다.
- 시각: 정수 잡음 ±3(프레임마다 한 번), 자거나 죽으면 0(눈 감음). 청각: 지난 25 ms(400 샘플) 창의 40대역 세기(100 Hz~7 kHz 로그 간격, FFT. FFT 칸보다 좁은 대역은 가장자리에서 칸을 나눠 받는다, A151).
  촉각: 압력·미끄러짐 상대 잡음 7%(힘 구별 문턱), 온도 잡음 0.5 K. 고유 감각: 위치 2 mm, 속도 1 cm/s, 자세 0.005.
- 행동: 범위·유한·버전 검사를 A 계약(I02)과 같은 규칙으로 하고, 거부한 개체는 가만히 + 다음 관측 rejected = 1.
상태: 청각 창(앞 묶음 240 샘플)과 rejected뿐(state/load).
- L2(BM2): l2 1~4인 행동이 오면 그 손에 실행기를 시작하고(b_body/l2.py), 끝나거나 l2 = 5(멈추기)가 올 때까지 그 손의 L1 필드를 무시한다. 관측 고유 감각 l2_active = 1.
- 발성(BD5): voice 조음 매개변수 7개를 b_body/voice.py가 파형으로 합성해 A 명령 voice에 넣는다(거부된 개체는 조용하다).
  잡음 크기는 수용기 문턱에서 고른 어림이다(미검증, 측정은 B 4단계)."""
import numpy as np
from . import contract_c as CC
from .l2 import L2
from .voice import Voice, valid as voice_valid
from ..i_interface import contract as A, body_spec as bs

SPECS = dict(basic=dict(img=3, touch_rel=0.07, temp=0.5, pos=0.002, vel=0.01, quat=0.005))
SPECS['low'] = {k: 2 * v for k, v in SPECS['basic'].items()}          # 낮음: 잡음 2배(B_REQUIREMENTS 3절)
SPECS['human'] = SPECS['basic']                                          # 사람: 잡음은 기본과 같다
FS, WIN = 16000, 400
def band_edges(f, df):
    """대역 가장자리 f Hz → 누적 스펙트럼의 (칸, 무게). FFT 칸 k가 [(k − ½)df, (k + ½)df]를 덮는다고 보고 가장자리에서 칸을 나눈다(A151).
    500 Hz 밑 대역은 칸 간격(40 Hz)보다 좁아 칸을 통째로 고르면 6개가 늘 비었다. 사람 달팽이관도 이 아래는 약 35~60 Hz(ERB)보다 가늘게 가르지 못한다."""
    j = np.asarray(f, float) / df + 0.5; i = np.floor(j).astype(int); return i, (j - i).astype(np.float32)


EDGES = band_edges(np.geomspace(100, 7000, CC.BANDS + 1), FS / WIN); HANN = np.hanning(WIN).astype(np.float32)
EAR = dict(basic=(WIN, EDGES, HANN), human=(2 * WIN, band_edges(CC.EDGES_HUMAN, 32000 / (2 * WIN)), np.hanning(2 * WIN).astype(np.float32)))   # 창 25 ms
AREAS_FINE = A.AREAS[bs.FINE_TO_COARSE] / np.where(np.arange(bs.TOUCH_FINE) < 288, 6, 2)
SEED_KEY = dict(vision=1, touch=2, proprio=3, mouth=4)
SMELL_THR = np.array([1e-9, 1e-9, 3e-10, 1e-7], np.float32)    # 냄새 탐지 문턱 kg/m³(썩는·익는·몸·풀: 아민 약 1 µg/m³, 피라진 ppb, 이소발레르산 0.1 ppb, 헥센알 약 30 ppb. 어림, A117)
TASTE_THR = np.array([3e-3, 2e-4, 1e-5, 2e-4], np.float32)     # 맛 문턱 kg/kg(설탕 약 10 mM, 산 약 1 mM, 쓴 물질, 글루탐산 약 1 mM. 어림)


class BBody:
    def __init__(self, n, seed=0, spec='basic', motor_noise=True):
        CC.obs_dtype(spec); self.n, self.seed, self.p, self.spec = n, int(seed), SPECS[spec], spec; self._low_img = None; self.l2 = L2(n, seed, motor_noise); self.voice = Voice(n, seed)
        self.human = spec == 'human'; self.win, self.edges, self.hann = EAR['human' if self.human else 'basic']
        self.buf = np.zeros((n, 2, self.win), np.float32); self.rejected = np.zeros(n, np.uint8)
        self._img_ft = None; self._img = None

    def rng(self, kind, count):
        return np.random.Generator(np.random.Philox(key=[self.seed, SEED_KEY[kind]], counter=[0, int(count), 0, 0]))

    # ---- 감각 ----
    def sense(self, S, img=None):
        """S: A 감각 묶음 (n,) contract.sense_dtype(사양). img: 그 묶음 frame_tick의 영상 (n, res, res, 3)(사람 사양은 (n, 4, 256, 256, 3)) uint8 또는 None.
        반환: (n,) 사양의 관측."""
        n, p = self.n, self.p; O = np.zeros(n, CC.OBS_HUMAN if self.human else CC.OBS); tick = int(S['tick'][0])
        O['version'] = CC.VERSION; O['tick'] = S['tick']; O['rejected'] = self.rejected
        alive = S['body'][:, 7] > 0.5; awake = S['body'][:, 6] > 0.5
        ft = int(S['frame_tick'][0])
        if img is not None and ft >= 0:
            if ft != self._img_ft:                                            # 잡음은 프레임마다 한 번(같은 프레임은 같은 영상)
                g = self.rng('vision', ft)
                self._img = np.clip(img.astype(np.int16) + g.integers(-p['img'], p['img'] + 1, img.shape, dtype=np.int16), 0, 255).astype(np.uint8); self._img_ft = ft
                if self.human:                                                # 오목 두 눈: 2×2 평균으로 128²(프레임마다 한 번)
                    v = self._img[:, 2:].astype(np.uint16); self._fov = ((v[:, :, 0::2, 0::2] + v[:, :, 1::2, 0::2] + v[:, :, 0::2, 1::2] + v[:, :, 1::2, 1::2]) // 4).astype(np.uint8)
            if self.human: O['vision'] = self._img[:, :2]; O['fovea'] = self._fov   # 넓은 시야 두 눈, 오목 두 눈
            else: O['vision'] = self._img
            if not awake.all():                                               # 자거나 죽으면 눈 감음
                O['vision'][~awake] = 0
                if self.human: O['fovea'][~awake] = 0
        b = S['audio'].shape[2]; self.buf[:, :, :-b] = self.buf[:, :, b:]; self.buf[:, :, -b:] = S['audio']
        P = np.abs(np.fft.rfft(self.buf * self.hann, axis=2)) ** 2 * (2.0 / (self.win * self.win))
        cs = np.concatenate([np.zeros(P.shape[:2] + (1,)), np.cumsum(P, axis=2, dtype=np.float64)], 2); i, w = self.edges   # cs[j] = 칸 0..j−1의 합. float64: float32 누적합의 빼기는 조용한 대역을 음수로 만들었다(A161)
        C = cs[:, :, i] * (1 - w) + cs[:, :, i + 1] * w; O['hearing'] = np.maximum(C[:, :, 1:] - C[:, :, :-1], 0.0)
        g = self.rng('touch', tick)
        if self.human:                                                        # 가는 칸: 힘 → 압력, 진동도 상대 잡음
            T = S['touch_fine'].astype(np.float32).copy(); T[..., 0] /= AREAS_FINE
            for c in (0, 1, 3): T[..., c] = np.maximum(0.0, T[..., c] * (1 + p['touch_rel'] * g.standard_normal(T[..., c].shape, np.float32)))
            O['tension'] = np.maximum(0.0, S['tension'] * (1 + p['touch_rel'] * g.standard_normal(S['tension'].shape, np.float32)))
        else:
            T = S['touch'].astype(np.float32).copy()
            T[..., :2] = np.maximum(0.0, T[..., :2] * (1 + p['touch_rel'] * g.standard_normal(T[..., :2].shape, np.float32)))
        T[..., 2] += p['temp'] * g.standard_normal(T[..., 2].shape, np.float32); O['touch'] = T
        g = self.rng('proprio', tick); cols = []
        for name, m in CC.PROPRIO:
            if name == 'l2_active': v = self.l2.active().astype(np.float32)[:, None]
            elif name in ('gaze', 'gaze_yaw'): v = np.asarray(S[name], np.float32).reshape(n, 1) + p['quat'] * g.standard_normal((n, 1), np.float32)   # 지금 고개 숙임(A가 건 값, 목 고유감각 잡음은 자세와 같게)
            else:
                v = np.asarray(S[name], np.float32).reshape(n, m).copy()
                sd = dict(hand_pos=p['pos'], hand_vel=p['vel'], torso_vel=p['vel'], hand_q=p['quat'], elbow=p['quat'], grip_force=p['touch_rel']).get(name)
                if sd is not None: v += (sd * v if name == 'grip_force' else sd) * g.standard_normal(v.shape, np.float32)
            cols.append(v)
        O['proprio'] = np.concatenate(cols, 1)
        O['body'] = S['body']; O['chem'][:, :4] = np.log1p(S['smell'] / SMELL_THR); O['chem'][:, 4:] = np.log1p(S['taste'] / TASTE_THR)   # 수용기 반응: 문턱에서 log 2, 짙을수록 로그로
        O['air'][:, 0] = S['air_temp']; O['air'][:, 1] = S['smoke']; O['air'][:, 2] = S['oxygen']; O['mouth'][:, :2] = S['eaten'][:, :2]
        g = self.rng('mouth', tick); M = S['mouth_touch'].astype(np.float32)                       # 입 촉각(A127): 온도·깊이 잡음은 몸 촉각과 같게
        O['mouth'][:, 2] = M[:, 0]; O['mouth'][:, 3] = M[:, 1] + p['temp'] * g.standard_normal(n, np.float32); O['mouth'][:, 4] = np.maximum(0.0, M[:, 2] * (1 + p['touch_rel'] * g.standard_normal(n, np.float32)))
        dead = ~alive
        if dead.any():                                                        # 죽은 개체: 살아 있음 0만 남긴다(C 연결 끊김)
            t = O['tick'][dead].copy(); O[dead] = np.zeros((), O.dtype); O['version'][dead] = CC.VERSION; O['tick'][dead] = t
        return self._low(O, ft) if self.spec == 'low' else O

    def _low(self, O, ft):
        """기본 관측 → 사양 '낮음': 영상 2×2 평균 64²를 두 프레임에 한 번(15.6 Hz), 두 귀 평균의 4 kHz 밑 대역, 손 면마다 두 칸의 압력(24칸)."""
        L = np.zeros(len(O), CC.OBS_LOW)
        for f in ('version', 'tick', 'rejected', 'proprio', 'body', 'air', 'mouth'): L[f] = O[f]
        if ft >= 0 and ((ft // 16) % 2 == 0 or self._low_img is None):
            v = O['vision'].astype(np.uint16); self._low_img = ((v[:, 0::2, 0::2] + v[:, 1::2, 0::2] + v[:, 0::2, 1::2] + v[:, 1::2, 1::2]) // 4).astype(np.uint8)
        if self._low_img is not None: L['vision'] = self._low_img
        L['hearing'][:, 0] = O['hearing'][:, :, :CC.BANDS_LOW].mean(1)
        P = O['touch'][:, 48:, 0].reshape(len(O), 12, 2, 2).mean(3)              # 손 2 × 면 6 × 4칸 → 면마다 두 칸(압력 평균)
        L['touch'][:, :, 0] = P.reshape(len(O), 24)
        return L

    # ---- 행동 ----
    def act(self, act, S):
        """C 행동 (n,) ACT → A 명령 (n,) contract.CMD. 묶음 S의 틱을 명령 틱으로 쓴다(A가 그 틱의 명령인지 본다)."""
        n = self.n; C = np.zeros(n, A.CMD); C['version'] = A.VERSION; C['tick'] = S['tick']
        for f in ('torso', 'hand_x', 'hand_q', 'hand_v', 'stiff', 'ff', 'grip', 'gaze', 'posture', 'eat', 'gaze_yaw'): C[f] = act[f]
        bad = act['version'] != CC.VERSION
        for f in ('l2_args', 'voice'): bad |= ~np.isfinite(act[f].reshape(n, -1)).all(1)
        bad |= (act['l2'] > CC.L2_MAX) | (act['l2_hand'] > 1) | ~voice_valid(act['voice'])
        why = A.unpack_cmds(C.copy(), int(S['tick'][0]))[4]; self.why = why
        bad |= np.array([y is not None for y in why]) | (S['body'][:, 7] < 0.5)    # 죽은 개체의 행동은 버린다(거부로 세지 않는다)
        self.rejected = (bad & (S['body'][:, 7] > 0.5)).astype(np.uint8)
        if bad.any():
            z = np.zeros(1, A.CMD); z['version'] = A.VERSION; z['hand_q'][..., 0] = 1.0
            for i in np.nonzero(bad)[0]: t = C['tick'][i]; C[i] = z[0]; C['tick'][i] = t
        tick = int(S['tick'][0])
        C['voice'] = np.where(bad[:, None], 0.0, self.voice.synth(np.where(bad[:, None], 0.0, act['voice']), tick))   # 발성 합성(거부된 개체는 조용)
        for k in np.nonzero(S['body'][:, 7] < 0.5)[0]: self.l2.run[k] = None   # 죽은 칸의 L2는 버린다(그 자리에 들어올 새 사람이 물려받지 않는다, A135)
        for k in range(n):                                                    # L2: 멈추거나 시작하고 진행한다(자기 손 위치·자세만 쓴다)
            if act['l2'][k] == CC.L2_STOP and not bad[k]: self.l2.run[k] = None; continue
            if self.l2.run[k] is None and not bad[k] and act['l2'][k] != CC.L2_NONE:
                h = int(act['l2_hand'][k]); q = np.asarray(act['hand_q'][k, h], float); q = q / max(np.linalg.norm(q), 1e-9)
                self.l2.start(k, int(act['l2'][k]), h, act['l2_args'][k], np.asarray(S['hand_pos'][k, h], float), q, tick, np.asarray(S['hand_q'][k, h], float))
            hh = self.l2.run[k]['hand'] if self.l2.run[k] is not None else 0
            out = self.l2.step(k, np.asarray(S['hand_pos'][k, hh], float), np.asarray(S['hand_q'][k, hh], float)) if self.l2.run[k] is not None else None
            if out is None: continue
            h, x, v, q, fired, ff = out
            if self.l2.run[k] is None or self.l2.run[k]['kind'] != 3:          # 감기는 손 목표를 건드리지 않는다(C가 끈을 이음매에 눌러 둔 채 감는다: EXP11)
                C['hand_x'][k, h] = x; C['hand_v'][k, h] = v; C['hand_q'][k, h] = q; C['stiff'][k, h] = 1.0; C['ff'][k, h] = ff
            if C['grip'][k, h] == 1: C['grip'][k, h] = 0                       # 실행 중에는 그 손의 쥐기 명령을 받지 않는다(놓기 사건만)
            for e in fired:
                if e == 'release':
                    r = self.l2.run[k]
                    if r is not None and 'v_rel' in r: C['throw'][k] = [h + 1, *r['v_rel']]   # 던지기는 A 명령 하나로 놓는다(A166)
                    else: C['grip'][k, h] = 2
                if e == 'wrap': a = self.l2.run[k]['args'] if self.l2.run[k] else act['l2_args'][k]; C['wrap'][k] = [a[0], a[1], a[2], a[3], a[4]]
        return C

    def state(self): return dict(buf=self.buf.copy(), rejected=self.rejected.copy(), l2=self.l2.state(), voice=self.voice.state(), low_img=self._low_img)   # 영상 잡음은 프레임 번호로 다시 만든다(_img는 담지 않는다)
    def load(self, st): self._low_img = st.get('low_img'); self.buf = st['buf'].copy(); self.rejected = st['rejected'].copy(); self.l2.load(st['l2']); self.voice.load(st['voice']); self._img_ft = None


def act_from_rows(rows, grips, tick=0):
    """스크립트 제어기의 A 명령 행(31)·쥐기를 C 행동으로(데이터 모으기 대용 C)."""
    rows = np.asarray(rows, np.float32); n = len(rows); a = CC.still(n); a['tick'] = tick
    a['torso'] = rows[:, 0:3]; a['hand_x'] = rows[:, 3:9].reshape(n, 2, 3); a['hand_q'] = rows[:, 9:17].reshape(n, 2, 4); a['hand_v'] = rows[:, 17:23].reshape(n, 2, 3)
    a['stiff'] = rows[:, 23:25]; a['ff'] = rows[:, 25:31].reshape(n, 2, 3); a['grip'] = grips
    return a
