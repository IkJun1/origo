"""S04 절단(축약 모델). 입력은 코어의 쌍별 제어 틱 요약(법선 충격량, 마찰 일, 점, 법선, 미끄럼 텐서).
- 날 접촉 면적 A_t = 도구 형상을 접촉 법선 방향 가장 깊은 점에서 δ0 들어간 평면으로 자른 단면 넓이(날이 대상보다 길면 대상 폭만큼).
  예리할수록 작다.
- 평균 법선력 F_n / A_t가 대상의 절삭 강도(물성)를 넘는 동안의 마찰 일 W가 대상을 깎는다: 잘린 부피 = W / 절삭 에너지(물성).
  넘지 않으면 문질러질 뿐이다(마찰열만 남는다).
- 홈은 접촉 법선과 미끄럼 축(Σv_t v_tᵀ의 주축)을 품는 평면 위에 생긴다. 한 번 생긴 홈은 날을 붙잡는다: 접촉점이 홈 평면에서
  KEEP_D 안이면 같은 홈을 판다. 홈 너비 w는 날 단면을 대상 두께의 절반 깊이에서 잰 폭이다(쐐기: 두꺼운 날일수록 넓다).
  잘린 부피가 (홈 평면의 대상 단면 넓이 × w)에 닿으면 대상이 w만큼 떨어진 두 평면으로 나뉜다. 홈의 부피는 분진(톱밥)이다.
shortcut: 다 잘리기 전의 홈은 형상에 없다(보이지도 부딪히지도 않는다). 홈이 보여야 하는 실험(EXP10 문양 등)에서 형상으로 바꾼다."""
import numpy as np
from .section import section, plane_points

DELTA0 = 5e-4        # 날이 파고드는 깊이 척도 0.5 mm(2 m에서 시력 1분각 0.6 mm보다 작다). 모델 계수(미검증)
W_MIN = 2e-4         # 홈 너비 하한 0.2 mm
F_MIN = 1.0          # 이보다 작은 평균 법선력은 보지 않는다(N)
KEEP_D = 5e-3        # 홈이 날을 붙잡는 거리
SLIDE_MIN = 5e-4     # 새 홈을 여는 제어 틱 미끄럼 거리


def grain_props(mat, g, m):
    """홈 평면 법선 m과 결 g(세계, 없으면 등방)로 (절삭 강도, 절삭 에너지). (m·g)² = 1이면 결을 끊는 홈(자르기), 0이면 결을 품는 홈(켜기)."""
    if g is None or 'cut_strength_rip' not in mat: return mat['cut_strength'], mat['cut_energy']
    c2 = float(m @ g) ** 2
    return (mat['cut_strength_rip'] + (mat['cut_strength'] - mat['cut_strength_rip']) * c2,
            mat['cut_energy_rip'] + (mat['cut_energy'] - mat['cut_energy_rip']) * c2)


def tool_contact(Vw, E, n_into, depth=0.0, axis=None):
    """도구 꼭짓점 Vw(세계), 대상 쪽 법선 n_into. 가장 깊은 점에서 δ0 + depth 들어간 단면의 (넓이, 날 방향, 날 길이, 폭).
    axis를 주면 날 방향을 그것으로 두고(미끄럼 축) 폭은 그에 수직으로 잰다. 없으면 단면의 긴 주축."""
    c = (Vw @ n_into).max() - DELTA0 - depth
    A, Q, u, v = section(Vw, E, n_into, c)
    if len(Q) < 2: return 0.0, u, 0.0, 0.0
    if axis is None:
        Qc = Q - Q.mean(0); _, evec = np.linalg.eigh(Qc.T @ Qc); e2 = evec[:, -1]
    else:
        e3 = axis - (axis @ n_into) * n_into; e3 /= np.linalg.norm(e3); e2 = np.array([e3 @ u, e3 @ v])
    L = float(np.ptp(Q @ e2)); W = float(np.ptp(Q @ np.array([-e2[1], e2[0]])))
    return A, e2[0] * u + e2[1] * v, L, W


def on_face(V, F, n_into, cos_max=np.cos(np.radians(15))):
    """접촉 법선(대상 안쪽)이 대상의 어떤 면의 안쪽 법선과 15° 안인가(면 위의 접촉)."""
    nf = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); nf /= np.linalg.norm(nf, axis=1, keepdims=True) + 1e-300
    return bool((-(nf @ n_into)).max() > cos_max)


