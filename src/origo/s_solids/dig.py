"""S04 파기(위임 결정 A89): 도구가 땅(지형 높이장)을 흙의 파기 강도보다 센 압력으로 누르며 미끄러지면, 그 제어 틱 마찰 일 W로
흙 부피 W / 파기 에너지(물성 dig_energy)를 판다. 판 흙은 가장 가까운 지형 표본을 낮추고 미끄럼 방향 다음 표본을 같은 부피만큼 올린다(흙더미).
표본 넓이가 같아 지형 부피가 정확히 보존된다(높이 표는 요청한 값, Jolt 충돌은 블록 양자화로 최대 약 1 mm 다르다).
한 표본에 1 mm(0.25 L) 넘게 모이면 지형을 고친다(Jolt `SetHeights`, 몸체 표·높이 표·Python 높이·물 바닥·렌더가 같이 따른다).
압력은 절단과 같은 날 단면 넓이(s_solids/cutting.tool_contact)로 잰다. 모델은 재료 이름으로 갈리지 않는다(땅 재료의 dig_strength·dig_energy).
shortcut: 지형 표본이 0.5 m 간격이라 구덩이는 1 m 남짓보다 좁지 않다(씨앗 구멍 같은 작은 홈은 못 판다). 판 흙은 물체(흙덩이)가 되지 않고 이웃 표본에 쌓인다.
파낸 흙의 물(흙 버킷)은 칸에 그대로 둔다."""
import numpy as np
from ..m_matter import materials
from .cutting import tool_contact

DH_MIN = 1e-3          # 표본 높이 1 mm
F_MIN = 5.0
W_MIN = 1e-3          # 제어 틱 마찰 일 1 mJ(흙 2 mm³) 밑 접촉은 세지 않는다. shortcut: 그런 접촉이 한 표본을 1 mm 파려면 21분 넘게 쉬지 않고 긁어야 한다. 막대로 100 N·0.3 m/s 파기는 약 0.15 J다


class Dig:
    def __init__(self, world):
        self.w = world; self.acc = {}          # (지형 몸체, j, i) → [모인 부피 m³, 미끄럼 방향 x, y]
        self.dug = 0.0                         # 판 부피 합(진단)

    def terrains(self):
        w = self.w; t = {w.terrain_body: (w.H, w.origin)}
        for sd in w.side.values(): t[sd['body']] = (sd['H'], sd['origin'])
        return t

    def consume(self, P, dt):
        """쌍 요약을 배열로 먼저 거른다(땅–물체 쌍, 마찰 일 ≥ W_MIN, 수직 힘 ≥ F_MIN). 남은 행만 날 단면 넓이로 압력을 잰다.
        행마다 단면을 재면 P03(차이는 돌 약 280개가 땅을 스친다)에서 제어 틱 형상 사건 시간이 4초/벽시계 초가 됐다."""
        w = self.w; T = self.terrains(); soil = materials.get('soil')
        if 'dig_energy' not in soil or not len(P): return
        tids = np.fromiter(T, np.int64, len(T)); a = P[:, 0].astype(np.int64); b = P[:, 1].astype(np.int64)
        ta, tb_ = (a[:, None] == tids).any(1), (b[:, None] == tids).any(1); other = np.where(ta, b, a) & 0x7FFFFF
        Fn = P[:, 2] / (dt * np.maximum(P[:, 11], 1.0))
        m = (ta ^ tb_) & (w.slot_obj[other] >= 0) & (P[:, 3] >= W_MIN) & (Fn >= F_MIN)
        for k in np.nonzero(m)[0]:
            r = P[k]
            tb, tool, n_into = (int(r[0]), int(r[1]), -r[8:11]) if ta[k] else (int(r[1]), int(r[0]), r[8:11])   # 법선은 a → b: 도구에서 땅 쪽은 −n
            o = w.body_obj[tool]; g = w.geom.get(o)
            if 'V' not in g: continue
            n_into = n_into / (np.linalg.norm(n_into) + 1e-300)
            Vw, E = w.mesh_world(o); A, _, _, _ = tool_contact(Vw, E, n_into)
            if A <= 0 or Fn[k] / A < soil['dig_strength']: continue
            S = np.array([[r[12], r[13], r[14]], [r[13], r[15], r[16]], [r[14], r[16], r[17]]]); ev, evec = np.linalg.eigh(S); d = evec[:, -1]
            Vt = w.core.poses64(np.array([tool], np.uint32))[0][7:10]
            if d @ Vt < 0: d = -d                                                       # 미끄럼 축의 지금 방향
            self._add(tb, T[tb], r[5:8], float(r[3]) / soil['dig_energy'], d[:2])

    def _add(self, tb, HO, p, dv, d):
        H, org = HO; n = H.shape[0]; cell = 2 * 64.0 / (n - 1)
        i = int(np.clip(np.rint((p[0] - org[0] + 64.0) / cell), 0, n - 1)); j = int(np.clip(np.rint((p[1] - org[1] + 64.0) / cell), 0, n - 1))
        e = self.acc.setdefault((tb, j, i), [0.0, 0.0, 0.0]); e[0] += dv; e[1] += d[0] * dv; e[2] += d[1] * dv
        if e[0] >= DH_MIN * cell * cell: self._apply(tb, H, j, i, e, cell)

    def _apply(self, tb, H, j, i, e, cell):
        w = self.w; n = H.shape[0]; dh = e[0] / (cell * cell)
        dx, dy = e[1], e[2]; s = abs(dx) + abs(dy)
        di, dj = (int(np.sign(dx)), 0) if abs(dx) >= abs(dy) else (0, int(np.sign(dy)))
        if s == 0: di, dj = 1, 0
        j2, i2 = min(max(j + dj, 0), n - 1), min(max(i + di, 0), n - 1)
        if (j2, i2) == (j, i): return
        j0, j1 = min(j, j2), max(j, j2); i0, i1 = min(i, i2), max(i, i2)
        req = np.asarray(w.core.spec(tb)['p'][2:2 + n * n], np.float32).reshape(n, n)          # 요청 높이(몸체 표)에서 고친다(H는 Jolt 양자화를 읽은 값이라 부피가 어긋난다)
        blk = req[j0:j1 + 1, i0:i1 + 1].copy()
        blk[j - j0, i - i0] -= np.float32(dh); blk[j2 - j0, i2 - i0] += np.float32(dh)
        w.edit_terrain(tb, j0, i0, blk); self.dug += e[0]; e[0] = e[1] = e[2] = 0.0

    def state(self): return dict(acc={k: list(v) for k, v in self.acc.items()}, dug=self.dug)
    def load(self, st):
        st = st or {}; self.acc = {tuple(k): list(v) for k, v in st.get('acc', {}).items()}; self.dug = st.get('dug', 0.0)
