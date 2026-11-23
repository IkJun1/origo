"""물의 상태 변화(M04 '물(얼음·물·증기)', T02 '융해·응고·증발·응축이 잠열을 거친다', 위임 결정 A86).
- 녹음: 물성 'melt'가 있는 물체(얼음)는 열 모듈의 판 평균 온도가 녹는점을 넘은 몫의 현열(c·m·ΔT)을 잠열로 써서 녹는다(온도는 녹는점에 묶인다:
  가열 곡선의 평탄부). 녹은 물은 그 물체 밑 땅의 지표수로 간다(장부 이체). 녹은 몫이 5%를 넘으면 형상을 질량에 맞게 줄인다(revision +1).
- 응결: 공기 격자 칸의 수증기가 그 칸 온도의 포화 밀도를 넘으면 넘친 몫이 물이 되어 그 칸 밑 지표수로 떨어지고, 잠열(2.45 MJ/kg)이 그 칸 공기를 데운다.
shortcut: 언다(물 → 얼음)는 없다: 지표수·용기 물의 온도를 두지 않는다(추위 실험 때). 녹은 물이 물체 겉을 적시지 않는다. 승화가 없다."""
import numpy as np
from ..m_matter import materials

L_V = 2.45e6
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
            from .heat import grid
            hcell, _ = grid(np.array([hb.L])); wts = hcell[0] / hb.L                 # 칸 두께 무게(겉 칸이 얇다): 판의 열량 평균 온도
            T = float(np.sum(wts * hb.T))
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

    def state(self): return dict(melted=dict(self.melted))
    def load(self, st): self.melted = dict((st or {}).get('melted', {}))
