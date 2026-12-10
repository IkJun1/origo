"""개체 식물(G02 단순화, 위임 결정 A71): 씨앗 → 싹 → 자람 → 꽃 → 여묾. 한 시간마다(상세에서도 빨리감기에서도 같은 함수).
- 씨앗은 실제 물체다. 땅(지형)에 닿아 잠든 씨앗이 물을 먹는다(불음): 그 칸에 고인 물이 있으면 1초마다(물 준 직후 몇 분), 흙이 젖어 있으면(β ≥ beta_germ) 한 시간마다.
  제 질량의 imbibe배를 먹으면 수열 시간(°C·일)을 모아 싹이 튼다. 흙이 마르면(β < beta_dry) 먹은 물이 공기로 날아간다. 씨앗 질량과 물은 식물의 아래 몫(뿌리·저장)으로 간다.
  흙 버킷 칸(1 m², 0.5 m)은 씨앗 하나 둘레의 젖음을 보지 못해서(그릇 하나 3 L는 칸 수분을 0.6%p 올린다) 씨앗이 물을 직접 먹게 했다.
- 자람: 빛 이용 효율. 받은 광합성 유효 복사(PAR = 0.5 × 일사) × 잎 차폐율(1 − e^(−k·LAI)) × RUE × 온도 함수(베타) × 물 비율 × 질소 비율.
  빛: 줄기 끝에서 해 쪽으로 광선(Jolt)을 쏘아 막히면 직달이 없다(산란만). 물: 증산(생장 / WUE) + 합성 물 + 조직 물을 그 칸 흙에서(위조점 위만).
  탄소: 대기(바깥 계정)에서. 질소: 그 칸 흙의 질소 재고에서.
- 몸: 줄기는 정적 볼록 물체(지면에서 높이 h, 생체량의 함수). 다 여물면 씨앗을 줄기 끝에 상한 있는 고정 구속(꼭지, 끊는 힘 detach_F)으로 단다.
  씨앗 수 = 열매 몫 / 씨앗 하나 질량(유한). 씨앗을 쥐고 당기면 꼭지가 끊어진다(거둠). 거둔 씨앗은 다시 심을 수 있는 같은 재료다.
- 물질은 장부 이체로만 움직인다: CO2 + H2O → CH2O + O2(질량 44 + 18 = 30 + 32)라 마른 물질 1 kg에 대기 0.4 kg, 물 0.6 kg.
모델은 재료 이름으로 갈리지 않는다: 물성 'plant'가 있는 재료의 물체는 씨앗이다.
shortcut: 잎은 그리지도 부딪치지도 않는다(줄기 크기가 생체량을 보인다). 이웃 식물끼리 그늘·뿌리 다툼이 없다. 밤 호흡·잎 노화·죽은 몸의 분해(양분 되돌림)가 없다.
씨앗은 흙에 묻히지 않는다(땅 위에서 튼다). 콩과의 질소 고정이 없다. 6단계의 먼 지역 집계 식생은 따로다."""
import numpy as np
from ..m_matter import materials
from ..k_mech import agents as ka

H = 3600.0


def beta_T(T, p):
    """온도 함수(베타형, 0~1): T_base 밑·T_max 위 0, T_opt에서 1."""
    lo, op, hi = p['T_base'], p['T_opt'], p['T_max']
    if T <= lo or T >= hi: return 0.0
    a = (hi - op) / (op - lo)
    return float(((T - lo) / (op - lo)) * ((hi - T) / (hi - op)) ** a)


def seed_points(half):
    """씨앗 꼴(타원체를 꼭짓점 26개로)."""
    P = []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for k in (-1, 0, 1):
                if i or j or k: v = np.array([i, j, k], float); P.append(v / np.linalg.norm(v))
    return np.array(P) * np.asarray(half, float)


def stem_points(w, h):
    return np.array([[sx * w, sy * w, z] for sx in (-1, 1) for sy in (-1, 1) for z in (0.0, h)], float)