class Cutting:
    def __init__(self, world):
        self.w = world; self.kerf = {}          # 대상 물체 -> (점, 평면 법선(물체 좌표), 홈 너비, 잘린 부피)
        self.log = []

    def state(self): return {k: tuple(np.copy(x) if isinstance(x, np.ndarray) else x for x in v) for k, v in self.kerf.items()}
    def load(self, s): self.kerf = dict(s or {})

    def consume(self, rows, dt):
        w = self.w
        if not len(rows): return
        cs = w.slot_cut[rows[:, 0].astype(np.int64) & 0x7FFFFF], w.slot_cut[rows[:, 1].astype(np.int64) & 0x7FFFFF]
        F = rows[:, 2] / (np.maximum(rows[:, 11], 1) * dt)
        pick = ((cs[0] > 0) != (cs[1] > 0)) & (F > F_MIN) & (rows[:, 4] > 0)
        for r, f in zip(rows[pick], F[pick]):
            a, b = int(r[0]), int(r[1]); n = r[8:11] / np.linalg.norm(r[8:11])
            tool, tgt, n_into = (a, b, n) if w.slot_cut[b & 0x7FFFFF] > 0 else (b, a, -n)
            to, go = w.body_obj.get(tool), w.body_obj.get(tgt)
            if to is None or go is None or 'V' not in w.geom.get(to) or 'V' not in w.geom.get(go) or w.objects[go].get('static'): continue
            if w.animals.a.get(go, {}).get('alive'): continue                # 산 동물 몸은 부상(g_ecology/animals)만 받는다: 사체가 된 뒤에 자른다(A169)   # shortcut: 정적 받침(작업대)은 깎이지 않는다. 깎을 받침이 필요하면 정적 형상 변경을 넣는다
            mat = w.body_material(tgt)
            Vw, E = w.mesh_world(to); Vg, Eg = w.mesh_world(go)
            A, e0, L0, _ = tool_contact(Vw, E, n_into)
            if A <= 0: continue
            A *= min(1.0, float(np.ptp(Vg @ e0)) / max(L0, 1e-9))          # 날이 대상보다 길면 닿는 길이만큼만(대상 폭)
            gw = w.grain_world(go)
            if f / A <= min(mat['cut_strength'], mat.get('cut_strength_rip', mat['cut_strength'])): continue   # 무딘 날: 문질러질 뿐(결별 문턱은 홈 평면을 안 뒤에)
            S = np.array([[r[12], r[15], r[16]], [r[15], r[13], r[17]], [r[16], r[17], r[14]]])
            s_ax = np.linalg.eigh(S)[1][:, -1]                          # 미끄럼 축(왕복해도 같은 축)
            R, x = w.body_frame(go)
            k = self.kerf.get(go)
            if k is not None and abs((R @ k[1]) @ (r[5:8] - (R @ k[0] + x))) <= KEEP_D:
                m_world = R @ k[1]                                          # 홈이 날을 붙잡는다
            elif r[4] > SLIDE_MIN and on_face(Vg, w.geom.get(go)['F'], n_into):   # 새 홈은 날이 면 위에서 실제로 미끄러질 때만(모서리 끝에서는 열리지 않는다)
                m_world = np.cross(n_into, s_ax); m_world /= np.linalg.norm(m_world)
                c_ = m_world @ r[5:8]; P = plane_points(Vg, Eg, m_world, c_)
                if len(P) < 3: continue
                thick = float(np.ptp(P @ n_into))
                wk = max(W_MIN, tool_contact(Vw, E, n_into, depth=0.5 * thick, axis=np.cross(m_world, n_into))[3])
                k = (R.T @ (r[5:8] - x), R.T @ m_world, wk, 0.0)
            else: continue
            pl, ml, wk, Vrem = k
            c_world = m_world @ (R @ pl + x)
            strength, energy = grain_props(mat, gw, m_world)
            if f / A <= strength: continue                               # 결을 끊는 홈은 결을 품는 홈보다 센 압력이 든다
            Vrem += r[3] / energy
            need = section(Vg, Eg, m_world, c_world)[0] * wk
            self.log.append((w.clock.tick, go, f / A, Vrem, need))
            if Vrem >= need:
                self.kerf.pop(go, None)
                w.split_object(go, m_world, c_world, gap=wk)
            else:
                self.kerf[go] = (pl, ml, wk, Vrem)
                w.marks.scratch(tgt, tool, r[5:8], n_into, wk, r[3] / energy)     # 아직 자르지 못한 홈은 흔적(EXP10)
