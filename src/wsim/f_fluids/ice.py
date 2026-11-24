"""언 못의 판(A91): 지표수 칸의 얼음(A90 배열)이 D_MIN보다 두꺼우면 상세 창 지형 높이장(Jolt)을 얼음 윗면(바닥 + 물 + 얼음 두께)까지 올린다.
물체가 얼음 위에 얹히고, 몸통이 지형 높이장을 따르므로(A77) 개체가 얼음 위를 걷는다. 물 바닥·흙·식물이 쓰는 Python 높이(World.H)는 그대로다.
깨짐: 칸에 실린 하중(땅–물체 접촉 수직 힘을 TAU로 평균한 것 + 그 칸에 선 개체 몸과 쥔 것의 무게)이 떠 있는 얼음판의 견딤 P = A_G · d²(Gold 1971,
A_G = 7 kg/cm² → 6.87e5 N/m², 깨지는 쪽)을 넘으면 그 칸이 깨진다(높이장을 되돌린다: 올라선 것이 물에 빠진다). 깨진 칸은 깨질 때보다 D_MIN 더 얼면 다시 굳는다.
shortcut: 얼음판에 얼음 마찰(0.05)이 없다(높이장 한 재료 = 흙 마찰). 1 m 칸 판의 굽힘·이웃 칸 하중 나눔이 없다(칸마다 Gold 식).
얼음 밑에 물체가 있는 칸은 올리지 않는다(얼음 속에 갇힌 물체 = 그 칸은 충돌 없음). 렌더 지형 삼각형은 바닥 그대로이고 얼음은 따로 그린다(ice 메시).
곁 창·보관 청크의 얼음은 판이 없다. 깨진 얼음이 조각 물체가 되지 않는다."""
import numpy as np

D_MIN = 5e-3            # 판이 되는 얼음 두께(m)
A_GOLD = 6.87e5         # N/m²: P = A_GOLD · d²
TAU = 0.2               # s: 접촉 힘 평균 시간. 떠 있는 판–물 진동 주기(5 cm 판 약 1.2 s, 특성 길이 약 1.8 m)보다 훨씬 짧은 충격은 판이 받아 낸다
                        # (돌을 2 cm 위에서 떨어뜨린 순간 힘 7.3 kN이 5 cm 판을 깼다). shortcut: 판 동역학 대신 지수 평균, 던진 무거운 돌의 깨기는 재 보지 않았다
DZ = 2e-3               # 얼음 윗면이 이만큼 바뀌면 높이장을 고친다
RHO_I = 917.0


