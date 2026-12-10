"""냄새(I02 확장 화학 감각, A117): 냄새 물질 넷을 공기 격자 종으로 내보낸다. 공기 격자가 바람·확산으로 옮기고, 감각은 코 칸의 농도(kg/m³)다.
모델은 재료 이름으로 갈리지 않는다: 썩음(rot)·익음(cook) 물성, 산 동물·개체, 산 식물 줄기에서 나온다. 내보낸 질량은 장부 이체다(물체·몸 계정 → 공기 종).
- decay(썩는 냄새: 아민·황화물): 부패 손실 속도 loss·m0·k(T)·(1 − r)의 F_DECAY × r 몫. 미생물이 늘수록 냄새 몫이 커진다고 보고 r을 곱한다
  (갓 잡은 고기는 냄새가 거의 없고, 반쯤 썩은 고기가 가장 짙다).
- cooked(익는 냄새: 마이야르 반응 물질): 익음 정도가 오른 만큼 질량 × F_COOK(`Food.heat_tick`).
- body(몸 냄새: 땀·피지의 지방산): 산 동물과 개체가 몸 질량 × F_BODY(개체는 몸 물 계정에서, 땀에 실려 나간다고 본다).
- green(풀 냄새: 잎 휘발 물질): 산 식물 줄기 질량 × F_GREEN.
값은 어림이다(미검증): 사람 몸 휘발 물질 약 1 mg/h, 잎 0.1 µg/g/h, 구운 고기 향 물질 약 50 mg/kg, 부패 기체의 2%.
shortcut: 냄새 물질은 공기에서 분해되지 않고 바깥으로 나갈 때까지 남는다. 물에 녹지 않는다. 곁 창(공기 격자 없음)과 빨리감기에서는 내보내지 않는다.
  재료마다 냄새가 다르지 않다(썩은 고기와 썩은 가죽이 같은 냄새). 사람 사양의 8통로는 없다(B_REQUIREMENTS 3절)."""
import numpy as np
from ..m_matter import materials
from ..b_body import physiology

SMELLS = ('decay', 'cooked', 'body', 'green')
F_DECAY = 0.02                  # 부패 손실 중 냄새 물질 몫(r = 1일 때)
F_COOK = 5e-5                   # kg / kg 익음 1
F_BODY = 1e-6 / 3600 / 60.0     # kg/s / kg 몸(사람 60 kg에 1 mg/h)
F_GREEN = 1e-7 / 3600           # kg/s / kg 줄기(0.1 µg/g/h)


class Odor:
    def __init__(self, world):
        self.w = world; self.emitted = {s: 0.0 for s in SMELLS}            # 진단: 내보낸 누적 질량(저장하지 않는다)

    def put(self, src, p, s, amt):
        """src 계정에서 칸 p의 공기 종 s로 amt kg(계정에 있는 만큼). 공기 격자 밖이면 내보내지 않는다."""
        air = self.w.air; L = self.w.ledger
        i = np.floor((np.asarray(p, float) - air.o) / air.cell)
        if amt <= 0 or (i < 0).any() or (i >= air.shape).any(): return
        amt = min(float(amt), L[src])
        if amt <= 0: return
        L.transfer(src, air.account(s), amt); air.add_mass(p, s, amt); self.emitted[s] += amt

    def emit(self, dt):
        """공기 주기마다(공기 이류 전에): 썩는 물체·산 동물·개체·산 식물."""
        w = self.w; L = w.ledger
        for o in sorted(w.food.st):
            s = w.food.st[o]; r = w.objects.get(o)
            if s['r'] <= 0 or r is None or r['body'] is None: continue
            rt = materials.get(r['material']).get('rot')
            if rt is None or ('object', o) not in L.index: continue
            x = w.body_frame(o)[1]; hb = w.heat.bodies.get(o)
            T = hb.mean_T() if hb is not None else w.air.T_at(x)
            k = rt['k20'] * rt['Q10'] ** ((T - 293.15) / 10.0)
            self.put(('object', o), x, 'decay', F_DECAY * rt['loss'] * s['m0'] * k * (1.0 - s['r']) * s['r'] * dt)
        for o in sorted(w.animals.a):
            if w.animals.a[o]['alive'] and w.objects.get(o, {}).get('body') is not None:
                self.put(('object', o), w.body_frame(o)[1], 'body', F_BODY * L[('object', o)] * dt)
        if w.agents and len(w.physio.T) == len(w.agents):
            X = w.core.poses64(np.array([a['torso'] for a in w.agents], np.uint32))
            for k in range(len(w.agents)):
                if not w.physio.dead[k]: self.put(physiology.water_acc(k), X[k, :3], 'body', F_BODY * physiology.MASS * dt)
        for pid in sorted(w.plants.p):
            o = w.plants.p[pid]['stem']
            if o is not None and w.objects.get(o, {}).get('body') is not None:
                self.put(('object', o), w.body_frame(o)[1], 'green', F_GREEN * L[('object', o)] * dt)