class Plants:
    def __init__(self, world):
        self.w = world; self.p = {}; self.germ = {}; self.n = 0; self.nbind = 0
        self._scanned = 0; self._seed_objs = []          # 씨앗 재료 물체(번호 순, 새 물체만 훑는다. 저장하지 않는다: 다시 훑으면 같다)

    def seed_objects(self):
        w = self.w
        if self._scanned != len(w.objects):
            self._seed_objs += [o for o in range(self._scanned, len(w.objects)) if o in w.objects and 'plant' in materials.get(w.objects[o]['material'])]
            self._scanned = len(w.objects)
        return self._seed_objs

    def soak(self, o, kg_avail, src):
        """씨앗 o가 src 계정에서 물을 먹는다(먹을 몫까지). 먹은 양."""
        w = self.w; sp = materials.get(w.objects[o]['material'])['plant']; acc = ('water', o)
        if acc not in w.ledger.index: w.ledger.open(acc)
        room = sp['imbibe'] * w.ledger[('object', o)] - w.ledger[acc]; got = float(min(max(room, 0.0), kg_avail))
        if got > 0: w.ledger.transfer(src, acc, got)
        return got

    def wet_tick(self):
        """1초마다(Water.tick): 고인 물 칸 위의 땅 씨앗이 물을 먹는다. 씨앗이 없거나 고인 물이 없으면 바로 돌아간다."""
        if not self.seed_objects() or self.w.water.surf.box is None: return
        s = self.w.water.surf
        for o, c in self._seeds_on_soil():
            if not self.w.in_window(c): continue                                  # 보관 청크의 씨앗은 한 시간 흙에서만 먹는다
            j, i = s.ij(c[0], c[1]); kg = s.h[j, i] * s.cell ** 2 * 1000.0
            if kg > 0:
                got = self.soak(o, kg, s.ACCOUNT)
                if got: s.h[j, i] -= got / (s.cell ** 2 * 1000.0); s.reset_box() if s.h[j, i] <= 0 else None

    def species(self, r): return materials.get(r['species'])['plant']

    # ---- 한 시간 ----
    def hourly(self, tick, wx):
        """틱 tick에서 끝난 한 시간(wx: Sky.hour). 물체 번호·식물 번호 순서라 방문 순서와 무관하다."""
        self._germinate(wx)
        for pid in sorted(self.p): self._grow(pid, wx)

    def _seeds_on_soil(self):
        w = self.w; out = []
        for o in self.seed_objects():
            r = w.objects[o]
            if r.get('static') or (r['body'] is None and o not in w.frozen): continue
            if r['body'] is not None and (w.core.is_active(r['body']) or any(int(w.core.gripped(k, h)) == r['body'] for k in range(len(w.agents)) for h in (0, 1))): continue
            V, _ = w.mesh_world(o); lo = V[np.argmin(V[:, 2])]
            from ..w_world import terrain
            g = self._ground(lo[0], lo[1])
            if g is not None and lo[2] - g < 0.003: out.append((o, V.mean(0)))   # 지형에 닿았다(흙 위)
        return out

    def _ground(self, x, y):
        """(x, y)의 지형 높이: 상세 창이면 그 높이장, 보관 청크면 그때의 높이장(A83), 아니면 None."""
        w = self.w
        if w.in_window((x, y)): return w.ground(x, y)
        from ..w_world import terrain
        for d in w.dormant.values():
            if w.in_window((x, y), d['origin']): return terrain.height_at(d['H'], x - d['origin'][0], y - d['origin'][1])
        return None

    def _germinate(self, wx):
        w = self.w; on = self._seeds_on_soil(); live = {o for o, _ in on}
        for o in list(self.germ):
            if o not in live: del self.germ[o]                               # 들리거나 굴러간 씨앗은 처음부터
        for o, c in on:
            sp = materials.get(w.objects[o]['material'])['plant']; acc = ('water', o)
            wat = w.soil_at(c[0], c[1])
            if wat is None: continue
            soil = wat.soil; j, i = soil.surf.ij(c[0], c[1]); beta = (soil.S[j, i] / soil.depth - soil.wp) / (soil.fc - soil.wp)
            if beta >= sp['beta_germ']:                                       # 젖은 흙에서 먹는다(흙 버킷에서)
                room = sp['imbibe'] * w.ledger[('object', o)] - (w.ledger[acc] if acc in w.ledger.index else 0.0)
                got = soil.take(c[0], c[1], max(room, 0.0), self._open(acc)) if room > 0 else 0.0
            elif beta < sp['beta_dry'] and acc in w.ledger.index and w.ledger[acc] > 0:   # 마른 흙: 먹은 물이 날아간다(한 시간에 다)
                self._transpire(dict(x=c[0], y=c[1], z0=c[2], h=0.0), w.ledger[acc], acc); self.germ.pop(o, None); continue
            wet = acc in w.ledger.index and w.ledger[acc] >= sp['imbibe'] * w.ledger[('object', o)] * (1 - 1e-9)
            if not wet: continue
            self.germ[o] = self.germ.get(o, 0.0) + max(0.0, wx['T'] - 273.15 - sp['T_base']) / 24.0
            if self.germ[o] >= sp['tt_germ']: self._sprout(o, c)

    def _open(self, acc):
        if acc not in self.w.ledger.index: self.w.ledger.open(acc)
        return acc

    def _sprout(self, o, c):
        w = self.w; pid = self.n; self.n += 1; del self.germ[o]
        from ..w_world import terrain
        below = ('plant', pid, 'below'); fruit = ('plant', pid, 'fruit'); w.ledger.open(below); w.ledger.open(fruit)
        sp_name = w.objects[o]['material']
        if ('water', o) in w.ledger.index: w.ledger.transfer(('water', o), below, w.ledger[('water', o)])
        w.remove_object(o, below)
        self.p[pid] = dict(species=sp_name, x=float(c[0]), y=float(c[1]), z0=self._ground(c[0], c[1]), stage='seedling', tt=0.0,
                           stem=None, h=0.0, seeds=[], binds=[], gain=0.0, light=0.0, water_need=0.0, water_got=0.0)

    def shoot(self, r): return 0.0 if r['stem'] is None else self.w.ledger[('object', r['stem'])]

    def dry_mass(self, pid):
        """식물 전체 질량(줄기 + 아래 + 열매, 조직 물 포함, 단 씨앗 물체는 뺀다)."""
        r = self.p[pid]; L = self.w.ledger; m = L[('plant', pid, 'below')] + L[('plant', pid, 'fruit')]
        if r['stem'] is not None: m += L[('object', r['stem'])] + L[('water', r['stem'])]
        return m

    def _grow(self, pid, wx):
        w = self.w; r = self.p[pid]; sp = self.species(r); L = w.ledger; T = wx['T'] - 273.15
        if r['stage'] == 'mature': return
        r['tt'] += max(0.0, T - sp['T_base']) / 24.0
        if r['stage'] == 'seedling':
            if r['tt'] < sp['tt_emerge']: return
            self._emerge(pid); r['stage'] = 'veg'
        if r['stage'] == 'veg' and r['tt'] >= sp['tt_flower']: r['stage'] = 'repro'
        if r['tt'] >= sp['tt_mature']:
            if r['stem'] is not None and w.objects[r['stem']]['body'] is None: return   # 줄기가 얼어 있다(보관 청크): 상세가 되면 여문다(A83)
            self._ripen(pid); r['stage'] = 'mature'; return
        # 빛: 줄기 끝에서 해 쪽 광선
        s = wx['sun']; top = np.array([r['x'], r['y'], r['z0'] + r['h'] + 0.01])
        direct = 0.0
        if s['elev'] > 0 and s['dni'] > 0:
            frac, _ = w.core.cast_rays(top[None], (top + 50.0 * np.asarray(s['dir']))[None], np.array(self._bodies(r), np.uint32))
            if frac[0] >= 1.0: direct = s['dni'] * np.sin(s['elev'])
        par = 0.5 * (direct + s['dhi'])                                          # W/m² 수평면
        la = sp['sla'] * sp['f_leaf'] * self.shoot(r); f_int = 1 - np.exp(-sp['k_ext'] * la / sp['a_max'])
        pot = sp['rue'] * par * sp['a_max'] * f_int * H / 1e6 * beta_T(T, sp)      # kg 마른 물질(CH2O) / 시간
        r['light'] += par * H
        if pot <= 0: return
        wat = w.soil_at(r['x'], r['y'])
        if wat is None: return
        soil = wat.soil; j, i = soil.surf.ij(r['x'], r['y'])
        nN = sp['n_frac']; pot = min(pot, soil.N[j, i] / nN) if nN > 0 else pot      # 질소가 모자라면 그만큼
        a_s = sp['a_shoot'] if r['stage'] == 'veg' else (1 - sp['a_fruit']) * sp['a_shoot']
        a_f = 0.0 if r['stage'] == 'veg' else sp['a_fruit']
        per = 1.0 / sp['wue'] + 0.6 + sp['wf_shoot'] * a_s                       # 마른 물질 1 kg에 드는 물(증산 + 합성 + 조직)
        xy = ('plant', pid, 'xylem')
        if xy not in L.index: L.open(xy)
        got = soil.take(r['x'], r['y'], pot * per, xy); g = got / per             # 실제 생장(물이 정함)
        r['water_need'] += pot * per; r['water_got'] += got
        if g <= 0: return
        tr = g / sp['wue']; self._transpire(r, tr, xy)                          # 증산 → 공기 증기
        if r['stem'] is not None: L.transfer(xy, ('water', r['stem']), g * sp['wf_shoot'] * a_s)
        if nN > 0: soil.take_N(r['x'], r['y'], g * nN, ('plant', pid, 'below'))
        L.transfer(('external', 'atmosphere'), ('plant', pid, 'below'), 0.4 * g); L.transfer(xy, ('plant', pid, 'below'), L[xy])   # 합성 물(나머지 전부)
        dm = g * (1 + nN); r['gain'] += dm
        if r['stem'] is not None: L.transfer(('plant', pid, 'below'), ('object', r['stem']), a_s * dm)
        if a_f: L.transfer(('plant', pid, 'below'), ('plant', pid, 'fruit'), a_f * dm)
        self._resize(pid)

    def _bodies(self, r):
        w = self.w; ids = [w.objects[o]['body'] for o in [r['stem'], *r['seeds']] if o is not None and w.objects[o]['body'] is not None]
        return ids

    def _transpire(self, r, kg, src):
        w = self.w; air = w.air
        if not w.in_window((r['x'], r['y'])): w.ledger.transfer(src, ('external', 'atmosphere'), kg); return   # 창 밖(보관 청크): 바깥 대기로
        acc = air.account('vapor'); w.ledger.transfer(src, acc, kg)
        p = np.array([r['x'], r['y'], r['z0'] + max(r['h'], 0.05)])
        ix = np.clip(np.floor((p - air.o) / air.cell).astype(int), 0, np.array(air.shape) - 1); air.f['vapor'][tuple(ix)] += kg

    # ---- 몸 ----
    def height(self, sp, shoot): return 0.03 + sp['h_max'] * (1 - np.exp(-shoot / sp['shoot_h']))

    def _emerge(self, pid):
        """싹: 아래 몫의 절반으로 줄기 물체를 만든다(정적 볼록, 지면 원점)."""
        w = self.w; r = self.p[pid]; sp = self.species(r); m0 = 0.5 * w.ledger[('plant', pid, 'below')]
        h = self.height(sp, m0)
        o = w.add_object(sp['stem_material'], 'hull', stem_points(sp['stem_w'], h), [r['x'], r['y'], r['z0']], static=True, fund_from=('plant', pid, 'below'), mass=m0)
        w.ledger.open(('water', o)); r['stem'] = o; r['h'] = h
        if not w.in_any_window((r['x'], r['y'])): w.freeze_object(o)      # 창 밖(보관 청크)에서 돋았다: 줄기는 얼린 기록으로(A83)

    def _resize(self, pid):
        """줄기 높이가 5 mm 넘게 바뀌면 형상을 바꾼다(revision +1, 질량은 장부가 따로 든다)."""
        w = self.w; r = self.p[pid]; sp = self.species(r); h = self.height(sp, self.shoot(r))
        if h - r['h'] < 0.005: return
        o = r['stem']; b = w.objects[o]['body']; P = stem_points(sp['stem_w'], h)
        if b is None: return                                                     # 얼린 줄기: 형상은 되살릴 때(높이는 기록에 남는다)
        from ..m_matter.geometry import hull_mesh
        hm = hull_mesh(P); g = w.geom.get(o); g.update(V=np.asarray(hm.vertices, float), F=np.asarray(hm.faces, np.int64), rev=g['rev'] + 1); g.pop('E', None)
        w.core.set_shape(b, np.concatenate([[w.hull_radius], np.asarray(hm.vertices, np.float32).ravel()]).astype(np.float32), 0.0, np.zeros(9, np.float32))
        w.changed.add(b); r['h'] = h

    def _ripen(self, pid):
        """여묾: 열매 몫을 씨앗 물체로 나눠 줄기 끝 둘레에 꼭지(상한 있는 고정 구속)로 단다. 남는 몫은 열매 계정에 남는다."""
        w = self.w; r = self.p[pid]; sp = self.species(r); L = w.ledger; fruit = ('plant', pid, 'fruit')
        if r['stem'] is None: return
        half = np.asarray(materials.get(r['species'])['plant']['seed_half'], float); P = seed_points(half)
        from ..m_matter.geometry import hull_mesh, mesh_mass_props
        hm = hull_mesh(P); m1 = mesh_mass_props(hm.vertices, hm.faces, materials.get(r['species'])['density'])[0]
        n = int(min(L[fruit] // m1, sp['max_seeds']))
        sb = w.objects[r['stem']]['body']; ring = 6; rad = sp['stem_w'] + half[0] + 0.002; dz = 2 * half[2] + 0.002
        for k in range(n):
            lv, a = divmod(k, ring); z = r['z0'] + r['h'] - half[2] - 0.004 - lv * dz
            if z - half[2] < r['z0'] + 0.05: break
            th = 2 * np.pi * (a + 0.5 * (lv % 2)) / ring; q = ka.yawq(th)
            pos = np.array([r['x'] + rad * np.cos(th), r['y'] + rad * np.sin(th), z])
            o = w.add_object(r['species'], 'hull', P, pos, q=q, fund_from=fruit)
            self.nbind += 1; g = 2_000_000 + self.nbind
            h_ = w.core.bind(w.objects[o]['body'], sb, pos, sp['detach_F'], sp['detach_F'] * 0.01, g)
            r['seeds'].append(o); r['binds'].append(h_)

    def thawed(self):
        """상세 창이 보관 청크로 돌아와 줄기가 되살아났다(A83): 기다리던 여묾을 지금 한다(한 시간 과정을 그때 했어야 할 몫)."""
        for pid in sorted(self.p):
            r = self.p[pid]; sp = self.species(r)
            if r['stage'] != 'mature' and r['tt'] >= sp['tt_mature'] and r['stem'] is not None and self.w.objects[r['stem']]['body'] is not None:
                self._resize(pid); self._ripen(pid); r['stage'] = 'mature'

    def attached(self, pid):
        """아직 꼭지에 달린 씨앗."""
        r = self.p[pid]; return [o for o, h in zip(r['seeds'], r['binds']) if self.w.core.constraint_alive(h)]

    def state(self):
        import copy
        return copy.deepcopy(dict(p=self.p, germ=self.germ, n=self.n, nbind=self.nbind))

    def load(self, st):
        import copy
        if st is None: return
        st = copy.deepcopy(st); self.p, self.germ, self.n, self.nbind = st['p'], st['germ'], st['n'], st['nbind']
