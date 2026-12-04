"""불·반응(C02·C04, ARCHITECTURE 2절 '강하게 결합된 고리는 한 모듈 안에서'). 열 모듈과 같은 100 ms 주기에 함께 돈다.
반응 표(C01·C03 단순화, 질량 균형을 맞춘 것만): 값은 물성(M01)에서 온다.
  R0 불꽃 없는 탄화: 겉 온도 > 탄화 온도면 나무 → char_yield 숯 + 타지 않은 휘발분(생성 기체), 열 없음
  R1 불꽃 열분해: 나무 → char_yield 숯 + (1 − char_yield) 휘발분, 휘발분 + o2_vol·휘발분 산소 → 생성 기체(+ 연기), 열 hc_vol J/kg 휘발분
  R2 숯 산화(잉걸): 숯 → ash_frac 재 + (1 − ash_frac) 탄소, 탄소 + 2.67 산소 → 생성 기체, 열 hc_char J/kg 숯
  증발(T02): 열 모듈이 한다.
- 발화: 판(또는 마찰 국소 기둥)의 겉 칸 온도 ≥ 발화 온도(물성)이고 산소 몫 ≥ 0.15. 물이 남은 칸은 끓는점에 묶여 넘지 못한다(젖은 연료).
- 타는 넓이 A_b는 발화한 자리(국소 기둥 넓이나 판 넓이의 일부)에서 불꽃 확산 속도(물성)로 커진다. 불꽃 열분해 속도 = 질량 유속 × A_b.
- 불꽃·잉걸의 열: f_self는 제 겉으로(불꽃 되먹임), 나머지 가운데 χ_r은 복사로 둘레 물체에(1/(4πr²)), 남은 것은 대류로 공기 칸에.
  불꽃 높이(Heskestad) 안의 물체는 불꽃 대류(h_f(T_f − T))도 받는다.
- 꺼짐: 연료가 없으면, 산소 몫이 문턱 밑이면(불꽃 0.15, 잉걸 0.05), 겉 온도가 불꽃은 발화 온도 − 150 K, 잉걸은 숯 발화 온도 밑으로 식으면.
- 닫힌 부피: 타는 물체 둘레로 광선 26개(0.5 m + 물체 크기, 개체 몸은 무시)를 쏴 모두 막히면 그 둘레 공기를 닫힌 부피 노드로 떼어
  낸다(공기 격자 2 m는 작은 공간을 못 본다, A17). 하나라도 열리면 노드를 칸에 돌려준다. shortcut: 틈새 누설은 없다(닫히거나 열리거나).
- 숯·재(C04): 물체 조성(나무·숯·재 질량)이 상태다. 다 탄 물체(나무 + 숯 < 3%)는 지우고 재를 분진 계정에 둔다. 숯은 같은 규칙으로 다시 탄다.
shortcut: 타면서 형상이 줄지 않는다(밀도만 준다). 불꽃·연기 모양은 시각 프록시다(크기·밝기가 발열량의 함수)."""
import numpy as np
from ..m_matter import materials
from ..t_thermal.heat import SIGMA
from ..i_interface import body_spec as bs

T_FLAME, H_FLAME, EPS_FLAME = 1100.0, 30.0, 0.3   # 불꽃 온도 K, 작은 물체의 불꽃 대류 W/m²K, 불꽃 방사율(불꽃 접촉 25~80 kW/m², 사전 지식)
O2_FLAME, O2_GLOW = 0.15, 0.05          # 산소 몫 문턱(부피비 어림, 사전 지식)
CHI_R, F_SELF, F_SELF_GLOW = 0.3, 0.3, 0.15   # 복사 몫, 불꽃 되먹임 몫, 잉걸 되먹임 몫(어림: 홀로 남은 숯은 식어 꺼지고 숯 더미는 서로 데워 탄다)
O2_PER_CHAR = 32.0 / 12.0
ALPHA_SKIN, R_NEAR = 0.95, 0.3          # 피부·옷의 긴 파장 흡수율(사전 지식), 몸 복사 거리 하한 m(그 안은 점 광원이 맞지 않는다)
PERIOD_DT = 0.1                         # 열·불 주기(s): 열흐름(W)을 에너지(J)로 바꿀 때
PYRO_FRAC = 0.2                         # 불꽃 없는 탄화의 질량 유속은 불꽃 유속의 이 몫까지(발화 온도에서, 어림·미검증)
A_QUENCH = 1e-4                         # 1 cm²: 이보다 작은 불꽃이 2초 넘게 번지지 못하면 꺼진다(소염 어림, 미검증)
DIRS = np.array([[x, y, z] for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)], float)
DIRS /= np.linalg.norm(DIRS, axis=1, keepdims=True)


