"""접착·합치기(S06, 위임 결정 A95). 물성 'adhesive'가 있는 재료의 물체가 무른 상태에서 다른 물체에 눌리면 이음이 생긴다.
- 무른 상태: kind 'melt'(송진)는 열 모듈의 판 열량 평균 온도 > T_soft, kind 'wet'(점토)는 물 / 마른 점토 > f_plastic.
- 이음 넓이: 무른 재료는 누른 힘 F만큼 퍼져 A = F / 항복 응력(송진: 무른 항복 soft_yield, 점토: 지금 수분의 항복 응력), 재료 크기(부피^(2/3))까지.
  같은 짝을 더 세게 누르면 넓어진다. F_MIN(5 N)보다 약하게 닿은 것(제 무게로 놓인 작은 덩이)은 붙지 않는다.
- melt: 무른 동안 눌린 짝은 '굳는 중'으로 적어 두고, 온도가 T_soft 밑으로 내려갈 때 그 짝이 아직 닿아 있으면(또는 둘 다 잠들어 있으면) 이음이 된다.
  다시 T_soft 위로 데우면 이음이 풀려 '굳는 중'으로 돌아간다(무른 송진).
- wet: 점토끼리만 붙는다(같은 물성 'adhesive' kind 'wet'). 누르기를 멈추고(F_MIN 밑으로) SETTLE_S가 지나면 이음이 된다(누르는 동안 넓이가 는다). 세기는 열 주기마다 두 점토의 상태로 다시 정한다:
  min(항복 응력, tau_dry)(마르면 세진다), 구운 재료는 물성 joint_tau.
- 이음은 코어의 접착 구속(C_GLUE: 고정 구속, 30 ms 창 평균): 당김 상한 = τ × A, 전단 상한 = τ × A + μ × 압축, 압축은 상한 없음,
  토크 = τ × A × 지렛대(작은 쪽 크기 절반, ≤ 5 cm). 이은 물체는 한 묶음(서로 부딪치지 않음, 누르는 힘은 구속이 받는다, 손이 하나를 쥐면
  묶음 전부가 쥔 무리)이다. 젖은 점토 이음은 구속이 받는 압축(창 평균)으로 더 넓어진다(A = 압축 / 항복 응력, 10% 넘게 늘 때 다시 건다).
  이은 물체들은 한 묶음 번호(감기와 같은 코어 무리)라 서로 부딪치지 않고, 손이 하나를 쥐면 묶음 전부가 쥔 무리가 된다.
  상한을 넘으면 코어가 구속을 놓는다(떨어진다). 떨어진 송진 이음은 다시 데워 눌러야 붙는다.
shortcut: 무른 재료의 형상이 흐르지 않는다(강체 덩이 그대로, 넓이만 셈). 이음 자리의 모양을 그리지 않는다. 점토와 다른 재료(돌)의 붙음은 없다
(진흙 모르타르는 마찰·틈 메움으로만 버틴다). 송진은 타지 않고, 송진을 얻는 과정(나무 상처)이 없다(장면에 덩이로 둔다).
얼리기(창 옮기기, A76)·지우기 때 그 물체의 이음은 풀린다(얼렸다 되살리면 다시 붙지 않는다)."""
import numpy as np
from ..m_matter import materials

F_MIN = 5.0             # N: 이보다 약하게 닿은 짝은 붙지 않는다
SETTLE_S = 0.1         # s: 젖은 점토는 누르기를 멈추고 이만큼 뒤에 잇는다
KEEP_S = 0.5            # s: 굳는 중인 짝이 이만큼 닿지 않으면(둘 중 하나라도 깨어 있을 때) 잊는다
REBIND = 0.1            # 세기가 10% 넘게 바뀌면 구속을 다시 건다
G0 = 5000               # 묶음 번호(감기 묶음 1000~과 겹치지 않게)


