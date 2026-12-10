"""표면 흔적(M02 확장, EXP10): 긁기와 안료가 물체 표면에 남는 지속되는 표시. 흔적은 물체 상태(몸체 좌표 선분)이고 시각에 보인다.
- 안료: 물성 pigment(색)·pigment_wear(m³/J)가 있는 재료(숯, 황토)로 다른 표면을 문지르면 마찰 일 × 닳음률만큼 안료 덩이가 닳아 그 질량이
  대상의 ('mark', 대상) 계정으로 옮겨 간다(장부). 표시 넓이당 질량이 SIGMA_FULL에 닿으면 덮인다(불투명도 α = 질량/넓이/SIGMA_FULL ≤ 1).
- 긁기: 절단 모형(S04)이 대상에 홈을 파지만 아직 자르지 못한 몫이 홈 흔적이 된다(깊이 = 깎인 부피 / (길이 × 홈 너비), α = 깊이 / 0.3 mm ≤ 1, 어두운 선).
- 선은 같은 짝의 접촉이 이어지는 동안(이전 제어 틱, 2 cm 안) 이어 그린다. 대상 몸체 좌표에 두어 물체와 함께 움직이고 저장된다.
shortcut: 안료 덩이 형상은 닳아도 그대로다(질량·관성만 준다). 흔적은 형상을 바꾸지 않는다(홈도 보이기만 한다). 물체가 쪼개지면 흔적은 남은 큰 조각에 남는다.
흔적은 표면 0.3 mm 위 얇은 띠로 그린다(색은 대상 색과 섞은 4단계)."""
import numpy as np
from . import materials

SIGMA_FULL = 3e-3      # 안료가 표면을 덮어 진하게 보이는 넓이당 질량(kg/m²: 분필 선 몇 g/m², 어림·미검증)
GROOVE_FULL = 3e-4     # 이 깊이의 홈은 진하게 보인다(m)
F_MIN = 2.0            # 이보다 약한 평균 법선력의 문지름은 흔적을 남기지 않는다(N)
JOIN = 0.02            # 이어 그리는 거리(m)
OFFSET = 3e-4          # 표면 위 띠 높이(m)
LEVELS = 4