class IceSheet:
    def __init__(self, world):
        self.w = world; self.body = None; self.over = None       # 올린 높이(표본 격자, 요청 높이에 더한 몫)
        self.broken = {}                                          # (j, i) → 깨질 때 두께
        self.breaks = []                                          # (틱, j, i, 하중 N, 견딤 N) 진단
        self.F = {}                                               # (j, i) → 평균 접촉 힘(N)

    def thickness(self):
        s = self.w.water.surf; return s.ice / (RHO_I * s.cell ** 2)

    def _reset_if_moved(self):
        w = self.w; n = w.H.shape[0]
        if self.body != w.terrain_body or self.over is None or self.over.shape != (n, n):
            self.body = w.terrain_body; self.over = np.zeros((n, n), np.float32); self.broken = {}

    def update(self, force=False):
        """얼음 배열에서 올릴 높이를 다시 정하고, 바뀐 몫이 DZ를 넘거나 판이 생기고 없어지면 높이장을 고친다."""
        w = self.w; s = w.water.surf
        if s.ice_kg <= 0 and (self.over is None or not self.over.any()): return False
        self._reset_if_moved()
        d = self.thickness()
        for (j, i), d0 in list(self.broken.items()):
            if d[j, i] >= d0 + D_MIN or d[j, i] < D_MIN: self.broken.pop((j, i))
        ok = d >= D_MIN
        for j, i in self.broken: ok[j, i] = False
        top = s.z + s.h + d
        J, I = np.nonzero(ok)
        if len(J): ok[J, I] = ~self._has_body_under(J, I, top[J, I], s)
        n = self.over.shape[0]; want = np.full((n, n), -np.inf, np.float32); J, I = np.nonzero(ok); Jh, Ih = np.nonzero((d >= D_MIN) & ~ok)
        for dj in range(3):
            for di in range(3): np.maximum.at(want, (2 * J + dj, 2 * I + di), top[J, I].astype(np.float32))
        for dj in range(3):
            for di in range(3): want[2 * Jh + dj, 2 * Ih + di] = -np.inf     # 깨진 칸(·물체가 갇힌 칸)은 둘레 표본까지 내린다: 이웃 판 가장자리가 구멍 쪽으로 기운다
        over = np.where(np.isfinite(want), np.maximum(want - w.H, 0.0), 0.0).astype(np.float32)
        delta = over - self.over
        if not force and np.abs(delta).max(initial=0) <= DZ and ((over > 0) == (self.over > 0)).all(): return False
        Jc, Ic = np.nonzero(delta != 0)
        if not len(Jc): return False
        j0, j1, i0, i1 = Jc.min(), Jc.max() + 1, Ic.min(), Ic.max() + 1
        req = np.asarray(w.core.spec(self.body)['p'][2:2 + n * n], np.float32).reshape(n, n)
        w.core.set_terrain(int(self.body), int(j0), int(i0), np.ascontiguousarray(req[j0:j1, i0:i1] + delta[j0:j1, i0:i1]))
        self.over[j0:j1, i0:i1] = over[j0:j1, i0:i1]
        return True

    def _has_body_under(self, J, I, top, s):
        """칸 (J, I) 안에 원점이 얼음 윗면보다 낮은 움직이는 물체가 있는가(얼음 속에 갇힌 것)."""
        w = self.w; out = np.zeros(len(J), bool)
        ids = np.array([o['body'] for o in w.objects.values() if o['body'] is not None and not o.get('static')], np.uint32)
        if not len(ids): return out
        X = w.core.poses64(ids)[:, :3]; jj, ii = s.ij(X[:, 0], X[:, 1]); top = s.z + s.h + self.thickness()
        under = {(int(a), int(b)) for a, b in zip(jj[X[:, 2] < top[jj, ii]], ii[X[:, 2] < top[jj, ii]])}
        for k, (j, i) in enumerate(zip(J, I)): out[k] = (int(j), int(i)) in under
        return out

    def consume(self, P, dt):
        """제어 틱마다(판이 있을 때만): 칸 하중이 견딤을 넘으면 깨뜨린다."""
        if self.over is None or not self.over.any(): return
        from ..w_world.clock import PERIODS
        w = self.w; s = w.water.surf; d = self.thickness(); T = PERIODS['control'] * dt; now = {}
        if len(P):
            a = P[:, 0].astype(np.int64); b = P[:, 1].astype(np.int64); tb = int(self.body)
            m = (a == tb) ^ (b == tb)
            if m.any():
                jj, ii = s.ij(P[m, 5], P[m, 6])
                for j, i, J_ in zip(jj, ii, P[m, 2]): now[(int(j), int(i))] = now.get((int(j), int(i)), 0.0) + float(J_) / T   # 이 제어 틱 평균 힘
        k = T / TAU
        for c in set(self.F) | set(now): self.F[c] = self.F.get(c, 0.0) + (now.get(c, 0.0) - self.F.get(c, 0.0)) * k
        self.F = {c: f for c, f in self.F.items() if f > 1e-3}; load = dict(self.F)
        if w.agents:
            from ..i_interface import body_spec as bs
            body = bs.TORSO['mass'] + 2 * (bs.UPPER['mass'] + bs.FORE['mass'] + bs.HAND['mass'])
            X = w.core.poses64(np.array([a['torso'] for a in w.agents], np.uint32))
            for k, x in enumerate(X):
                m_ = body
                for h in (0, 1):
                    g = int(w.core.gripped(k, h))
                    if g >= 0: m_ += w.core.spec(g)['mass']
                j, i = s.ij(x[0], x[1]); load[(int(j), int(i))] = load.get((int(j), int(i)), 0.0) + m_ * 9.81
        hit = False
        for (j, i), F in load.items():
            if (j, i) in self.broken or d[j, i] < D_MIN or not self.over[2 * j + 1, 2 * i + 1] > 0: continue
            cap = A_GOLD * d[j, i] ** 2
            if F > cap: self.broken[(j, i)] = float(d[j, i]); self.breaks.append((w.clock.tick, j, i, F, cap)); hit = True
        if hit: self.update(force=True)

    def ground_H(self, H):
        """Jolt에서 다시 읽은 높이(파기 뒤 edit_terrain)에서 올린 몫을 뺀다(물 바닥·흙은 땅 높이)."""
        return H - self.over if self.over is not None and self.over.shape == H.shape else H

    def mesh(self, force=False):
        """언 칸(두께 1 mm 넘게)의 얼음 윗면(세계 좌표 삼각형, 칸마다 평평한 네모). 앞에 보낸 것과 윗면이 DZ 넘게 다른 칸이 없으면 None."""
        s = self.w.water.surf; cs = self.w.water.containers
        if not force and s.ice_kg <= 0 and getattr(self, '_shown', None) is None and not any(c.get('ice', 0.0) > 0 for c in cs.c.values()): return None   # 얼음이 없으면 배열을 만들지 않는다(40 ms마다 불린다)
        d = self.thickness(); show = np.where(d > 1e-3, s.z + s.h + d, np.nan)
        cm = cs.mesh(ice=True); old = getattr(self, '_shown', None); ocm = getattr(self, '_cm', np.zeros((0, 9), np.float32))
        same_c = cm.shape == ocm.shape and (not len(cm) or np.abs(cm - ocm).max() <= DZ)
        if not force and same_c and old is not None and old.shape == show.shape and (np.isnan(old) == np.isnan(show)).all() and np.nan_to_num(np.abs(show - old)).max(initial=0) <= DZ: return None
        if not force and same_c and old is None and np.isnan(show).all(): return None
        self._shown = show if not np.isnan(show).all() else None; self._cm = cm; J, I = np.nonzero(~np.isnan(show))
        if not len(J): return cm
        c = s.cell; x0 = s.o[0] + I * c; y0 = s.o[1] + J * c; z = s.z[J, I] + s.h[J, I] + d[J, I] + 1e-3   # 1 mm 위(올린 높이장과 겹쳐 깜박이지 않게)
        a = np.stack([x0, y0, z], 1); b = np.stack([x0 + c, y0, z], 1); dd = np.stack([x0, y0 + c, z], 1); e = np.stack([x0 + c, y0 + c, z], 1)
        return np.concatenate([np.concatenate([a, b, e], 1), np.concatenate([a, e, dd], 1), cm]).astype(np.float32)

    def state(self): return dict(body=self.body, over=None if self.over is None else self.over.copy(), broken=dict(self.broken), breaks=list(self.breaks), F=dict(self.F))

    def load(self, st):
        st = st or {}; self.body = st.get('body'); o = st.get('over'); self.over = None if o is None else o.copy()
        self.broken = {tuple(k): v for k, v in st.get('broken', {}).items()}; self.breaks = list(st.get('breaks', [])); self.F = dict(st.get('F', {}))
