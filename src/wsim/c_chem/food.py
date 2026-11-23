"""음식의 익음과 부패(M04 '음식(익음, 부패)', C04 '익은 음식', G04 '죽은 생물과 음식의 부패는 속도 과정', 위임 결정 A85).
모델은 재료 이름으로 갈리지 않는다: 물성 'cook'이 있으면 익고, 'rot'이 있으면 썩는다.
- 익음: 열 모듈의 물체 판 평균 온도 T가 cook_T(단백질 변성 시작) 위면 Arrhenius로 익음 정도 c(0~1)가 오른다(열 주기마다).
  c ≥ 0.5면 재료가 익은 재료(물성 cooked)로 바뀌고 색이 익음 정도를 따른다. 익은 재료는 부패가 느리다(그 재료의 rot 값).
- 부패: 한 시간마다(상세·빨리감기 같은 함수) 썩음 정도 r이 dr/dt = k(T)(1 − r), k = k20 · Q10^((T − 293.15)/10)로 오른다.
  T는 열 상태가 있으면 물체 온도, 없으면 그 시간 기온. 처음 질량의 loss 몫이 r을 따라 대기로 간다(분해 기체·물, 장부 이체).
  색이 어두워지고, 먹으면 r이 독성으로 넘어간다(I02 확장 섭취, B 설계 때). 살아 있는 동물의 몸은 썩지 않는다(동물 모듈이 산 것으로 든다).
shortcut: 마르며 줄지 않는다(질량만 준다, 형상 그대로). 미생물 수를 두지 않는다(속도 상수 하나). 얼면(0 °C 밑) 썩지 않는 것은 Q10 식이 대신한다."""
import numpy as np
from ..m_matter import materials

R_GAS = 8.314


class Food:
    def __init__(self, world):
        self.w = world; self.st = {}                    # 물체 → dict(c 익음, r 썩음, m0 처음 질량)

    def _state(self, o):
        s = self.st.get(o)
        if s is None: s = self.st[o] = dict(c=0.0, r=0.0, m0=self.w.ledger[('object', o)])
        return s

    def _alive(self, o):
        a = self.w.animals.a.get(o); return a is not None and a['alive']

    def heat_tick(self, dt):
        """익음(열 주기마다): 열 상태가 있는 'cook' 재료 물체만."""
        w = self.w
        for o, hb in list(w.heat.bodies.items()):
            r = w.objects.get(o)
            if r is None or r['body'] is None: continue
            mat = materials.get(r['material']); ck = mat.get('cook') or (self.st.get(o) or {}).get('ck')   # 익은 재료로 바뀐 뒤에도 처음 재료의 익음 값으로 계속 익는다
            if ck is None or self._alive(o): continue
            from ..t_thermal.heat import grid
            hcell, _ = grid(np.array([hb.L])); T = float(np.sum(hcell[0] / hb.L * hb.T))   # 칸 두께 무게 평균(겉 칸만 데워진 것을 다 익었다고 보지 않는다)
            if T <= ck['T']: continue
            s = self._state(o); s['ck'] = ck; s.setdefault('raw', r['material'])
            s['c'] = min(1.0, s['c'] + dt * ck['A'] * np.exp(-ck['Ea'] / (R_GAS * T)))
            if s['c'] >= 0.5 and 'cooked' in ck:
                r['material'] = ck['cooked']; w._index(o)
            self._recolor(o)

    def hourly(self, wx, dt=3600.0):
        """부패(한 시간마다): 'rot' 재료 물체 모두(얼린 물체 포함), 번호 순서."""
        w = self.w; atm = ('external', 'atmosphere')
        for o in sorted(w.objects):
            r = w.objects[o]
            if r['body'] is None and o not in w.frozen: continue
            rt = materials.get(r['material']).get('rot')
            if rt is None or self._alive(o) or ('object', o) not in w.ledger.index: continue
            hb = w.heat.bodies.get(o)
            if hb is not None:
                from ..t_thermal.heat import grid
                hcell, _ = grid(np.array([hb.L])); T = float(np.sum(hcell[0] / hb.L * hb.T))
            else: T = wx['T']
            s = self._state(o); k = rt['k20'] * rt['Q10'] ** ((T - 293.15) / 10.0)
            r1 = 1.0 - (1.0 - s['r']) * np.exp(-k * dt); loss = min(rt['loss'] * s['m0'] * (r1 - s['r']), w.ledger[('object', o)])
            s['r'] = float(r1)
            if loss > 0:
                w.ledger.transfer(('object', o), atm, float(loss))
                b = r['body']
                if b is not None:
                    sp = w.core.spec(b); m = w.ledger[('object', o)]
                    if m < 0.95 * sp['mass']: w.core.set_mass_props(b, float(m), (np.array(sp['inertia'], np.float32) * (m / sp['mass'])).astype(np.float32))
            self._recolor(o)

    def _recolor(self, o):
        """색 = 날 색 → 익은 색(익음 정도) → 어두운 색(썩음 정도)."""
        w = self.w; s = self.st.get(o)
        if s is None: return
        mat = materials.get(s.get('raw', w.objects[o]['material'])); raw = np.array(mat['color'])
        ck = mat.get('cook') or {}
        col = raw + (np.array(materials.get(ck['cooked'])['color']) - raw) * min(1.0, s['c']) if 'cooked' in ck else np.array(mat['color'])
        col = tuple(np.round(col * (1.0 - 0.6 * s['r']), 3))
        if w.fire.colors.get(o) != col: w.fire.colors[o] = col; w.recolor.add(o)

    def toxicity(self, o):
        s = self.st.get(o); return 0.0 if s is None else float(s['r'])

    def state(self):
        import copy
        return copy.deepcopy(self.st)

    def load(self, st):
        import copy
        self.st = copy.deepcopy(st or {})
