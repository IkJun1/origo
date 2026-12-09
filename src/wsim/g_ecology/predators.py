"""포식자(A141, 사용자 결정 2026-12-09 '포식자부터'): 표범 꼴 맹수 한 종(SPECIES['leopard'], 상자 몸 약 49 kg). `World(predators=1)`일 때만(기본 꺼짐).
- 찾아옴: 해 질 녘(생활 한 시간 경계에서 해가 지평선 밑으로 갈 때)마다 확률 1 − exp(−VISIT)로 배고픈 한 마리가 사람 둘레(가장 가까운 사람에게서
  SPAWN_R 안팎, 창 안 빈자리)에 나타난다. VISIT = 밀도 2/100 km² × 밤에 다니는 거리 10 km × 알아챔 폭 2 × 0.1 km = 0.04/밤
  (Amur 표범 밀도 1.86~2.46/100 km²: 러시아 2024 조사·Marchenkova 2025. 다니는 거리·알아챔 폭은 어림·미검증). 해가 뜨면 떠난다.
- 사냥: 배고프면 DETECT 안의 먹잇감(산 사람·사슴·산토끼) 가운데 점수(거리 + ISOLATE m × 둘레 5 m 안의 같은 무리 수)가 가장 작은 것을 고른다
  (외따로운 쪽: 사람 공격은 밤·해 질 녘, 혼자인 사람에게 몰리고 동행이 있으면 덜 죽는다). 걸어서 다가가다(STALK_V) CHARGE_D 안이면 덮친다:
  먹잇감 속도에 다가가는 몫 √(2 · SLOW · (거리 − REACH))를 더해(최고 속도까지) 무는 거리에서 닫히는 속도가 0이 되게 한다(제동 SLOW m/s²): 덮친 충돌로 죽이지 않고 물어서 죽인다(표범은 몰래 다가가 짧게 덮친다).
  CHARGE_T 안에 못 닿으면 그만두고 REST_T 쉰다. 덮칠 때 그 먹잇감이 동물이면 달아난다.
- 물기: 몸 중심(수평)이 REACH 안이면 BITE_GAP마다 문다. 사람은 몸통 부상 BITE_HURT와 출혈(physiology BLEED × BITE_HURT), 동물은 damage ANIMAL_BITE와 출혈.
- 먹고 떠남: 먹잇감이 죽으면 배가 부르고(동물이면 그 사체에서 FEED kg을 먹는다: 사체 → 바깥 계정) 떠난다. 다쳐(damage ≥ HURT_LEAVE) 달아난 뒤, 해가 뜨면 떠난다.
  떠날 때는 가장 가까운 산 사람(없으면 마지막 먹잇감 자리)에서 먼 쪽으로 걷고, LEAVE_D 밖이거나 창 밖이면 없어진다(질량은 바깥으로).
shortcut: 불을 피한다는 규칙이 없다(표범이 불을 피한다는 연구를 찾지 못했다: 불빛으로 맹수를 보는 것은 시각이 그대로 준다). 사람 사체는 먹지 않는다(산 몸 질량이
  장부 밖이라 먹은 몫을 덜 계정이 없다). 소리(외침)에 놀라지 않는다. 나무에 오르거나 먹이를 끌고 가지 않는다. 한 번에 한 마리."""
import numpy as np

VISIT = 0.02 * 10.0 * 2 * 0.1     # /밤
SPAWN_R = (50.0, 60.0)            # m
DETECT, ISOLATE = 60.0, 5.0       # m
STALK_V, CHARGE_D, CHARGE_T, REST_T = 1.0, 10.0, 4.0, 60.0
REACH, SLOW = 1.0, 4.0           # 무는 거리(몸 중심, 몸이 닿는 거리 약 0.6 m보다 멀다), 제동 m/s²(속도 따라가기 지연까지 넣어 닿을 때 1 m/s 밑: 12로는 5 m/s로 부딪쳤다)
BITE_GAP, BITE_HURT, ANIMAL_BITE = 1.0, 0.1, 0.25     # 어림·미검증: 막지 않으면 사람은 약 10번 물려 죽는다
FEED = 5.0                        # kg 한 끼(표범 하루 약 3~4 kg, 한 번에 더 먹는다: 어림)
HURT_LEAVE, LEAVE_D, LEAVE_V = 0.2, 70.0, 1.5