class Burn:
    __slots__ = ('obj', 'wood', 'char', 'ash', 'm0', 'A_b', 'flaming', 'glowing', 'hrr', 'encl', 'lf', 'at', 'stall')

    def __init__(self, obj, mass):
        self.obj = obj; self.wood = mass; self.char = 0.0; self.ash = 0.0; self.m0 = mass
        self.A_b = 0.0; self.flaming = False; self.glowing = False; self.hrr = 0.0; self.encl = None; self.lf = 0.0; self.at = None; self.stall = 0.0   # at: 타는 자리(물체 좌표), stall: 번지지 못한 시간


class Fire:
    def __init__(self, world):
        self.w = world; self.burn = {}; self.log = []; self.heat_out = 0.0; self.colors = {}; self.spot_flux = {}

    def state(self):
        return {k: {s: getattr(b, s) for s in Burn.__slots__} for k, b in self.burn.items()}

    def load(self, st):
        self.burn = {}
        for k, d in (st or {}).items():
            b = Burn.__new__(Burn)
            for s in Burn.__slots__: setattr(b, s, d[s])
            self.burn[k] = b

    def on_split(self, parent, child):
        """조각은 부모 조성(나무·숯·재)을 질량 비로 나눠 받는다(M03)."""
        b = self.burn.get(parent)
        if b is None: return
        w = self.w; mp, mc = w.ledger[('object', parent)], w.ledger[('object', child)]; f = mc / (mp + mc)
        c = self.state_of(child); c.wood, c.char, c.ash = b.wood * f, b.char * f, b.ash * f; c.m0 = b.m0 * f
        b.wood, b.char, b.ash, b.m0 = b.wood * (1 - f), b.char * (1 - f), b.ash * (1 - f), b.m0 * (1 - f)

    def state_of(self, obj):
        o = self.w.objects[obj]; m = materials.get(o['material'])
        if 'ignition_T' not in m: return None
        b = self.burn.get(obj)
        if b is None: b = self.burn[obj] = Burn(obj, self.w.ledger[('object', obj)])
        return b

    def o2(self, b, at):
        air = self.w.air
        if b is not None and b.encl is not None: return 0.21 * b.encl['o2'] / max(air.O2_REF * b.encl['vol'], 1e-12)   # 닫힌 노드의 산소 밀도
        return air.o2_frac(at)

    # ---- 한 걸음 ----
    def step(self, dt, heat):
        """발화 판정 → 반응(장부 이체) → 둘레로 가는 열흐름(다음 열 걸음에 넣는다)."""
        w = self.w; air = w.air
        fluxes = {}; self.spot_flux = {}
        # 발화: 열 상태가 있는 탈 수 있는 물체
        for o, hb in list(heat.bodies.items()):
            if w.objects[o]['body'] is None or w.objects[o].get('static'): continue   # 정적 받침은 타지 않는다(A39)
            m = materials.get(w.objects[o]['material'])
            if 'ignition_T' not in m: continue
            b = self.burn.get(o)
            if b is not None and (b.flaming or b.glowing): continue
            Ts = hb.T[0]; Tsp = hb.spot_T[0] if hb.spot else 0.0
            if max(Ts, Tsp) < m['ignition_T']: continue
            c = w.centroids([o])[0]
            if self.o2(b, c) < O2_FLAME: continue
            b = self.state_of(o)
            if b.wood > 0: b.flaming = True
            elif b.char > 0: b.glowing = True
            else: continue
            b.A_b = max(b.A_b, hb.spot_A if Tsp >= m['ignition_T'] else 0.2 * hb.A)
            if Tsp >= m['ignition_T'] and hb.f_track: b.at = np.mean(hb.f_track[-10:], 0)   # 마찰 자리에서 붙었다
            self.log.append((w.clock.tick, 'ignite', o, float(max(Ts, Tsp))))
        # 비불꽃 탄화(R0): 불이 붙지 않아도 겉이 탄화 온도를 넘으면 나무가 천천히 숯 + 타지 않은 휘발분(생성 기체 계정)이 된다
        for o, hb in list(heat.bodies.items()):
            if w.objects[o]['body'] is None or w.objects[o].get('static'): continue
            m = materials.get(w.objects[o]['material'])
            if 'char_onset_T' not in m or hb.T[0] <= m['char_onset_T']: continue
            b = self.state_of(o)
            if b.flaming or b.glowing or b.wood <= 0: continue
            frac = min(1.0, (hb.T[0] - m['char_onset_T']) / (m['ignition_T'] - m['char_onset_T']))
            dw = min(b.wood, PYRO_FRAC * m['burn_flux'] * frac * hb.A * dt); vol = dw * (1 - m['char_yield'])
            b.wood -= dw; b.char += dw * m['char_yield']
            c = w.centroids([o])[0]; w.ledger.transfer(('object', o), air.account('products'), vol); air.add_mass(c, 'products', vol)
        # 반응
        burning = [b for b in self.burn.values() if (b.flaming or b.glowing) and w.objects[b.obj]['body'] is not None]
        for b in burning:
            o = b.obj; m = materials.get(w.objects[o]['material']); hb = heat.get(o)
            V, _ = w.mesh_world(o); c = self.where(b, V)
            self._enclosure(b, c, V)
            ox = self.o2(b, c)
            T_s = max(hb.T[0], hb.spot_T[0] if hb.spot else 0.0)
            if b.flaming and (b.wood <= 0 or ox < O2_FLAME or T_s < m['ignition_T'] - 150):
                b.flaming = False; self.log.append((w.clock.tick, 'flame_out', o, float(ox)))
                if b.char > 0 and ox >= O2_GLOW and T_s >= m['char_ignition_T']: b.glowing = True
            if b.glowing and (b.char <= 0 or ox < O2_GLOW or T_s < m['char_ignition_T']):
                b.glowing = False; self.log.append((w.clock.tick, 'glow_out', o, float(ox)))
            if not (b.flaming or b.glowing): b.hrr = 0.0; continue
            # 번짐: 타는 자리의 온도가 높고 옆 겉이 말랐을수록 빠르다(옆 겉 칸에 물이 남으면 막힌다)
            dry = 1.0 if hb.water[0] <= 0 else 0.0
            spread = m['flame_spread'] * dry * max(0.0, min(1.0, (T_s - 373.15) / (m['ignition_T'] - 373.15)))
            b.A_b = min(hb.A, b.A_b + 2 * np.sqrt(np.pi * b.A_b) * spread * dt)
            b.stall = b.stall + dt if spread <= 0 and b.A_b < 0.9 * hb.A else 0.0
            if b.flaming and b.A_b < A_QUENCH and b.stall > 2.0:          # 번지지 못하는 아주 작은 불꽃은 열을 잃어 꺼진다(소염)
                b.flaming = False; b.glowing = False; b.hrr = 0.0; self.log.append((w.clock.tick, 'quench', o, b.A_b)); continue
            Q = 0.0
            if b.flaming:
                dw = min(b.wood, m['burn_flux'] * b.A_b * dt); vol = dw * (1 - m['char_yield'])
                need = vol * m['o2_vol']; got = self._take_o2(b, c, need); f = got / need if need > 0 else 0.0
                dw *= f; vol *= f
                b.wood -= dw; b.char += dw * m['char_yield']; Q += vol * m['hc_vol']
                self._products(b, o, c, vol, got, vol * m['smoke_yield'])
            if b.glowing or (b.flaming and b.char > 0):
                dc = min(b.char, m['char_flux'] * b.A_b * dt * (1.0 if b.glowing else 0.2))
                carbon = dc * (1 - m['ash_frac']); need = carbon * O2_PER_CHAR; got = self._take_o2(b, c, need); f = got / need if need > 0 else 0.0
                dc *= f; carbon *= f
                b.char -= dc; b.ash += dc * m['ash_frac']; Q += carbon * m['hc_char']
                self._products(b, o, c, carbon, got, 0.0)
            b.hrr = Q / dt; self.heat_out += Q
            fs = F_SELF if b.flaming else F_SELF_GLOW
            # 불꽃 되먹임: 타는 넓이가 겉보다 작으면 그 자리(국소 기둥, 넓이 = 타는 넓이)에, 아니면 겉 전체에
            if b.A_b < 0.9 * hb.A:
                hb.spot = True if hb.spot else hb.start_spot(); hb.spot_A = b.A_b; hb.spot_idle = 0.0
                self.spot_flux[o] = self.spot_flux.get(o, 0.0) + fs * b.hrr / b.A_b
            else:
                fluxes[o] = fluxes.get(o, 0.0) + fs * b.hrr / max(hb.A, 1e-9)
            if air: air.add_heat(c, (1 - fs) * (1 - CHI_R) * Q)
            D = min(float(np.ptp(V[:, :2], 0).max()), 2 * np.sqrt(b.A_b / np.pi))
            b.lf = max(0.0, 0.235 * (b.hrr / 1e3) ** 0.4 - 1.02 * D)       # Heskestad 불꽃 높이(m), 지름은 타는 넓이에서
            self._update_mass(b, o)
        # 둘레 물체로 가는 열: 타는 물체마다 복사 + 불꽃 대류
        if burning:
            self._radiate(burning, heat, fluxes)
            if w.agents and len(w.physio.T) == len(w.agents): self._warm_agents(burning, dt)
        self._colors(heat)
        return fluxes

    def where(self, b, V):
        """불꽃 자리(세계): 타는 넓이가 겉의 일부이고 붙은 자리를 알면 그 자리, 아니면 물체 중심."""
        hb = self.w.heat.bodies.get(b.obj)
        if b.at is not None and hb is not None and b.A_b < 0.9 * hb.A:
            R, x = self.w.body_frame(b.obj); return R @ b.at + x
        return V.mean(0)

    def _take_o2(self, b, c, need):
        # 산소를 닫힌 노드나 공기 칸에서 꺼내 생성 기체 계정으로 옮긴다(장부)
        if need <= 0: return 0.0
        w = self.w
        if b.encl is not None:
            got = min(need, b.encl['o2']); b.encl['o2'] -= got
            w.ledger.transfer(('encl', b.obj), w.air.account('products'), got); w.air.add_mass(c, 'products', got)
            return got
        got = w.air.take(c, 'O2', need); w.ledger.transfer(w.air.account('O2'), w.air.account('products'), got); w.air.add_mass(c, 'products', got)
        return got

    def _products(self, b, o, c, fuel, o2_used, smoke):
        # 탄 연료(물체 질량) → 생성 기체·연기(공기 칸과 장부)
        w = self.w
        w.ledger.transfer(('object', o), w.air.account('products'), fuel - smoke); w.air.add_mass(c, 'products', fuel - smoke)
        if smoke > 0: w.ledger.transfer(('object', o), w.air.account('smoke'), smoke); w.air.add_mass(c, 'smoke', smoke)

    def _update_mass(self, b, o):
        w = self.w; m = w.ledger[('object', o)]
        solid = b.wood + b.char
        if solid < 0.03 * b.m0:                                    # 다 탔다: 재만 남는다(분진 계정)
            w.remove_object(o, w.ash_account()); self.log.append((w.clock.tick, 'ash', o, b.ash)); b.flaming = b.glowing = False; b.hrr = 0.0
            w.heat.bodies.pop(o, None); return
        bid = w.objects[o]['body']; s = w.core.spec(bid)
        if m < 0.95 * s['mass']:                                   # Jolt 질량은 5%씩 늦게 따라간다
            w.core.set_mass_props(bid, float(m), (np.array(s['inertia'], np.float32) * (m / s['mass'])).astype(np.float32))

    def _enclosure(self, b, c, V):
        # 닫힌 부피 노드: 0.5초마다 광선 26개로 둘레가 막혔는지 본다. 막히면 그 부피의 산소를 공기 칸에서 노드로 떼어 내고,
        # 열린 광선 비율로 바깥 칸과 섞는다. 다시 열리면 남은 산소를 칸에 돌려준다(모두 장부 이체)
        w = self.w; air = w.air
        if w.clock.tick % 250: return
        bid = w.objects[b.obj]['body']; r = 0.5 * float(np.ptp(V, 0).max()) + 0.5
        ignore = np.array([bid, *sorted(w.agent_body_set())], np.uint32)    # 몸은 공기를 막지 않는다(틈이 많다)
        frac, hit = w.core.cast_rays(np.repeat(c[None], len(DIRS), 0), c + DIRS * r, ignore)
        blocked = (frac < 1.0) & (frac * r > 2e-3); dist = frac * r          # 닿은 물체 안에서 시작한 광선(0에서 맞음)은 막힘으로 보지 않는다
        closed = 1.0 if blocked.all() else 0.0                               # 광선 26개가 모두 막혀야 닫힌 부피다(하나라도 열리면 공기가 돈다)
        acct = ('encl', b.obj)
        if acct not in w.ledger.index: w.ledger.open(acct)
        if closed >= 1.0 and b.encl is None:
            vol = float(4 / 3 * np.pi * np.mean(np.clip(dist, 0.01, r) ** 3))
            o2 = air.take(c, 'O2', air.o2_density(c) * vol); w.ledger.transfer(air.account('O2'), acct, o2)
            b.encl = dict(o2=o2, vol=vol, open=1 - closed)
            self.log.append((w.clock.tick, 'enclosed', b.obj, vol))
        elif b.encl is not None and closed < 1.0:
            w.ledger.transfer(acct, air.account('O2'), b.encl['o2']); air.add_mass(c, 'O2', b.encl['o2']); b.encl = None
        elif b.encl is not None:                                       # 열린 광선 비율만큼 바깥 산소 밀도로 다가간다(어림)
            b.encl['open'] = 1 - closed
            want = b.encl['open'] * (air.o2_density(c) * b.encl['vol'] - b.encl['o2'])
            if want > 0:
                got = air.take(c, 'O2', want); w.ledger.transfer(air.account('O2'), acct, got); b.encl['o2'] += got

    def _radiate(self, burning, heat, fluxes):
        """타는 물체가 둘레 물체(2 m 안, 정적 제외)에 주는 열. 에너지를 만들지 않는다:
        - 복사: χ_r 몫이 등방으로 퍼진다. 받는 물체는 투영 넓이(겉넓이/4)만큼 받는다(합 ≤ 복사 몫).
        - 불꽃 접촉: 불꽃(Heskestad 높이) 안 물체가 h_f(T_f − T) + ε_f σ T_f⁴을 원하지만, 그 합은 불꽃의 대류 몫을 넘지 못한다(넘으면 비례로 줄인다).
          남은 대류 몫은 공기 칸으로 간다(반응 단계에서 이미 넣은 몫에서 빼지 않는다: 접촉 몫만큼 공기에서 덜어 낸다)."""
        w = self.w; air = w.air
        cb_all = np.array([self.where(b, w.mesh_world(b.obj)[0]) for b in burning if w.objects[b.obj]['body'] is not None])
        if not len(cb_all): return
        lo, hi = cb_all.min(0) - 2.0, cb_all.max(0) + 2.0
        cand = [o for o, v in w.objects.items() if v['body'] is not None and not v.get('static') and 'k' in materials.get(v['material'])]
        if not cand: return
        C = w.centroids(cand); near = np.all((C >= lo) & (C <= hi), 1)       # 불 둘레 2 m 상자 안만
        cand = [o for o, k_ in zip(cand, near) if k_]; C = C[near]
        if not cand: return
        C = w.centroids(cand)
        for b in burning:
            if b.hrr <= 0 or w.objects[b.obj]['body'] is None: continue
            fs = F_SELF if b.flaming else F_SELF_GLOW
            Vb, _ = w.mesh_world(b.obj); cb = self.where(b, Vb); hb0 = heat.bodies.get(b.obj)
            whole = hb0 is None or b.at is None or b.A_b >= 0.9 * hb0.A
            rb = 0.01 if not whole else 0.0
            src = Vb if whole else cb[None]                               # 불꽃의 밑: 다 타면 물체 전체, 아니면 타는 자리
            d = C - cb; r = np.linalg.norm(d, axis=1)
            rad = CHI_R * (1 - fs) * b.hrr; conv = (1 - CHI_R) * (1 - fs) * b.hrr
            want = {}
            for j in np.nonzero((r < 2.0) & (r > 1e-6))[0]:
                o = cand[j]
                if o == b.obj: continue
                hbj = heat.get(o)
                if hbj is None: continue
                q = rad / (4 * np.pi * max(r[j], 0.05) ** 2) / 4             # 투영 넓이 = 겉넓이/4(볼록체 평균)
                if q > 20.0 or o in heat.bodies: fluxes[o] = fluxes.get(o, 0.0) + q
                dd = C[j] - src; k = np.argmin(np.hypot(dd[:, 0], dd[:, 1]))
                horiz = np.hypot(*dd[k, :2]); dz = C[j, 2] - src[:, 2].min()
                if b.flaming and horiz < rb + 0.3 * b.lf + 0.02 and -0.02 <= dz <= b.lf + 0.02:   # 불꽃 안
                    want[o] = (H_FLAME * (T_FLAME - hbj.T[0]) + EPS_FLAME * SIGMA * T_FLAME ** 4, hbj.A / 2)   # 불꽃에 잠긴 몫은 겉의 절반
            tot = sum(qf * A for qf, A in want.values())
            f = min(1.0, conv / tot) if tot > 0 else 0.0
            for o, (qf, A) in want.items(): fluxes[o] = fluxes.get(o, 0.0) + f * qf / 2   # 겉 평균 열흐름(절반 넓이에 qf)
            if air and tot > 0: air.add_heat(cb, -f * tot * PERIOD_DT)       # 접촉으로 준 몫은 공기에 가지 않았다

    def _warm_agents(self, burning, dt):
        """불 복사가 개체 몸에 닿는다(A118). 복사 몫 χ_r(1 − f_self)·HRR을 불꽃 가운데(타는 자리 + 불꽃 높이/2)의 점 광원으로 보고,
        몸통 캡슐이 광원 쪽으로 보이는 투영 넓이(4·반지름·반길이·sin + π·반지름²·|cos|) × 흡수율 ALPHA_SKIN만큼 받는다(거리는 몸통 축의 가장 가까운 점까지, R_NEAR 밑은 R_NEAR).
        광원 → 그 점 광선이 막히면(벽·돌·흙. 타는 물체와 개체 몸은 무시) 받지 않는다. 받은 에너지는 생리 rad(J)에 쌓여 1초마다 체온으로 간다.
        복사 몫 가운데 둘레 물체가 받지 않은 것은 세계 밖으로 나가는 것이라, 몸이 그 일부를 받아도 에너지를 만들지 않는다.
        shortcut: 뜨겁기만 한 물체(데운 돌)와 해의 복사는 없다. 다른 개체 몸은 가리지 않는다. 쪼그리거나 누워도 선 몸통 캡슐로 본다."""
        w = self.w; ph = w.physio; R, h = bs.TORSO['radius'], bs.TORSO['half_len']
        X = w.core.poses64(np.array([a['torso'] for a in w.agents], np.uint32))[:, :3]; live = np.nonzero(~ph.dead)[0]
        if not len(live): return
        ignore = np.array(sorted({w.objects[b.obj]['body'] for b in burning if w.objects[b.obj]['body'] is not None} | w.agent_body_set()), np.uint32)
        for b in burning:
            if b.hrr <= 0 or w.objects[b.obj]['body'] is None: continue
            c = self.where(b, w.mesh_world(b.obj)[0]) + [0.0, 0.0, 0.5 * b.lf]
            p = X[live].copy(); p[:, 2] = np.clip(c[2], p[:, 2] - h, p[:, 2] + h)
            d = p - c; r = np.linalg.norm(d, axis=1); r_ = np.maximum(r, R_NEAR)
            A = 4 * R * h * np.hypot(d[:, 0], d[:, 1]) / r_ + np.pi * R ** 2 * np.abs(d[:, 2]) / r_
            q = ALPHA_SKIN * A * CHI_R * (1 - (F_SELF if b.flaming else F_SELF_GLOW)) * b.hrr / (4 * np.pi * r_ ** 2)
            frac, _ = w.core.cast_rays(np.repeat(c[None], len(p), 0), p, ignore)
            q[(frac < 1.0) & (frac * r > 2e-3)] = 0.0                        # 광원이 물체 안에서 시작하면(0에서 맞음) 막힘으로 보지 않는다
            ph.rad[live] += q * dt

    def _colors(self, heat):
        """시각 물성: 숯 몫으로 나무 색 → 검정, 타는 동안 붉게(프록시). 바뀐 것만 렌더에 보낸다."""
        w = self.w
        for o, b in self.burn.items():
            if w.objects[o]['body'] is None: continue
            base = np.array(materials.get(w.objects[o]['material'])['color']); solid = b.wood + b.char + b.ash
            frac = (b.char + b.ash) / solid if solid > 0 else 0.0
            col = base * (1 - frac) + np.array([0.06, 0.05, 0.05]) * frac
            if b.flaming or b.glowing: col = 0.5 * col + 0.5 * np.array([1.0, 0.35, 0.05])
            col = tuple(np.round(col, 2))
            if self.colors.get(o) != col: self.colors[o] = col; w.recolor.add(o)
