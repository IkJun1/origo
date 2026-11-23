"""점토(S01 '소성 점토는 축약 모델', M04 상태 변화, EXP05). 점토 물체는 매개변수 그릇이다: 바깥 반지름 R, 높이 H, 속 반지름 rc, 속 깊이 d.
- 빚기: 다른 몸체가 윗면 가운데(속 반지름 안)를 아래로 누르는 압력(법선력 / π rc²)이 항복 응력을 넘는 제어 틱마다 속이 1 mm 깊어진다.
  부피를 지킨다: 깊어진 만큼 바깥 반지름이 커진다. 5 mm 쌓이면 형상을 새로 만든다(새 물체가 옛 물체의 질량·물을 장부로 넘겨받는다).
  속이 생기면 볼록 부품(바닥 + 벽 16조각)의 그릇이고 용기(container)로 등록된다. 항복 응력은 수분에 따라 젖음(20 kPa)~마름(100 MPa).
- 굽기: 열 모듈의 판 평균 온도가 450 °C를 넘으면 구운 정도 s가 Arrhenius로 오른다(A65). s > 0.05면 구운 점토(새 재료·색, C04)다.
- 스밈: 그릇의 구멍 넓이 = leak_A × (1 − s)(덜 구우면 샌다. 날 점토는 물에 풀린다는 것을 스밈으로 대신한다).
shortcut: 마르며 줄어들지 않는다. 젖은 채 구워도 갈라지지 않는다. 흙 마름(며칠)은 상세 시간으로 돌릴 수 없어 불 곁에서 말린다(T02 증발).
빚은 그릇은 둥근 다각형(16각)이다(손가락 성형 없음, D7)."""
import numpy as np
from ..m_matter import materials

N_POLY, N_WALL, DD, REBUILD = 16, 16, 1e-3, 5e-3   # 벽 조각 = 다각형 변(사다리꼴 기둥: 볼록 껍질이 속 호를 메우지 않게)
BASE_MIN = 8e-3                      # 바닥 두께 하한
R_GAS = 8.314


def poly_area(R, n=N_POLY): return 0.5 * n * R * R * np.sin(2 * np.pi / n)


def ring(R, z, n=N_POLY, a0=0.0, a1=2 * np.pi, m=None):
    m = m or n; a = np.linspace(a0, a1, m + 1)[:m] if a1 - a0 >= 2 * np.pi - 1e-9 else np.linspace(a0, a1, m)
    return np.stack([R * np.cos(a), R * np.sin(a), np.full(len(a), z)], 1)


def pot_parts(R, H, rc, d):
    """(부품 점 구름 목록, 속 점 구름 또는 None). 몸체 좌표, 바닥 밑면 z = 0, 축 = z."""
    if d <= 0: return [np.concatenate([ring(R, 0.0), ring(R, H)])], None
    zb = H - d; parts = [np.concatenate([ring(R, 0.0), ring(R, zb)])]
    for k in range(N_WALL):
        a0, a1 = 2 * np.pi * k / N_WALL, 2 * np.pi * (k + 1) / N_WALL
        P = [ring(r, z, a0=a0, a1=a1, m=2) for r in (rc, R) for z in (zb, H)]
        parts.append(np.concatenate(P))
    return parts, np.concatenate([ring(rc, zb), ring(rc, H)])


def radius_for(V, H, rc, d):
    """부피 V를 지키는 바깥 반지름(16각 단면)."""
    return np.sqrt((V / H + poly_area(rc) * d / H) / poly_area(1.0))


