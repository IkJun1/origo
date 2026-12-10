"""S04 마모(갈기, 위임 결정 A88): Archard 꼴을 마찰 일로 쓴다. 두 물체가 문질러지는 제어 틱의 마찰 일 W(코어 쌍 요약)에서
물체 X가 잃는 부피 = wear_X × abrasive_Y × W(물성: wear m³/J, 상대의 abrasive 무차원). 같은 접촉 법선 쪽으로 모인 부피가 0.5 mm³를 넘으면
X의 볼록 형상을 그 법선에 수직인 평면으로 잘라(겉이 평평해진다: 간 면) 모인 부피만큼 덜어 내고 분진으로 보낸다(형상 revision +1, 장부 A).
법선이 30° 넘게 바뀌면 새 면으로 모은다(돌려 가며 갈면 날·모서리가 생긴다). 모델은 재료 이름으로 갈리지 않는다(물성이 있으면 닳는다).
shortcut: 간 면의 거칠기·윤기는 없다. 한 번에 한 평면이라 둥근 면은 여러 평면으로 갈린다. 물·모래를 끼운 갈기(습식)는 abrasive 값 하나로 대신한다."""
import numpy as np
from ..m_matter import materials
from ..m_matter.geometry import cut_convex, mesh_mass_props

V_MIN = 5e-10          # 0.5 mm³: 이보다 적게 모이면 형상을 바꾸지 않는다(시력 1분각 0.6 mm보다 얇은 층)
DV_TICK = 2e-14        # 제어 틱 하나에 이보다 적게 닳는 접촉(2e-5 mm³, 구르거나 가볍게 스치는 돌)은 세지 않는다. shortcut: 그런 접촉이 0.5 mm³를 모으려면 7시간 넘게 쉬지 않고 스쳐야 한다. 사암 갈기는 약 4e-13, 화강암 갈기는 약 4e-14다
COS_NEW = np.cos(np.radians(30.0))


