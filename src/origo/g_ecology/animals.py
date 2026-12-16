"""동물(G03 단순화, EXP07): 지형 위를 걷는 단순 몸체(기울지 않는 상자, 충돌·질량 있음) + 규칙 행동 + 부상 + 에너지 수지. 순간이동은 없다.
- 이동: 원하는 속도로 끄는 힘(질량 × 속도 차 / τ, 가속 상한)을 제어 틱마다 건다. 몸통 방향은 속도 쪽으로 돈다(z축 각속도를 직접 준다, shortcut).
  다리가 없어 몸 상자가 땅을 미끄러지므로, 가려는 쪽 미끄럼 마찰을 앞먹임으로 지운다. 속도 상한 = 종의 최고 속도 × (1 − 0.7 × 부상).
- 행동(0.1초마다 결정): 쉬기·풀 뜯기·돌아다니기(집 둘레 반경 안 무작위 목표)·달아나기(개체가 도망 거리 안이거나 다치면, 위협 반대쪽으로 3초).
  가려는 쪽 30 cm 안이 막혔으면(광선) 막히지 않은 8방향 가운데 가장 가까운 쪽으로 돈다(벽에 들이받지 않는다).
  난수는 (세계 시드, 동물, 틱)으로 정한다(결정론).
- 에너지(J): 기초 대사(Kleiber 3.4·m^0.75 W) + 움직임(질량 × 속도² × 0.5 /s, 어림)을 쓰고, 풀을 뜯는 동안 얻는다(shortcut: G02 식물이 생기기
  전까지 먹이는 바깥에서 온다, 질량 장부에 없다). 0이 되면 굶어 죽는다.
- 부상(물성 blunt_lethal, vital_frac): 충돌마다 E = ½μv_n². 다른 몸체가 날·끝(형상)이면 관통 깊이 δ를 ∫ 절삭 강도 × 도구 단면(δ) dδ = E로 풀고
  δ/(급소 깊이)만큼 다치며 출혈(δ에 비례)이 시작된다. 둔기 몫은 E/(blunt_lethal × 질량)이고 둘 가운데 큰 쪽만큼 다친다. 부상 + 잃은 피 ≥ 1이면 죽는다.
- 죽으면 사체: 기울기 잠금을 풀고 행동을 멈춘다. 사체는 보통 물체라 자르기(S04)·열·불이 그대로 다룬다.
- 포식자(A141): SPECIES의 pred 종은 결정·가려는 속도를 g_ecology/predators가 정한다(찾아옴·사냥·물기·떠남).
shortcut: 다리·관절이 없다(미끄러지듯 걷는다). 번식은 없고 개체 수는 청크마다 로지스틱으로 회복한다(A139, w_world/nature `renew`). 사체 부위(가죽·뼈·살)는 한 재료다."""
import numpy as np
from ..m_matter import materials
from ..i_interface import body_spec as bs

SPECIES = {'hare': dict(half=(0.11, 0.05, 0.05), vmax=6.0, walk=0.5, flee_r=0.8, home_r=1.5, store=2e5, graze_W=30.0)}
SPECIES['hare_wild'] = dict(SPECIES['hare'], flee_r=6.0, home_r=12.0)          # 자연 세계(A98): 사람이 6 m 안이면 달아난다(EXP07 토끼는 0.8 m)
SPECIES['deer'] = dict(half=(0.5, 0.12, 0.16), vmax=13.0, walk=1.2, flee_r=25.0, home_r=25.0, store=2e7, graze_W=300.0)   # 약 80 kg(살 밀도 상자), 어림
SPECIES['leopard'] = dict(half=(0.45, 0.10, 0.13), vmax=16.7, walk=1.0, flee_r=0.0, home_r=0.0, store=5e7, graze_W=0.0, pred=True)   # 포식자(A141, g_ecology/predators): 약 49 kg, 덮치는 속도 약 60 km/h
TAU, A_MAX = 0.15, 15.0
MU_SLIDE = 0.55                 # 몸 상자와 땅의 미끄럼 마찰(Jolt 기하 평균 어림)
SKIN = 2e-3                     # 이보다 얕은 끝은 가죽을 뚫지 못한다(둔기로 본다)
FUR = materials.get('hide')['color']   # 동물 몸·사체 겉(털가죽) 색(A162)
BLEED = 0.03                    # 급소 깊이만큼 찔린 상처의 출혈(부상 단위/초)