class Bonds:
    def __init__(self, world):
        self.w = world; self.pend = {}; self.joints = {}; self.group = {}; self.n = 0     # group: 몸체 → 묶음 번호
        self.log = []

    # ---- 물성 ----
    def _adh(self, o):
        return materials.get(self.w.objects[o]['material']).get('adhesive')

    def _water_frac(self, o):
        L = self.w.ledger; m = L[('object', o)]
        return L[('water', o)] / m if ('water', o) in L.index and m > 0 else 0.0

    def _soft(self, o, ad):
        if ad['kind'] == 'melt':
            hb = self.w.heat.bodies.get(o); return hb is not None and hb.mean_T() > ad['T_soft']
        return self._water_frac(o) > ad['f_plastic']

    def _yield(self, o, ad):
        return ad['soft_yield'] if ad['kind'] == 'melt' else self.w.clay.yield_stress(o)

    def _cap(self, o):
        """재료가 퍼질 수 있는 넓이 상한: 부피^(2/3)."""
        mat = materials.get(self.w.objects[o]['material']); return (self.w.ledger[('object', o)] / mat['density']) ** (2 / 3)

    def _joint_tau(self, key):
        """이음 세기: 접착 재료(또는 구운 이음 물성 joint_tau)인 쪽들의 가장 약한 값. 상대가 돌·나무면 접착 재료 쪽이 정한다."""
        t = [self._tau(o) for o in key if self._adh(o) is not None or 'joint_tau' in materials.get(self.w.objects[o]['material'])]
        return min(t) if t else 0.0

    def _tau(self, o):
        """이 물체 쪽 이음 전단 강도(지금 상태)."""
        mat = materials.get(self.w.objects[o]['material']); ad = mat.get('adhesive')
        if ad is None: return mat.get('joint_tau', 0.0)
        if ad['kind'] == 'melt': return 0.0 if self._soft(o, ad) else ad['tau']
        return min(self.w.clay.yield_stress(o), ad['tau_dry'])

    # ---- 제어 틱 ----
    def consume(self, P, dt):
        """쌍 요약(제어 틱마다): 무른 접착 재료가 눌린 짝을 적거나(melt) 바로 잇는다(wet). 그 뒤 굳은 짝을 잇고 풀린 이음을 거둔다."""
        w = self.w
        if len(P):
            a = P[:, 0].astype(np.int64) & 0x7FFFFF; b = P[:, 1].astype(np.int64) & 0x7FFFFF
            m = (w.slot_adh[a] | w.slot_adh[b]) & (w.slot_obj[a] >= 0) & (w.slot_obj[b] >= 0)
            if m.any():
                F = P[m, 2] / (dt * np.maximum(P[m, 11], 1.0)); tick = w.clock.tick
                for r, f in zip(P[m], F):
                    if self.pend:                                                # 굳는 중인 짝이 아직 닿아 있다
                        oa, ob = w.body_obj.get(int(r[0])), w.body_obj.get(int(r[1]))
                        e = self.pend.get((min(oa, ob), max(oa, ob))) if oa is not None and ob is not None else None
                        if e is not None: e['seen'] = tick
                    if f >= F_MIN: self._pressed(int(r[0]), int(r[1]), r[5:8], r[8:11], float(f))
        if self.pend: self._set()
        if self.joints: self._watch()

    def _pressed(self, ba, bb, p, n, F):
        """n: 쌍 법선(ba → bb)."""
        w = self.w; oa, ob = w.body_obj.get(ba), w.body_obj.get(bb)
        if oa is None or ob is None: return
        for o, other in ((oa, ob), (ob, oa)):
            ad = self._adh(o)
            if ad is None or not self._soft(o, ad): continue
            if ad['kind'] == 'wet':
                ad2 = self._adh(other)
                if ad2 is None or ad2['kind'] != 'wet' or not self._soft(other, ad2): continue   # 점토끼리만, 둘 다 젖어 있을 때
                y = max(self._yield(o, ad), self._yield(other, ad2))
            else:
                y = self._yield(o, ad)
            A = min(F / y, self._cap(o), self._cap(other) if self._adh(other) else np.inf)
            key = (min(oa, ob), max(oa, ob)); j = self.joints.get(key)
            if j is not None and j['A'] >= A: return
            R, x = w.body_frame(key[0]); nk = np.asarray(n, float) * (1.0 if oa == key[0] else -1.0)   # key[0] → key[1]
            e = self.pend.setdefault(key, dict(A=0.0, p=None, n=None, seen=0, pressed=0, glue=o, kind=ad['kind']))
            e.update(A=max(e['A'], A), p=R.T @ (np.asarray(p, float) - x), n=R.T @ (nk / (np.linalg.norm(nk) + 1e-300)), seen=w.clock.tick, pressed=w.clock.tick, glue=o, kind=ad['kind'])
            return

    def _set(self):
        """굳은(melt) 또는 바로 잇는(wet) 짝을 잇는다. 오래 닿지 않은 짝은 잊는다."""
        w = self.w; keep = int(KEEP_S / float(w.core.dt))
        for key in sorted(self.pend):
            e = self.pend[key]
            if any(w.objects[o]['body'] is None for o in key): self.pend.pop(key); continue
            if w.clock.tick - e['seen'] > keep and any(w.core.is_active(w.objects[o]['body']) for o in key):
                self.pend.pop(key); self.log.append((w.clock.tick, 'parted', *key)); continue   # 굳기 전에 떨어졌다(둘 다 잠들어 있으면 닿은 채다)
            ad = self._adh(e['glue'])
            if ad['kind'] == 'melt' and self._soft(e['glue'], ad): continue    # 아직 무르다
            if ad['kind'] == 'wet' and w.clock.tick - e.get('pressed', 0) < SETTLE_S / float(w.core.dt): continue   # 아직 누르는 중
            self.pend.pop(key); self._join(key, e)

    def _join(self, key, e):
        from .section import max_dim
        w = self.w; oa, ob = key
        old = self.joints.pop(key, None)
        if old is not None: w.core.remove_constraint(old['con'])
        A = max(e['A'], old['A'] if old else 0.0); tau = self._joint_tau(key)
        if tau <= 0: return
        F = tau * A; lever = min(0.05, 0.5 * min(self._size(oa), self._size(ob)))
        R, x = w.body_frame(oa); C = R @ e['p'] + x; n = R @ e['n']
        ba, bb = w.objects[oa]['body'], w.objects[ob]['body']
        if w.objects[oa].get('static'): ba, bb, n = bb, ba, -n
        g = self._group(ba, bb); self.n += 1
        mu = float(np.sqrt(w.body_material(ba)['friction'] * w.body_material(bb)['friction']))
        h = w.core.glue(ba, bb, C, n, mu, F, F * lever, G0 + 100000 + self.n)        # 풀림 묶음은 이음마다(하나가 넘쳐도 다른 이음은 그대로)
        Ra, _ = w.body_frame(w.body_obj[ba])
        self.joints[key] = dict(con=h, A=A, F=F, p=e['p'], n=e['n'], kind=e['kind'], glue=e['glue'], g=g, made=w.clock.tick, ba=ba, na=Ra.T @ n)
        self.log.append((w.clock.tick, 'join', oa, ob, A, F))

    def _size(self, o):
        from .section import max_dim
        g = self.w.geom.get(o); V = g.get('V', g.get('Vh'))
        return max_dim(V) if V is not None else 0.1

    def _group(self, ba, bb):
        """두 몸체의 묶음 번호: 이미 있는 쪽을 쓰고, 둘 다 다르면 둘째 묶음을 첫째로 옮긴다."""
        w = self.w; ga, gb = self.group.get(ba), self.group.get(bb)
        if ga is None and gb is None: self.n += 1; g = G0 + self.n
        else: g = ga if ga is not None else gb
        for b in [x for x, y in self.group.items() if y in (ga, gb) and y is not None] + [ba, bb]:
            self.group[b] = g
            if not w.objects[w.body_obj[b]].get('static'): w.core.set_bind(b, g)
        for k in range(len(w.agents)):                                    # 이미 쥔 쪽이 있으면 묶음 전부가 그 개체의 쥔 무리로(감기와 같다)
            for h in (0, 1):
                gb_ = int(w.core.gripped(k, h))
                if gb_ in (ba, bb): w.core.group_bound(gb_, k, 1)
        return g

    def _watch(self):
        """코어가 놓은 이음(과하중)을 거두고, 다시 무른 송진 이음을 풀고, 더 눌린 젖은 점토 이음을 넓힌다."""
        w = self.w
        for key in sorted(self.joints):
            j = self.joints[key]
            if not w.core.constraint_alive(j['con']):
                self._drop(key, 'broke'); continue
            if j['kind'] == 'wet' and all(self._adh(o) is not None and self._soft(o, self._adh(o)) for o in key):
                Ra, _ = w.body_frame(w.body_obj[j['ba']]); comp = float(np.asarray(w.core.constraint_load(j['con']))[:3] @ (Ra @ j['na']))   # b를 a에서 미는 쪽 = 압축
                if comp >= F_MIN:
                    A = min(comp / max(self._yield(o, self._adh(o)) for o in key), *(self._cap(o) for o in key))
                    if A > (1 + REBIND) * j['A']:
                        w.core.remove_constraint(j['con']); self.joints.pop(key)
                        self._join(key, dict(A=A, p=j['p'], n=j['n'], kind='wet', glue=j['glue'])); continue
            if j['kind'] == 'melt' and self._soft(j['glue'], self._adh(j['glue'])):
                w.core.remove_constraint(j['con']); self._drop(key, 'melted')
                self.pend[key] = dict(A=j['A'], p=j['p'], n=j['n'], seen=w.clock.tick, pressed=w.clock.tick, glue=j['glue'], kind='melt')

    def _drop(self, key, why):
        w = self.w; j = self.joints.pop(key); self.log.append((w.clock.tick, why, *key))
        live = {b for k in self.joints for o in k for b in [w.objects[o]['body']] if b is not None}
        for o in key:
            b = w.objects[o]['body']
            if b is not None and b not in live and b in self.group:
                self.group.pop(b)
                if not w.objects[o].get('static'): w.core.set_bind(b, 0)

    # ---- 열 주기 ----
    def heat_tick(self):
        """점토 이음의 세기를 지금 상태(물, 구움)로 다시 정한다(10% 넘게 바뀔 때만 다시 건다)."""
        w = self.w
        for key in sorted(self.joints):
            j = self.joints[key]
            if j['kind'] != 'wet': continue
            F = self._joint_tau(key) * j['A']
            if F > 0 and abs(F - j['F']) > REBIND * j['F']:
                w.core.remove_constraint(j['con']); self.joints.pop(key)
                self._join(key, dict(A=j['A'], p=j['p'], n=j['n'], kind='wet', glue=j['glue']))

    # ---- 물체가 사라질 때 ----
    def drop_obj(self, o):
        """지우거나 얼리는 물체의 이음을 푼다(몸체를 지우기 전에 불러야 한다: 구속이 지운 몸체를 가리키지 않게)."""
        w = self.w
        for key in [k for k in self.joints if o in k]:
            w.core.remove_constraint(self.joints[key]['con']); self._drop(key, 'removed')
        for key in [k for k in self.pend if o in k]: self.pend.pop(key)

    def mark(self, o):
        """접착 재료 물체의 몸체 칸에 거르기 표시(쌍 요약 벡터 거르기)."""
        w = self.w; b = w.objects[o]['body']
        if b is not None: w.slot_adh[b & 0x7FFFFF] = self._adh(o) is not None

    def state(self): return dict(pend={k: dict(v) for k, v in self.pend.items()}, joints={k: dict(v) for k, v in self.joints.items()}, group=dict(self.group), n=self.n, log=list(self.log))

    def load(self, st):
        st = st or {}; self.pend = {tuple(k): dict(v) for k, v in st.get('pend', {}).items()}; self.joints = {tuple(k): dict(v) for k, v in st.get('joints', {}).items()}
        self.group = dict(st.get('group', {})); self.n = st.get('n', 0); self.log = list(st.get('log', []))