class Wear:
    def __init__(self, world):
        self.w = world; self.vol = np.zeros(0); self.nrm = np.zeros((0, 3)); self.has = np.zeros(0, bool)   # 물체 번호별 모인 부피, 지금 면 법선(물체 좌표)
        self.removed = {}                              # 물체 → 덜어 낸 부피 합(진단)

    @property
    def acc(self):
        """물체 → [법선, 모인 부피](시험·진단용 보기)."""
        return {int(o): [self.nrm[o].copy(), float(self.vol[o])] for o in np.nonzero(self.has)[0]}

    def _grow(self, n):
        if n > len(self.vol):
            k = max(n, 2 * len(self.vol), 64); self.vol = np.concatenate([self.vol, np.zeros(k - len(self.vol))])
            self.nrm = np.concatenate([self.nrm, np.zeros((k - len(self.nrm), 3))]); self.has = np.concatenate([self.has, np.zeros(k - len(self.has), bool)])

    def consume(self, P, dt):
        """쌍 요약 전부를 배열로: 몸체 칸별 마모 값(world.slot_wear·slot_abr)으로 양쪽 부피를 한 번에 셈하고, 물체마다 한 번 모은다
        (법선은 부피 무게 평균). 행·물체마다 Python으로 돌면 P03(구르는 돌 약 280개)에서 제어 틱 형상 사건 시간이 두 배가 됐다."""
        w = self.w
        if not len(P): return
        a = P[:, 0].astype(np.int64) & 0x7FFFFF; b = P[:, 1].astype(np.int64) & 0x7FFFFF; W = np.maximum(P[:, 3], 0.0)
        oa, ob = w.slot_obj[a], w.slot_obj[b]; ok = (oa >= 0) & (ob >= 0) & (W > 0)
        dva = np.where(ok, w.slot_wear[a] * w.slot_abr[b] * W, 0.0); dvb = np.where(ok, w.slot_wear[b] * w.slot_abr[a] * W, 0.0)
        if max(dva.max(), dvb.max()) < DV_TICK: return
        n = P[:, 8:11] / (np.linalg.norm(P[:, 8:11], axis=1, keepdims=True) + 1e-300)
        objs = np.concatenate([oa, ob]); dv = np.concatenate([dva, dvb]); nn = np.concatenate([n, -n]) * dv[:, None]   # a는 +n 쪽, b는 −n 쪽이 닳는다
        keep = dv >= DV_TICK
        if not keep.any(): return
        objs, dv, nn = objs[keep], dv[keep], nn[keep]
        u, inv = np.unique(objs, return_inverse=True); V = np.zeros(len(u)); N = np.zeros((len(u), 3))
        np.add.at(V, inv, dv); np.add.at(N, inv, nn)
        from ..o_optics.scene import quat_mat
        bodies = np.array([w.objects[int(o)]['body'] for o in u], np.uint32); R = quat_mat(w.core.poses64(bodies)[:, 3:7])
        Nb = np.einsum('kji,kj->ki', R, N); Nb /= np.linalg.norm(Nb, axis=1, keepdims=True) + 1e-300          # 물체 좌표 법선
        self._grow(int(u.max()) + 1)
        fresh = ~self.has[u]; self.nrm[u[fresh]] = Nb[fresh]; self.has[u] = True
        turn = (np.einsum('ki,ki->k', self.nrm[u], Nb) < COS_NEW) & ~fresh                                    # 면이 바뀐 물체
        for k in np.nonzero(turn)[0]:                                                                           # 앞 면을 덜어 내고 새 면으로(남은 몫은 잇는다)
            o = int(u[k])
            if self.vol[o] >= V_MIN: self._apply(o)
            self.nrm[o] = Nb[k]
        self.vol[u] += V
        for o in u[self.vol[u] >= V_MIN].tolist(): self._apply(int(o))

    def _apply(self, o):
        """물체 좌표 법선 쪽 겉에서 모인 부피만큼을 평면 하나로 덜어 낸다(이분법: 잘린 쪽 부피 = 모인 부피)."""
        w = self.w; g = w.geom.get(o)
        if 'V' not in g: return                                                  # 부품 형상은 닳지 않는다(shortcut)
        V, F = g['V'], g['F']; n = self.nrm[o] / np.linalg.norm(self.nrm[o]); target = float(self.vol[o])
        vol0 = mesh_mass_props(V, F, 1.0)[0]; top = float((V @ n).max()); lo, hi = top - np.ptp(V @ n), top
        if target >= 0.5 * vol0: return
        for _ in range(40):
            mid = 0.5 * (lo + hi); V2, F2 = cut_convex(V, F, n, mid)
            cut = vol0 - mesh_mass_props(V2, F2, 1.0)[0]
            if cut > target: lo = mid
            else: hi = mid
        V2, F2 = cut_convex(V, F, n, hi)
        if len(V2) < 4 or vol0 - mesh_mass_props(V2, F2, 1.0)[0] <= 0.25 * target: return   # 아직 못 짚는 얇은 층: 더 모은다
        mat = w.objects[o]['material']; b = w.objects[o]['body']
        w.geom.edit(o, V2, F2, w.core, w.ledger, b, w.dust(mat)) if not w.objects[o].get('static') else self._edit_static(o, V2, F2, mat)
        cut = vol0 - mesh_mass_props(V2, F2, 1.0)[0]
        w.changed.add(b); self.removed[o] = self.removed.get(o, 0.0) + cut; self.vol[o] = max(self.vol[o] - cut, 0.0)   # 형상이 덜 덜어 낸 몫은 다음에(아주 얇은 층은 평면 자르기가 못 짚는다)

    def _edit_static(self, o, V2, F2, mat):
        """정적 물체(갈판): 형상과 질량(장부 → 분진)만 바꾼다."""
        w = self.w; g = w.geom.get(o); rho = materials.get(mat)['density']; m_new = mesh_mass_props(V2, F2, rho)[0]
        w.ledger.transfer(('object', o), w.dust(mat), max(w.ledger[('object', o)] - m_new, 0.0))
        g.update(V=np.asarray(V2, float), F=np.asarray(F2, np.int64), rev=g['rev'] + 1); g.pop('E', None)
        w.core.set_shape(w.objects[o]['body'], np.concatenate([[w.hull_radius], np.asarray(V2, np.float32).ravel()]).astype(np.float32), 0.0, np.zeros(9, np.float32))

    def state(self): return dict(vol=self.vol.copy(), nrm=self.nrm.copy(), has=self.has.copy(), removed=dict(self.removed))
    def load(self, st):
        st = st or {}
        if 'vol' in st: self.vol, self.nrm, self.has = st['vol'].copy(), st['nrm'].copy(), st['has'].copy()
        self.removed = dict(st.get('removed', {}))