class Marks:
    def __init__(self, world):
        self.w = world; self.segs = {}; self.last = {}; self.changed = set()

    def account(self, obj):
        k = ('mark', obj)
        if k not in self.w.ledger.index: self.w.ledger.open(k)
        return k

    def _local(self, obj, p, n):
        R, x = self.w.body_frame(obj); return R.T @ (np.asarray(p, float) - x), R.T @ np.asarray(n, float)

    def _add(self, obj, key, p, n, width, rgb, kind, amount):
        """선분 하나(또는 점)를 더하거나 이어 그린다. amount: 안료 질량(kg) 또는 깎인 부피(m³)."""
        pl, nl = self._local(obj, p, n); tick = self.w.clock.tick; seg = self.segs.setdefault(obj, [])
        prev = self.last.get(key)
        p0 = prev[0] if prev is not None and tick - prev[1] <= 10 and np.linalg.norm(prev[0] - pl) < JOIN else pl
        L = float(np.linalg.norm(pl - p0)); area = max(L, width) * width
        a = amount / area / (SIGMA_FULL if kind == 'pigment' else GROOVE_FULL)
        mid = 0.5 * (p0 + pl)
        for s in reversed(seg[-4000:]):                                       # 같은 자리를 다시 그으면 그 흔적이 진해진다(겹친 선분에 더한다)
            if s['kind'] == kind and np.linalg.norm(0.5 * (s['p0'] + s['p1']) - mid) < 0.5 * max(s['w'], width):
                s['a'] = float(min(1.0, s['a'] + a)); self.last[key] = (pl, tick); self.changed.add(obj); return
        seg.append(dict(p0=p0, p1=pl, n=nl / (np.linalg.norm(nl) + 1e-300), w=float(width), rgb=tuple(rgb), kind=kind, a=float(min(1.0, a))))
        self.last[key] = (pl, tick); self.changed.add(obj)

    def consume(self, rows, dt):
        """코어 쌍 요약(제어 틱마다): 안료 재료가 문지른 짝."""
        w = self.w
        pig = w.slot_pig[rows[:, 0].astype(np.int64) & 0x7FFFFF] | w.slot_pig[rows[:, 1].astype(np.int64) & 0x7FFFFF]
        for r in rows[pig]:                                                   # 안료 재료가 낀 짝만(대부분의 장면은 없다)
            a, b = int(r[0]), int(r[1]); ma, mb = w.body_material(a), w.body_material(b)
            if ma is None or mb is None or r[3] <= 0: continue
            F = r[2] / (max(r[11], 1) * dt)
            if F < F_MIN: continue
            for crayon, tgt, mc, nn in ((a, b, ma, r[8:11]), (b, a, mb, -r[8:11])):
                if 'pigment' not in mc or 'pigment' in (mb if crayon == a else ma): continue
                co, go = w.body_obj.get(crayon), w.body_obj.get(tgt)
                if co is None or go is None: continue
                share = 0.5                                                   # 마찰 일은 두 면이 나눈다(어림)
                dm = min(mc['density'] * mc['pigment_wear'] * r[3] * share, 0.5 * w.ledger[('object', co)])
                if dm <= 0: continue
                w.ledger.transfer(('object', co), self.account(go), float(dm)); self._reweigh(co)
                width = float(np.clip(np.sqrt(abs(dm / mc['density']) / 1e-5), 3e-3, 2e-2))   # 닿는 폭 어림: 안료 덩이 접촉
                width = self._width(co, nn, width)
                self._add(go, (crayon, tgt), r[5:8], nn, width, mc['pigment'], 'pigment', dm)

    def _width(self, co, n_into, default):
        """안료 덩이가 대상 쪽으로 닿는 단면의 폭(δ0 깊이, 3 mm~2 cm)."""
        from ..s_solids.cutting import tool_contact
        from ..s_solids.section import edges
        g = self.w.geom.get(co)
        if 'V' not in g: return default
        if 'E' not in g: g['E'] = edges(g['F'])
        Vw, _ = self.w.mesh_world(co); A, e0, L, W = tool_contact(Vw, g['E'], np.asarray(n_into, float) / (np.linalg.norm(n_into) + 1e-300), depth=1e-3)
        return float(np.clip(max(W, L) if A > 0 else default, 3e-3, 2e-2))

    def _reweigh(self, obj):
        """닳은 안료 덩이의 질량·관성(형상은 그대로, shortcut)."""
        w = self.w; b = w.objects[obj]['body']; s = w.core.spec(b); m = w.ledger[('object', obj)]
        if s['mass'] > 0 and abs(m - s['mass']) > 1e-3 * s['mass']:
            w.core.set_mass_props(b, float(m), (np.array(s['inertia'], np.float32) * (m / s['mass'])).astype(np.float32))

    def scratch(self, tgt, tool, p, n_into, width, dV):
        """절단 모형이 판 홈(아직 자르지 못한 몫)의 흔적. 대상 색을 어둡게."""
        go = self.w.body_obj.get(tgt)
        if go is None: return
        col = np.asarray(materials.get(self.w.objects[go]['material'])['color']) * 0.45
        self._add(go, ('cut', tool, tgt), p, n_into, max(width, 1e-3), col, 'groove', dV)

    def drop(self, obj):
        self.segs.pop(obj, None); self.changed.add(obj)

    # ---- 그리기 ----
    def mesh(self, obj):
        """흔적 띠: [(삼각형 (n, 3, 3) 몸체 좌표, 색)] — 색은 대상 색과 섞어 LEVELS단계로 모은다."""
        segs = self.segs.get(obj, [])
        if not segs: return []
        base = np.asarray(materials.get(self.w.objects[obj]['material'])['color'], float); out = {}
        for s in segs:
            a = np.ceil(s['a'] * LEVELS) / LEVELS
            if a <= 0: continue
            rgb = tuple(np.round(base * (1 - a) + np.asarray(s['rgb']) * a, 3))
            d = s['p1'] - s['p0']; L = np.linalg.norm(d); n = s['n']
            if L < 1e-6: d = np.cross(n, [1.0, 0, 0]) if abs(n[0]) < 0.9 else np.cross(n, [0, 1.0, 0]); L = 0.0
            d = d / np.linalg.norm(d); side = np.cross(n, d); side /= np.linalg.norm(side) + 1e-300
            h = s['w'] / 2; up = -n * OFFSET                                      # n은 대상 안쪽: 바깥으로 띄운다
            p0 = s['p0'] - d * (h if L == 0 else 0); p1 = s['p1'] + d * (h if L == 0 else 0)
            A, B, C, D = p0 - side * h + up, p0 + side * h + up, p1 + side * h + up, p1 - side * h + up
            out.setdefault(rgb, []).extend([np.concatenate([A, B, C]), np.concatenate([A, C, D]), np.concatenate([A, C, B]), np.concatenate([A, D, C])])   # 양면
        return [(np.array(t, np.float32).reshape(-1, 3, 3), c) for c, t in out.items()]

    def state(self): return {k: [dict(s) for s in v] for k, v in self.segs.items()}
    def load(self, st): self.segs = {k: [dict(s) for s in v] for k, v in (st or {}).items()}; self.changed = set(self.segs)
