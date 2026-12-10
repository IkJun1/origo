"""물의 상태 변화(M04 '물(얼음·물·증기)', T02 '융해·응고·증발·응축이 잠열을 거친다', 위임 결정 A86).
- 녹음: 물성 'melt'가 있는 물체(얼음)는 열 모듈의 판 평균 온도가 녹는점을 넘은 몫의 현열(c·m·ΔT)을 잠열로 써서 녹는다(온도는 녹는점에 묶인다:
  가열 곡선의 평탄부). 녹은 물은 그 물체 밑 땅의 지표수로 간다(장부 이체). 녹은 몫이 5%를 넘으면 형상을 질량에 맞게 줄인다(revision +1).
- 응결: 공기 격자 칸의 수증기가 그 칸 온도의 포화 밀도를 넘으면 넘친 몫이 물이 되어 그 칸 밑 지표수로 떨어지고, 잠열(2.45 MJ/kg)이 그 칸 공기를 데운다.
- 얼기·녹기(지표수, A90): 칸 위 공기가 0 °C 밑이면 물이 잃는 열 q = (T_f − T_공기) / (1/h + d_얼음/k_얼음)(h = 대류 + 선형화한 복사,
  얼음 층이 두꺼워질수록 느려진다: Stefan)를 잠열로 써서 얼음이 된다. 0 °C 위면 h·(T_공기 − T_f)로 얼음이 녹아 물로 돌아간다. 얼음은 같은 지표수
  계정 안의 칸별 얼음 배열이다(흐르지 않고 스미지 않는다).
shortcut: 물 온도를 두지 않는다: 물이 0 °C에 있다고 보고 바로 얼기 시작한다(10 °C 물이면 식는 현열 c·ΔT/L_f = 12.5%만큼 빨리 언다).
얼음 층에 충돌이 없다(언 못 위에 설 수 없다)·그리지 않는다(언 칸은 마른 땅처럼 보인다)·해가 녹이지 않는다. 얼며 내는 잠열은 대기로 간다(창 공기를 데우지 않는다).
용기 속 물도 같은 식으로 수면에서 언다(A91, 수면 넓이 = 수위 단면 다각형). 보관 청크의 물은 얼지 않는다. 녹은 물이 물체 겉을 적시지 않는다. 승화가 없다."""
import numpy as np
from ..m_matter import materials

L_V = 2.45e6
L_F = 3.34e5
T_F = 273.15
K_ICE = 2.2           # 얼음 열전도율 W/mK
R_V = 461.5


def e_sat(T):
    """포화 수증기압(Pa), Tetens(물 위)."""
    Tc = np.asarray(T, float) - 273.15
    return 610.78 * np.exp(17.27 * Tc / (Tc + 237.3))