class Clay:
    def __init__(self, world):
        self.w = world; self.p = {}; self.log = []

    def add(self, pos, R=0.05, H=0.07, rc=0.03, water_frac=0.18, d=0.0):
        """젖은 점토 덩이(16각 기둥). water_frac: 물 / 마른 점토 질량."""
        w = self.w; parts, _ = pot_parts(R, H, rc, 0.0)
        o = w.add_object('clay', 'hull', parts[0], pos)
        m = w.ledger[('object', o)]; w.ledger.open(('water', o), 0.0); w.ledger.transfer(('external', 'world'), ('water', o), water_frac * m)
        self.p[o] = dict(R=R, H=H, rc=rc, d=0.0, pend=0.0, s=0.0, V=poly_area(R) * H)
        if d > 0: self.p[o]['d'] = min(d, H - BASE_MIN); o = self._rebuild(o)       # 이미 빚은 그릇(부품 시험용)
        return o

    def yield_stress(self, o):
        w = self.w; mat = materials.get('clay'); m = w.ledger[('object', o)]
        f = w.ledger[('water', o)] / m if ('water', o) in w.ledger.index and m > 0 else 0.0
        t = np.clip((0.18 - f) / (0.18 - 0.06), 0.0, 1.0)                    # 물 18% → 젖음, 6% → 마름
        return float(np.exp((1 - t) * np.log(mat['yield_wet']) + t * np.log(mat['yield_dry'])))

    def consume(self, rows, dt):
        """누르기: 쌍 요약에서 점토 윗면 가운데를 아래로 누른 압력."""
        w = self.w
        for r in rows:
            for me, nn in ((int(r[0]), -r[8:11]), (int(r[1]), r[8:11])):     # 쌍 법선은 첫 몸체에서 둘째 몸체 안쪽으로
                o = w.body_obj.get(me)
                if o not in self.p or 'yield_wet' not in materials.get(w.objects[o]['material']): continue   # 빚을 수 있는 재료(물성)만
                st = self.p[o]; R_, x = w.body_frame(o); n_in = R_.T @ (nn / (np.linalg.norm(nn) + 1e-300)); pl = R_.T @ (r[5:8] - x)
                if n_in[2] > -0.7 or np.hypot(pl[0], pl[1]) > 0.9 * st['rc'] or abs(pl[2] - (st['H'] - st['d'])) > 0.01: continue   # 위에서 아래로, 속 바닥 가운데(테를 누르는 손바닥은 속을 파지 않는다)
                F = r[2] / (max(r[11], 1) * dt)
                if F / (np.pi * st['rc'] ** 2) <= self.yield_stress(o): continue
                if st['d'] + DD > st['H'] - BASE_MIN: continue
                st['d'] += DD; st['pend'] += DD
                if st['pend'] >= REBUILD: self._rebuild(o)

    def _rebuild(self, o):
        """새 형상의 새 물체로 바꾼다(질량·물은 장부로 넘긴다). 반환: 새 물체."""
        w = self.w; st = self.p.pop(o); st['pend'] = 0.0
        R = radius_for(st['V'], st['H'], st['rc'], st['d']); st['R'] = R
        parts, cav = pot_parts(R, st['H'], st['rc'], st['d'])
        X = w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0]
        dust = w.dust('clay'); m_old = w.ledger[('object', o)]
        w.ledger.transfer(('object', o), dust, m_old)                       # 옛 몸을 분진 계정에 잠깐 두었다가
        n = w.add_object('clay', 'compound' if cav is not None else 'hull', parts if cav is not None else parts[0], X[:3] + [0, 0, 1e-3], X[3:7], fund_from=dust)   # 1 mm 위에(눌린 접촉 관통이 다시 만들 때마다 쌓이지 않게)
        m_new = w.ledger[('object', n)]
        if m_new > m_old * (1 + 1e-9): raise RuntimeError(f'clay rebuild grew mass {m_new} > {m_old}')
        w.ledger.open(('water', n), 0.0)
        if ('water', o) in w.ledger.index: w.ledger.transfer(('water', o), ('water', n), w.ledger[('water', o)])
        w.remove_object(o, dust); w.heat.bodies.pop(o, None)
        self.p[n] = st; self.log.append((w.clock.tick, o, n, st['d'], R))
        if cav is not None: w.water.containers.add(n, cav, holes=[(np.array([0, 0, st['H'] - st['d']]), self._leak(st))])
        return n

    def _leak(self, st):
        return float(materials.get('clay')['leak_A'] * max(0.0, 1.0 - st['s']))

    def heat_tick(self, dt):
        """굽기(열 주기마다): 판 평균 온도로 소결도, 재료·색 바꾸기, 스밈 갱신."""
        w = self.w; mat = materials.get('clay')
        for o, st in self.p.items():
            if w.objects[o]['body'] is None: continue
            hb = w.heat.bodies.get(o)
            if hb is not None:
                T = hb.mean_T()                                  # 열량 평균(단순 평균은 겉으로 치우쳐 소결이 약 5% 빨랐다)
                if T > mat['sinter_T']: st['s'] = min(1.0, st['s'] + dt * mat['sinter_A'] * np.exp(-mat['sinter_Ea'] / (R_GAS * T)))
            if st['s'] > 0.05 and 'fired' in materials.get(w.objects[o]['material']):   # 구우면 바뀌는 재료(물성 fired)
                w.objects[o]['material'] = mat['fired']; w._index(o); self.log.append((w.clock.tick, o, 'fired'))
            if st['s'] > 0:
                c0, c1 = np.array(mat['color']), np.array(materials.get(mat['fired'])['color'])
                col = tuple(np.round(c0 + (c1 - c0) * min(1.0, st['s']), 3))
                if w.fire.colors.get(o) != col: w.fire.colors[o] = col; w.recolor.add(o)
            c = w.water.containers.c.get(o)
            if c is not None: c['holes'] = [(c['holes'][0][0], self._leak(st))] if c['holes'] else []

    def state(self): return {k: dict(v) for k, v in self.p.items()}
    def load(self, st): self.p = {k: dict(v) for k, v in (st or {}).items()}