class Predators:
    def __init__(self, world, on=0):
        self.w = world; self.on = int(on); self.night = None

    # ---- 찾아옴·떠남(생활 한 시간 경계) ----
    def visits(self, n):
        """n번째 해 질 녘에 찾아오는가(시드로 정한다)."""
        return bool(np.random.default_rng([self.w.seed, 95, int(n)]).random() < 1 - np.exp(-VISIT))

    def hourly(self, tick, wx):
        night = float(wx['sun']['elev']) < 0.0
        if self.night is False and night: self.dusk(int(tick))
        if self.night is True and not night:
            for o in self.alive(): self.w.animals.a[o]['mode'] = 'leave'
        self.night = night

    def dusk(self, n):
        if self.on and self.w.agents and not self.alive() and self.visits(n):
            a = self.w.agents[int(np.random.default_rng([self.w.seed, 96, n]).integers(len(self.w.agents)))]
            self.spawn(self.w.core.poses64(np.array([a['torso']], np.uint32))[0, :2], ring=True, n=n)

    def spawn(self, p, ring=False, n=0):
        """배고픈 한 마리를 놓는다. ring이면 p 둘레 SPAWN_R 고리에서 가장 가까운 사람에게서 SPAWN_R[0] 밖인 창 안 빈자리(찾아옴),
        아니면 p 그 자리(시험·관찰자). 놓은 물체 번호(못 놓으면 None)."""
        w = self.w; rng = np.random.default_rng([w.seed, 97, int(n), w.clock.tick]); T = self._people()[1]; near = np.asarray(p, float)
        spots = [] if ring else ([near] if w.in_any_window(near) else [])
        for _ in range(40 if ring else 0):
            a, r = rng.uniform(0, 2 * np.pi), rng.uniform(*SPAWN_R); p = np.asarray(near, float) + r * np.array([np.cos(a), np.sin(a)])
            if (not len(T) or np.min(np.linalg.norm(T - p, axis=1)) >= SPAWN_R[0]) and w.nature._open(p, T): spots.append(p); break
        if not spots: return None
        p = spots[0]; o = w.animals.add('leopard', [p[0], p[1], w.ground(*p)], yaw=float(rng.uniform(0, 2 * np.pi)), fund=('external', 'world'))
        w.animals.a[o].update(energy=0.5 * w.animals.a[o]['energy'], mode='hunt', target=None, bite_t=0, charge_t=0, rest_t=0, sated=False, away=None)
        w.animals.log.append((w.clock.tick, o, 'arrive', 'leopard')); return o

    def alive(self): return [o for o, st in self.w.animals.a.items() if st['sp'] == 'leopard' and st['alive']]

    def _people(self):
        """(산 사람 개체 번호, 몸통 xy)."""
        w = self.w; ks = [k for k in range(len(w.agents)) if not (len(w.physio.dead) > k and w.physio.dead[k])]
        T = w.core.poses64(np.array([w.agents[k]['torso'] for k in ks], np.uint32))[:, :2] if ks else np.zeros((0, 2))
        return ks, T

    # ---- 행동(동물 결정 주기, 0.1초) ----
    def decide(self, o, st, sp, x):
        w = self.w; tick = w.clock.tick; ks, T = self._people()
        if st['damage'] + st['blood'] >= HURT_LEAVE and st['mode'] != 'leave':
            st['mode'] = 'leave'; st['away'] = T[np.argmin(np.linalg.norm(T - x[:2], axis=1))].copy() if len(T) else x[:2].copy()
        if st['mode'] == 'leave':
            if len(T): st['away'] = T[np.argmin(np.linalg.norm(T - x[:2], axis=1))].copy()
            ref = st['away'] if st['away'] is not None else x[:2]
            if np.linalg.norm(x[:2] - ref) > LEAVE_D or not w.in_any_window(x[:2]): self._despawn(o)
            return
        if st['mode'] == 'flee' and tick < st['until']: return
        if st['sated']: st['mode'] = 'leave'; return
        if st['mode'] == 'rest' and tick < st['rest_t']: return
        tgt = self._target_pos(st['target'])
        if tgt is None:                                                      # 먹잇감이 죽었거나 없다
            if st['target'] is not None and self._died(st['target']): self._eat(o, st); return
            st['target'] = self._choose(x, ks, T); st['mode'] = 'hunt' if st['target'] else 'rest'; st['rest_t'] = tick + int(REST_T / 0.002 / 10)
            return
        d = float(np.linalg.norm(tgt - x[:2]))
        if st['mode'] == 'hunt' and d < CHARGE_D:
            st['mode'] = 'charge'; st['charge_t'] = tick
            if st['target'][0] == 'animal':
                a = w.animals.a[st['target'][1]]; a['mode'] = 'flee'; a['until'] = tick + 1500; a['threat'] = x[:2].copy()
        if st['mode'] == 'charge' and d > REACH and (tick - st['charge_t']) * 0.002 > CHARGE_T:
            st['mode'] = 'rest'; st['rest_t'] = tick + int(REST_T / 0.002); st['target'] = None; return
        if d <= REACH and (tick - st['bite_t']) * 0.002 >= BITE_GAP: self._bite(o, st, tick)

    def desired(self, st, sp, x):
        if st['mode'] == 'flee' and st['threat'] is not None:
            d = x[:2] - st['threat']; n = np.linalg.norm(d); return sp['vmax'] * (d / n if n > 1e-6 else np.array([1.0, 0]))
        if st['mode'] == 'leave':
            d = x[:2] - (st['away'] if st['away'] is not None else x[:2]); n = np.linalg.norm(d); return LEAVE_V * (d / n if n > 1e-6 else np.array([1.0, 0]))
        X = self._target_pose(st['target']) if st['mode'] in ('hunt', 'charge') else None
        if X is None: return np.zeros(2)
        d = X[:2] - x[:2]; n = float(np.linalg.norm(d))
        if st['mode'] == 'hunt': return STALK_V * d / n if n > REACH else np.zeros(2)
        vd = X[7:9] + np.sqrt(2 * SLOW * max(n - REACH, 0.0)) * d / max(n, 1e-6)   # 먹잇감 속도 + 다가가는 몫(닫히는 속도로 제동: 달아나는 먹잇감도 따라잡는다)
        s_ = float(np.linalg.norm(vd)); return vd * min(1.0, sp['vmax'] / s_) if s_ > 1e-9 else vd

    # ---- 먹잇감 ----
    def _choose(self, x, ks, T):
        w = self.w; cand = []
        for k, p in zip(ks, T):
            cand.append((('agent', int(w.agents[k]['torso'])), p, int((np.linalg.norm(T - p, axis=1) < ISOLATE).sum()) - 1))
        prey = [(o2, a) for o2, a in w.animals.a.items() if a['alive'] and a['sp'] in ('deer', 'hare', 'hare_wild') and w.objects[o2]['body'] is not None]
        if prey:
            P = w.core.poses64(np.array([w.objects[o2]['body'] for o2, _ in prey], np.uint32))[:, :2]
            for (o2, _), p in zip(prey, P): cand.append((('animal', o2), p, int((np.linalg.norm(P - p, axis=1) < ISOLATE).sum()) - 1))
        best = None
        for key, p, nb in cand:
            dd = float(np.linalg.norm(p - x[:2]))
            if dd <= DETECT and (best is None or dd + ISOLATE * nb < best[0]): best = (dd + ISOLATE * nb, key)
        return best[1] if best else None

    def _agent(self, body):
        w = self.w; return next((k for k, a in enumerate(w.agents) if int(a['torso']) == body), None)

    def _target_pos(self, t):
        X = self._target_pose(t); return None if X is None else X[:2]

    def _target_pose(self, t):
        """먹잇감 몸(사람은 몸통)의 자세·속도 행(poses64). 죽었거나 없으면 None."""
        if t is None: return None
        w = self.w
        if t[0] == 'agent':
            k = self._agent(t[1])
            if k is None or w.physio.dead[k]: return None
            return w.core.poses64(np.array([t[1]], np.uint32))[0]
        a = w.animals.a.get(t[1])
        if a is None or not a['alive'] or w.objects.get(t[1], {}).get('body') is None: return None
        return w.core.poses64(np.array([w.objects[t[1]]['body']], np.uint32))[0]

    def _died(self, t):
        w = self.w
        if t[0] == 'agent': k = self._agent(t[1]); return k is None or bool(w.physio.dead[k])
        a = w.animals.a.get(t[1]); return a is not None and not a['alive']

    def _bite(self, o, st, tick):
        w = self.w; t = st['target']; st['bite_t'] = tick
        if t[0] == 'agent':
            from ..b_body.physiology import BLEED
            k = self._agent(t[1]); p = w.physio; p.inj_t[k] += BITE_HURT; p.bleed[k] += BLEED * BITE_HURT
            p.log.append((tick, k, -1, 'bite', 0.0, BITE_HURT))
        else:
            from .animals import BLEED as A_BLEED
            a = w.animals.a[t[1]]; a['damage'] += ANIMAL_BITE; a['bleed'] += A_BLEED * ANIMAL_BITE
            w.animals.log.append((tick, t[1], 'bite', 0.0, 0.0, ANIMAL_BITE))

    def _eat(self, o, st):
        """먹잇감이 죽었다: 동물 사체면 FEED kg을 먹는다(사체 → 바깥, 질량 특성도). 배가 부르다."""
        from .animals import SPECIES
        w = self.w; t = st['target']; st['sated'] = True; st['mode'] = 'leave'; st['energy'] = SPECIES['leopard']['store']
        if t[0] == 'animal' and t[1] in w.objects and w.objects[t[1]]['body'] is not None:
            m = w.ledger[('object', t[1])]; eat = min(FEED, 0.5 * m); b = w.objects[t[1]]['body']; sp = w.core.spec(b)
            w.ledger.transfer(('object', t[1]), ('external', 'world'), eat); m1 = m - eat
            w.core.set_mass_props(b, float(m1), (np.array(sp['inertia'], np.float32) * (m1 / sp['mass'])).astype(np.float32))
        st['away'] = w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0, :2].copy()   # 산 사람이 없으면 먹은 자리에서 멀어진다
        w.animals.log.append((w.clock.tick, o, 'fed', t[0]))

    def _despawn(self, o):
        w = self.w; w.animals.log.append((w.clock.tick, o, 'gone', 'leopard'))
        w.animals.a.pop(o); w.remove_object(o, ('external', 'world'))

    def state(self): return dict(on=self.on, night=self.night)

    def load(self, st): st = st or {}; self.on = int(st.get('on', 0)); self.night = st.get('night')