class Phase:
    def __init__(self, world):
        self.w = world; self.melted = {}             # 물체 → 형상을 줄이지 않은 녹은 질량(kg)

    def track(self):
        """녹는 재료의 새 물체에 열 상태를 준다(녹는점에서 시작: 0 °C 얼음). 물체 수가 바뀔 때만 훑는다."""
        w = self.w
        if getattr(self, '_n', None) == len(w.objects): return
        for o in range(getattr(self, '_n', 0), len(w.objects)):
            r = w.objects.get(o)
            if r is None or r['body'] is None: continue
            mt = materials.get(r['material']).get('melt')
            if mt is not None and o not in w.heat.bodies:
                hb = w.heat.get(o)
                if hb is not None: hb.T[:] = mt['T']
        self._n = len(w.objects)

    def heat_tick(self):
        """열 주기마다(열 모듈 step 뒤): 녹는 물체."""
        w = self.w
        for o, hb in list(w.heat.bodies.items()):
            r = w.objects.get(o)
            if r is None or r['body'] is None: continue
            mt = materials.get(r['material']).get('melt')
            if mt is None: continue
            T = hb.mean_T()
            if T <= mt['T']: continue
            m = w.ledger[('object', o)]; c = materials.get(r['material'])['c']
            dm = min(m, c * m * (T - mt['T']) / mt['L']); hb.T[:] = mt['T']         # 넘친 현열 → 잠열(평탄부)
            if dm <= 0: continue
            V, _ = w.mesh_world(o); p = V.mean(0); tmp = ('water', 'melt')
            if tmp not in w.ledger.index: w.ledger.open(tmp)
            if dm >= m * (1 - 1e-9) or m - dm < 1e-4:                              # 다 녹았다
                w.remove_object(o, tmp); w.water.surf.add(p[0], p[1], w.ledger[tmp], tmp); w.heat.bodies.pop(o, None); self.melted.pop(o, None); continue
            w.ledger.transfer(('object', o), ('water', 'melt'), dm); w.water.surf.add(p[0], p[1], dm, ('water', 'melt'))
            self.melted[o] = self.melted.get(o, 0.0) + dm
            if self.melted[o] > 0.05 * (m - dm): self._shrink(o)

    def _shrink(self, o):
        """형상을 남은 질량에 맞게 가운데로 줄인다(정확한 메시 부피 = 질량/밀도). 질량은 이미 옮겼다(줄인 형상의 부피 차를 장부가 다시 빼지 않게 0을 이체)."""
        w = self.w; g = w.geom.get(o); rho = materials.get(w.objects[o]['material'])['density']
        from ..m_matter.geometry import mesh_mass_props
        V, F = g['V'], g['F']; vol = mesh_mass_props(V, F, 1.0)[0]; target = w.ledger[('object', o)] / rho
        c = V.mean(0); V2 = c + (V - c) * (target / vol) ** (1 / 3)
        b = w.objects[o]['body']; m, _, I = mesh_mass_props(V2, F, rho)
        g.update(V=V2, rev=g['rev'] + 1); g.pop('E', None)
        w.core.set_shape(b, np.concatenate([[w.hull_radius], np.asarray(V2, np.float32).ravel()]).astype(np.float32), float(m), np.asarray(I, np.float32).ravel())
        w.changed.add(b); self.melted[o] = 0.0

    def condense(self):
        """공기 주기마다(공기 step 뒤): 포화를 넘은 수증기 → 지표수, 잠열 → 칸 공기."""
        w = self.w; air = w.air; v = air.f['vapor']
        sat = e_sat(air.T) / (R_V * air.T) * air.V                                   # 칸 포화 수증기 질량(kg)
        ex = v - sat
        if not (ex > 0).any(): return 0.0
        J = np.nonzero(ex > 0); dm = ex[J]
        v[J] -= dm; air.T[J] += L_V * dm / (1.2 * 1005.0 * air.V)                     # 잠열이 그 칸을 데운다(공기 ρ c_p, air.py와 같은 값)
        x = air.o[0] + (J[0] + 0.5) * air.cell; y = air.o[1] + (J[1] + 0.5) * air.cell
        s = w.water.surf; before = s.mass()
        j, i = s.ij(x, y); np.add.at(s.h, (j, i), dm / (1000.0 * s.cell ** 2)); s.reset_box()
        got = s.mass() - before; tot = float(dm.sum())
        if got > 0: w.ledger.transfer(air.account('vapor'), s.ACCOUNT, got)        # 배열이 실제로 받은 양(칸마다 더한 반올림까지 닫힌다)
        if tot - got > 0: w.ledger.transfer(air.account('vapor'), w.ledger.ROUNDING, tot - got)
        elif got - tot > 0: w.ledger.absorb_rounding(air.account('vapor'), got - tot)
        return got

    def _air_T(self, p):
        air = self.w.air; k = np.clip(np.floor((p - air.o) / air.cell).astype(int), 0, np.array(air.shape) - 1); return air.T[k[:, 0], k[:, 1], k[:, 2]]

    @staticmethod
    def _dm(Ta, A, liq, ice, dt):
        """수면 넓이 A의 물 liq kg·얼음 ice kg이 공기 Ta 밑에서 dt 동안 어는 양(녹으면 −)."""
        from .heat import H_CONV, SIGMA
        h = H_CONV + 4 * 0.97 * SIGMA * ((Ta + T_F) / 2) ** 3                         # 녹음(A86 시험)과 같은 선형화
        q = np.where(Ta < T_F, (T_F - Ta) / (1 / h + ice / (917.0 * A) / K_ICE), -h * (Ta - T_F))   # 얼면 +, 녹으면 −(W/m²)
        return np.clip(q * A * dt / L_F, -ice, liq)

    def freeze(self, dt):
        """공기 주기마다(그리고 빨리감기 한 시간마다): 지표수 칸·용기 속 물의 얼기·녹기. 수면 위 공기 칸 온도를 쓴다. 지표수의 바뀐 얼음 kg 합(얼면 +)을 돌려준다."""
        w = self.w; s = w.water.surf; air = w.air
        cs = w.water.containers
        if air.T_bg >= T_F and air.T.min() >= T_F and s.ice_kg <= 0 and not any(c.get('ice', 0.0) > 0 for c in cs.c.values()): return 0.0
        self._freeze_containers(dt)
        J, I = np.nonzero((s.h > 0) | (s.ice > 0))
        if not len(J): return 0.0
        c = s.cell; A = c * c
        Ta = self._air_T(np.stack([s.o[0] + (I + 0.5) * c, s.o[1] + (J + 0.5) * c, s.z[J, I] + s.h[J, I] + 0.5 * air.cell], 1))
        liq = s.h[J, I] * 1000.0 * A; ice = s.ice[J, I]
        dm = self._dm(Ta, A, liq, ice, dt)
        if not dm.any(): return 0.0
        h0 = s.h[J, I]; h1 = np.maximum(h0 - dm / (1000.0 * A), 0.0); f = np.where(h0 > 0, h1 / np.maximum(h0, 1e-300), 0.0)
        s.h[J, I] = h1; s.hu[J, I] *= f; s.hv[J, I] *= f; s.ice[J, I] = np.maximum(ice + dm, 0.0)       # 언 몫만큼 운동량도 준다
        before = s.ice_kg; s.ice_kg = float(s.ice.sum()); s.reset_box(); s.reconcile()           # 얼음 kg + 물 배열 = 같은 계정(반올림은 맞춤)
        return s.ice_kg - before

    def _freeze_containers(self, dt):
        """용기 속 물(A91): 수면 다각형 넓이로 같은 식. 얼음은 같은 계정 안의 ice kg이라 장부 이체가 없다."""
        w = self.w; cs = w.water.containers
        for o in sorted(cs.c):
            c = cs.c[o]; P = c['P']
            if len(P) < 3 or w.objects[o]['body'] is None: continue
            cen = P.mean(0); Q = P[np.argsort(np.arctan2(P[:, 1] - cen[1], P[:, 0] - cen[0]))]
            A = 0.5 * abs(np.dot(Q[:, 0], np.roll(Q[:, 1], -1)) - np.dot(Q[:, 1], np.roll(Q[:, 0], -1)))
            if A <= 0: continue
            ice = c.get('ice', 0.0); liq = cs.liquid(o) * 1000.0
            dm = float(self._dm(self._air_T((cen + [0, 0, 0.5 * w.air.cell])[None])[0], A, max(liq, 0.0), ice, dt))
            if dm: c['ice'] = min(max(ice + dm, 0.0), w.ledger[cs.account(o)])

    def state(self): return dict(melted=dict(self.melted))
    def load(self, st): self.melted = dict((st or {}).get('melted', {}))