class Animals:
    def __init__(self, world):
        self.w = world; self.a = {}; self.log = []

    def add(self, species, pos, yaw=0.0, fund=None):
        """fund: 세계가 돈 뒤 나타나는 동물(A139)의 질량을 가져올 계정(없으면 처음 재고)."""
        sp = SPECIES[species]; w = self.w
        q = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
        o = w.add_object('flesh', 'box', list(sp['half']), [pos[0], pos[1], pos[2] + sp['half'][2] + 0.002], q=q, sleep_allowed=False, fund_from=fund)
        w.core.set_upright(w.objects[o]['body'], True); w.fire.colors[o] = FUR; w.recolor.add(o)   # 겉은 털빛(A162): 살 색은 잘라 낸 조각만
        self.a[o] = dict(sp=species, alive=True, damage=0.0, blood=0.0, bleed=0.0, energy=sp['store'], mode='rest', until=0, goal=None,
                         home=np.asarray(pos[:2], float), threat=None, cause=None)
        if sp.get('pred'): self.a[o].update(mode='hunt', target=None, bite_t=0, charge_t=0, rest_t=0, sated=False, away=None)   # 포식자 상태(A141): 어디서 놓든 같다
        return o

    def _rng(self, o):
        return np.random.default_rng([self.w.seed, o, self.w.clock.tick])

    def consume(self, rows):
        """충돌 사건(코어 30열)에서 다친다."""
        w = self.w; mat = materials.get('flesh')
        for r in rows:
            a, b = int(r[2]), int(r[3])
            for me, other in ((a, b), (b, a)):
                o = w.body_obj.get(me)
                if o not in self.a or not self.a[o]['alive'] or not r[10] > 0: continue
                E = 0.5 * w.reduced_mass(a, b) * r[10] ** 2; st = self.a[o]
                n_in = np.asarray(r[7:10]) * (1 if me == b else -1)              # 이 몸 안쪽
                d = self._penetrate(other, E, n_in, mat)
                m = w.ledger[('object', o)]; thick = 2 * min(SPECIES[st['sp']]['half'])
                sharp = d / (mat['vital_frac'] * thick) if d > SKIN else 0.0; blunt = E / (mat['blunt_lethal'] * m)
                if sharp < 1e-3 and blunt < 0.05: continue                        # 걷다 닿는 가벼운 둔한 충돌(치사의 5% 밑)은 다치지 않는다
                hurt, kind = (sharp, 'sharp') if sharp >= blunt else (blunt, 'blunt')   # 모서리는 찢으면서 둔하게도 친다: 큰 쪽(사람과 같다, 후속 15)
                if sharp >= 1e-3: st['bleed'] += BLEED * sharp
                st['damage'] += hurt; st['mode'] = 'flee'; st['until'] = w.clock.tick + 1500; st['threat'] = np.asarray(r[4:6], float)
                self.log.append((w.clock.tick, o, kind, float(E), float(d), float(hurt)))

    def _penetrate(self, tool_body, E, n_in, mat):
        """도구가 날·끝이면 관통 깊이(m): ∫₀^δ 절삭 강도 × 도구 단면(z) dz = E를 2 mm 칸으로 푼다. 아니면 0."""
        w = self.w; to = w.body_obj.get(tool_body)
        if to is None or 'V' not in w.geom.get(to) or E <= 0: return 0.0
        from ..s_solids.cutting import tool_contact
        from ..s_solids.section import edges
        g = w.geom.get(to)
        if 'E' not in g: g['E'] = edges(g['F'])
        Vw, _ = w.mesh_world(to); left = E; z = 0.0; dz = 2e-3
        while z < 0.1:
            A = tool_contact(Vw, g['E'], n_in, depth=z)[0]
            if A <= 0: return 0.0
            need = mat['cut_strength'] * A * dz
            if need > left: return z + dz * left / need
            left -= need; z += dz
        return z

    def step(self, dt):
        w = self.w
        alive = [o for o, st in self.a.items() if st['alive'] and w.objects[o]['body'] is not None]
        if not alive: return
        ids = np.array([w.objects[o]['body'] for o in alive], np.uint32); X = w.core.poses64(ids)
        heads = np.array([w.core.poses64(np.array([ag['torso']], np.uint32))[0, :3] for ag in w.agents]) if w.agents else np.zeros((0, 3))
        for i, o in enumerate(alive):
            st = self.a[o]; sp = SPECIES[st['sp']]; x = X[i, :3]; v = X[i, 7:10]; m = w.ledger[('object', o)]
            st['blood'] += st['bleed'] * dt
            if st['damage'] + st['blood'] >= 1.0: self._die(o, 'wounds'); continue
            pred = sp.get('pred', False)
            if w.clock.tick % 50 == 0: w.predators.decide(o, st, sp, x) if pred else self._decide(o, st, sp, x, heads)
            if o not in self.a: continue                                       # 포식자가 떠나 없어졌다
            vd = self._avoid(w.predators.desired(st, sp, x) if pred else self._desired(st, sp, x), x, int(ids[i]), sp)
            vmax = sp['vmax'] * max(0.0, 1 - 0.7 * min(1.0, st['damage'] + st['blood'])); s_ = np.linalg.norm(vd)
            if s_ > vmax: vd *= vmax / s_
            F = m * (vd - v[:2]) / TAU
            if np.linalg.norm(vd) > 1e-3: F = F + MU_SLIDE * m * 9.81 * vd / np.linalg.norm(vd)   # 다리 대신: 몸이 끌리는 마찰을 앞먹임으로 지운다(shortcut)
            Fn = np.linalg.norm(F)
            if Fn > m * A_MAX: F *= m * A_MAX / Fn
            w.core.push(int(ids[i]), np.array([F[0], F[1], 0.0], np.float32), x)
            qw, qz = X[i, 3], X[i, 6]; yaw = 2 * np.arctan2(qz, qw)
            if np.linalg.norm(vd) > 0.05:
                err = (np.arctan2(vd[1], vd[0]) - yaw + np.pi) % (2 * np.pi) - np.pi
                w.core.set_velocity(int(ids[i]), v.astype(np.float32), np.array([0, 0, np.clip(4 * err, -6, 6)], np.float32))
            sp_now = float(np.linalg.norm(v[:2]))
            st['energy'] += (sp['graze_W'] * (st['mode'] == 'graze') - 3.4 * m ** 0.75 - 0.5 * m * sp_now ** 2) * dt * w.rate   # 생활 시계 배율(A140)
            if st['energy'] <= 0: self._die(o, 'starved')

    def _decide(self, o, st, sp, x, heads):
        tick = self.w.clock.tick; rng = self._rng(o)
        if len(heads):
            dd = np.linalg.norm(heads[:, :2] - x[:2], axis=1); j = int(np.argmin(dd))
            if dd[j] < sp['flee_r']: st['mode'] = 'flee'; st['until'] = tick + 1500; st['threat'] = heads[j, :2].copy()
        if st['mode'] == 'flee' and tick < st['until']: return
        if tick < st['until'] and st['mode'] in ('rest', 'graze', 'wander'):
            if st['mode'] != 'wander' or (st['goal'] is not None and np.linalg.norm(st['goal'] - x[:2]) > 0.05): return
        u = rng.random()
        if u < 0.4: st['mode'] = 'graze'; st['until'] = tick + int(rng.uniform(1000, 2500))
        elif u < 0.6: st['mode'] = 'rest'; st['until'] = tick + int(rng.uniform(1000, 2500))
        else:
            ang, rad = rng.uniform(0, 2 * np.pi), rng.uniform(0, sp['home_r'])
            st['mode'] = 'wander'; st['goal'] = st['home'] + rad * np.array([np.cos(ang), np.sin(ang)]); st['until'] = tick + 5000

    def _desired(self, st, sp, x):
        if st['mode'] == 'flee' and st['threat'] is not None:
            d = x[:2] - st['threat']; n = np.linalg.norm(d); return sp['vmax'] * (d / n if n > 1e-6 else np.array([1.0, 0]))
        if st['mode'] == 'wander' and st['goal'] is not None:
            d = st['goal'] - x[:2]; n = np.linalg.norm(d)
            return np.zeros(2) if n < 0.05 else sp['walk'] * d / n
        return np.zeros(2)

    LOOK = 0.3                          # 앞을 살피는 거리(m)

    def _avoid(self, vd, x, body, sp):
        """가려는 쪽이 LOOK 안에서 막혔으면(광선, 몸 높이) 막히지 않은 8방향 가운데 가려는 쪽에 가장 가까운 쪽으로 돈다. 다 막히면 선다."""
        s_ = np.linalg.norm(vd)
        if s_ < 1e-3: return vd
        ang0 = np.arctan2(vd[1], vd[0]); angs = ang0 + np.radians([0, 45, -45, 90, -90, 135, -135, 180])
        D = np.stack([np.cos(angs), np.sin(angs), np.zeros(8)], 1); O = np.tile(x + [0, 0, 0.02], (8, 1))
        frac, _ = self.w.core.cast_rays(O, O + D * (self.LOOK + max(sp['half'])), np.array([body], np.uint32))
        free = np.nonzero(np.asarray(frac) >= 1.0)[0]
        if len(free) == 0: return np.zeros(2)
        return s_ * D[free[0], :2]

    def _die(self, o, cause):
        st = self.a[o]; st['alive'] = False; st['cause'] = cause
        self.w.core.set_upright(self.w.objects[o]['body'], False); self.w.core.set_allow_sleep(self.w.objects[o]['body'], True)   # 사체는 잠든다(빨리감기·부패, A85)
        self.log.append((self.w.clock.tick, o, 'death', cause))

    def state(self): return {k: {kk: (vv.copy() if isinstance(vv, np.ndarray) else vv) for kk, vv in v.items()} for k, v in self.a.items()}
    def load(self, st): self.a = {k: {kk: (vv.copy() if isinstance(vv, np.ndarray) else vv) for kk, vv in v.items()} for k, v in (st or {}).items()}
