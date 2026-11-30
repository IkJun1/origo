"""생리 최소판(B BP1~BP3·BP4 졸림·BP6 죽음 판정, ARCHITECTURE 15절): 물리 프로세스에서 개체 배열로 1초마다 돈다. 숫자의 출처는 B_REQUIREMENTS 5절.
- 에너지(BP1): 먹은 것은 위에 들어가 반감 2시간으로 흡수된다. 흡수한 에너지는 글리코겐(최대 8.5 MJ)에, 넘치면 지방에 쌓인다.
  쓰는 것 = 기초 대사 77 W + 걷기 순 대사(걷기 1.9, 달리기 4.2 J/kg/m) + 손 기계 일 / 0.24 + 떨기. 글리코겐이 있으면 쓰는 것의 절반을 거기서, 나머지는 지방에서.
  배고픔 = 1 − (위 에너지 + 글리코겐) / (4 + 8.5 MJ). 글리코겐과 지방이 다 떨어지면 굶어 죽는다.
- 물(BP2): 몸 물 36 kg(몸무게 60%)이 장부 계정 ('body', 'water', k)이다(개체를 만들 때 연다). 숨·피부 0.9 kg/일과 땀은 공기 수증기로 나간다.
  오줌(최소 0.5 kg/일 + 36 kg 넘는 몫을 1시간에)은 방광에 모였다가 0.3 kg이 되면 발밑 지표수로 나간다. 목마름 = 잃은 몫 / 몸무게의 7%.
  7% 넘게 잃으면 달리지 못하고(걷기 상한), 15%면 죽는다.
- 체온(BP3): 한 마디(열용량 60 kg × 3,470 J/kg K). 마른 열 잃음 = 넓이 1.66 m² / (조직 저항 + 겉 저항) × (체온 − 공기 온도). 조직 저항은 체온에 따라
  0.12(혈관 수축, 36.8 °C 밑) ~ 0.03 m²K/W(확장, 37.2 °C 위), 겉 저항은 1 / (복사 4.7 + 대류 max(3.1, 8.3 √v)), 물에 잠긴 몫은 대류 200 W/m²K.
  36.8 °C 밑이면 떨기(300 W/K, 최대 기초 대사 3배, 33→32 °C에서 멈춘다), 37.0 °C 위면 땀(1 kg/h/K, 최대 1.5 kg/h, 다 마른다고 본다). 숨·피부로 나가는 물도 증발열을 가져간다.
  마른 열은 몸통 공기 칸으로 간다. 28 °C 밑·40 °C 위면 의식을 잃고(구동기가 영 명령, 쥔 것을 놓는다), 24 °C 밑이나 42 °C 위 1시간이면 죽는다.
- 졸림·잠(BP4): 수면 압력 S가 깨어 있으면 시상수 18.2시간으로 1을 향해 차고, 자면 4.2시간으로 준다(두 과정 모형). 다 누워 10분이 지나고 S > 0.15이면 잠든다.
  S < 0.09(16시간 깨어 있다 8시간 잔 값)이 되거나, 체온이 36~38 °C를 벗어나거나, 귀에 1 Pa(약 94 dB)이 넘는 소리가 오면 깬다. 자는 동안 축 늘어진다(쥔 것을 놓는다).
- 죽음(BP6): 죽으면 쓰러지고(눕기), 다 누우면 world가 살 물체로 바꾼다(`World._corpses`).
- physio_rate(사용자 결정 2026-11-30): 저장 에너지 쓰기·흡수·물 잃음·졸림이 그 배로 빨라진다. 열 내기·열 잃음(물리)과 먹은 에너지·질량은 그대로다.
shortcut: 지방·글리코겐 질량은 장부에 없다(에너지로만 센다, 몸 질량은 그대로 60 kg). 위에서 흡수한 마른 몫은 그때 공기의 생성 기체로 나간다(숨·똥을 나누지 않고 산소를 쓰지 않는다).
  물에 잃는 열도 공기 칸으로 간다(물 온도 배열이 없어 물 온도 = 공기 온도). 습도·옷·햇빛·불 복사가 체온에 없다. 독성을 쓰지 않는다.
  한 마디 체온이라 찬물에서 식는 속도는 어림이다(미검증). 정확도가 필요해지면 속·겉 두 마디 모형으로 바꾼다."""
import numpy as np
from ..i_interface import body_spec as bs

MASS = 60.0
BMR = 77.0                          # W, Schofield 남자 18~30세 60 kg
EFF = 0.24                          # 근육 효율(델타 효율)
WALK_COST, RUN_COST, RUN_V = 1.9, 4.2, 2.0   # 순 대사 J/kg/m(걷기·달리기, 사전 지식 어림), 달리기로 보는 속도 m/s
GLY_MAX = 0.5 * 17e6                # J: 글리코겐 0.5 kg
FAT0 = 9.0 * 37.7e6                 # J: 마른 어른 지방 9 kg
GUT_FULL = 4e6                      # J: 배부른 한 끼(배고픔 신호의 규모)
GUT_HALF = 2 * 3600.0               # s: 위·장 흡수 반감
WATER0 = 0.6 * MASS                 # kg 몸 물
INSENSIBLE = 0.9 / 86400            # kg/s 숨·피부
URINE_MIN = 0.5 / 86400             # kg/s 최소 오줌
URINE_TAU = 3600.0                  # s: 넘친 물을 오줌으로
BLADDER = 0.3                       # kg: 이만큼 모이면 눈다
WEAK, DEAD_DRY = 0.07, 0.15         # 잃은 물 / 몸무게
C_BODY = MASS * 3470.0              # J/K
AREA = 1.66                         # m²(DuBois, 60 kg 1.65 m)
R_TISSUE = (0.03, 0.12)             # m²K/W 확장·수축
H_RAD, H_WATER = 4.7, 200.0         # W/m²K
SHIVER_GAIN, SHIVER_MAX = 300.0, 3 * BMR
SWEAT_GAIN, SWEAT_MAX = 1.0 / 3600, 1.5 / 3600   # kg/s/K, kg/s
L_V = 2.43e6                        # J/kg 증발열
K0 = 273.15
T_SET, T_SHIVER, SHIVER_STOP = K0 + 37.0, K0 + 36.8, K0 + 32.0   # 떨기는 33 °C에서 줄기 시작해 32 °C에서 멈춘다(스위스 단계 HT II 28~32 °C: 떨지 않음)
COLD_OUT, COLD_DEAD, HOT_OUT, HOT_DEAD, HOT_TIME = K0 + 28, K0 + 24, K0 + 40, K0 + 42, 3600.0
TAU_WAKE, TAU_SLEEP = 18.2 * 3600, 4.2 * 3600   # s: 졸림이 차는·주는 시상수(두 과정 모형, Daan·Beersma·Borbély 1984)
S_SLEEP, S_WAKE, LATENCY = 0.15, 0.09, 600.0   # 잠들 수 있는 졸림, 저절로 깨는 졸림(16시간 깨어 8시간 잔 값), 누워 잠들기까지 s
COMFORT = (K0 + 36.0, K0 + 38.0)   # 체온이 이 밖이면 깬다
LOUD = 1.0                         # Pa: 이보다 큰 소리가 귀에 오면 깬다(약 94 dB)
PERIOD = 500                        # 틱(1 s)
FIELDS = ('gut_E', 'gut_w', 'gly', 'fat', 'T', 'S', 'bladder', 'hot', 'work', 'x', 'y', 'lie_t', 'dead', 'out', 'asleep')
BOOL = ('dead', 'out', 'asleep')


def water_acc(k): return ('body', 'water', int(k))
def food_acc(k): return ('body', 'food', int(k))


class Physiology:
    def __init__(self, world, rate=1.0):
        self.w = world; self.rate = float(rate)
        for f in FIELDS: setattr(self, f, np.zeros(0, bool if f in BOOL else float))
        self.sig = np.zeros((0, 8), np.float32); self.vcap = np.zeros(0)      # vcap: 코어에 건 생리 속도 상한(바뀔 때만 건다)

    # ---- 개체 늘고 줄기 ----
    def add(self, k, x, y):
        """개체 k를 만들 때: 배부르지도 고프지도 않은 쉰 어른(글리코겐 가득, 위 빔, 37 °C, 졸림 0). 몸 물 계정을 연다(몸과 함께 생긴다)."""
        L = self.w.ledger
        if water_acc(k) not in L.index: L.open(water_acc(k), WATER0)
        if food_acc(k) not in L.index: L.open(food_acc(k), 0.0)
        init = dict(gly=GLY_MAX, fat=FAT0, T=T_SET, x=x, y=y)
        for f in FIELDS: setattr(self, f, np.append(getattr(self, f), init.get(f, 0)).astype(bool if f in BOOL else float))
        self.sig = self.signals(); self.vcap = np.append(self.vcap, np.inf)

    def pop(self): self.remove(len(self.T) - 1)

    def remove(self, k):
        """개체 k가 빠졌다(뒤 번호가 당겨진다)."""
        for f in FIELDS: setattr(self, f, np.delete(getattr(self, f), k))
        self.sig = np.delete(self.sig, k, axis=0); self.vcap = np.delete(self.vcap, k)

    def ingest(self, k, water, energy):
        """먹기(A103)가 한 입마다 부른다: 위에 든 물(kg)과 에너지(J). 질량은 이미 ('body', 'food', k) 계정에 있다."""
        self.gut_w[k] += water; self.gut_E[k] += energy

    # ---- 신호 ----
    def deficit(self):
        """잃은 물 kg(양수 = 모자람)."""
        L = self.w.ledger
        return WATER0 - np.array([L[water_acc(k)] for k in range(len(self.T))]) + self.bladder

    def signals(self):
        """몸 안 신호 (n, 8): 배고픔, 목마름, 체온 K, 졸림, 피로(0), 아픔(0), 깨어 있음(의식), 살아 있음."""
        n = len(self.T); s = np.zeros((n, 8), np.float32)
        if not n: return s
        s[:, 0] = np.clip(1 - (self.gut_E + self.gly) / (GUT_FULL + GLY_MAX), 0, 1)
        s[:, 1] = np.clip(self.deficit() / (WEAK * MASS), 0, 1); s[:, 2] = self.T; s[:, 3] = self.S
        s[:, 6] = ~(self.out | self.asleep); s[:, 7] = ~self.dead          # 깨어 있음: 의식이 있고 자지 않는다
        return s

    # ---- 진행 ----
    def collect(self):
        """손이 한 일을 코어에서 꺼내 쌓는다(저장 전에도 부른다: 코어 누적값을 비워 스냅숏이 Python 쪽만 갖게)."""
        if len(self.T): self.work += self.w.core.take_work()

    def tick(self, cut):
        if len(self.T): self.step(PERIOD * 0.002)

    def step(self, dt):
        w = self.w; L = w.ledger; n = len(self.T); r = self.rate
        self.collect()
        X = w.core.poses64(np.array([a['torso'] for a in w.agents], np.uint32))[:, :3]
        live = ~self.dead
        # 걷기: 1초 동안 수평으로 간 거리
        d = np.hypot(X[:, 0] - self.x, X[:, 1] - self.y); self.x, self.y = X[:, 0].copy(), X[:, 1].copy()
        v = d / dt; walk = MASS * np.where(v > RUN_V, RUN_COST, WALK_COST) * v * (v > 0.05)
        hand = self.work / dt / EFF; self.work[:] = 0.0
        # 체온 입력: 공기 온도·바람, 잠긴 몫
        air = w.air; T_air = np.array([air.T_at(p) for p in X]); wind = np.linalg.norm(air.wind[:2]) + v
        bw = w.bodywater; depth = bw.depth if len(bw.depth) == n else np.zeros(n)
        sub = np.clip(depth / (bs.EYE_Z - 0.1), 0, 1)
        Rt = np.interp(self.T, [T_SHIVER, K0 + 37.2], [R_TISSUE[1], R_TISSUE[0]])
        h_air = H_RAD + np.maximum(3.1, 8.3 * np.sqrt(wind))
        K = AREA * ((1 - sub) / (Rt + 1 / h_air) + sub / (Rt + 1 / H_WATER))
        dry = K * (self.T - T_air)
        shiver = np.minimum(SHIVER_MAX, SHIVER_GAIN * np.maximum(0, T_SHIVER - self.T)) * np.clip(self.T - SHIVER_STOP, 0, 1)   # 32 °C 밑에서는 떨지 않는다(HT II)
        sweat = np.minimum(SWEAT_MAX, SWEAT_GAIN * np.maximum(0, self.T - T_SET))
        heat_in = BMR + walk + hand * (1 - EFF) + shiver                    # 몸 안에서 열이 되는 몫(기계 일은 세계로 나갔다)
        evap = (INSENSIBLE + sweat) * L_V
        self.T = np.where(live, self.T + (heat_in - dry - evap) / C_BODY * dt, self.T)
        # 에너지: 흡수(반감, 배율) → 글리코겐·지방, 쓰기
        f = 1 - 0.5 ** (dt * r / GUT_HALF)
        for k in np.nonzero(live)[0]:
            m = L[food_acc(k)]
            if m <= 0: continue
            dm = f * m; dw = min(f * self.gut_w[k], dm); dE = f * self.gut_E[k]
            self.gut_w[k] -= dw; self.gut_E[k] -= dE
            L.transfer(food_acc(k), water_acc(k), dw)
            L.transfer(food_acc(k), air.account('products'), dm - dw); air.add_mass(X[k], 'products', dm - dw)
            g = min(dE, GLY_MAX - self.gly[k]); self.gly[k] += g; self.fat[k] += dE - g
        use = (BMR + walk + hand + shiver) * dt * r
        from_gly = np.minimum(self.gly, np.where(self.gly > 0, 0.5 * use, 0.0))
        self.gly = np.where(live, self.gly - from_gly, self.gly)
        self.fat = np.where(live, self.fat - (use - from_gly), self.fat)
        # 물: 숨·피부·땀 → 공기 수증기, 오줌 → 방광 → 지표수
        for k in np.nonzero(live)[0]:
            have = L[water_acc(k)] - self.bladder[k]
            lost = min(max(have, 0.0), (INSENSIBLE + sweat[k]) * dt * r)
            if lost > 0: L.transfer(water_acc(k), air.account('vapor'), lost); air.add_mass(X[k], 'vapor', lost)
            have -= lost
            self.bladder[k] += min(max(have, 0.0), (URINE_MIN + max(0.0, have - WATER0) / URINE_TAU) * dt * r)
            if self.bladder[k] >= BLADDER: self._void(k, X[k])
        for k in np.nonzero(live)[0]: air.add_heat(X[k], float(dry[k]) * dt)
        # 졸림과 잠
        self.S = np.where(live & self.asleep, self.S * np.exp(-dt * r / TAU_SLEEP), np.where(live, 1 - (1 - self.S) * np.exp(-dt * r / TAU_WAKE), self.S))
        lying = np.array([w.lying(k) for k in range(n)], bool)
        self.lie_t = np.where(lying & live & ~self.asleep, self.lie_t + dt, 0.0)
        ears = w.acoustics.out
        loud = np.abs(ears).reshape(n, -1).max(1) > LOUD if ears is not None and len(ears) == n else np.zeros(n, bool)
        uneasy = (self.T < COMFORT[0]) | (self.T > COMFORT[1]) | loud
        asleep0 = self.asleep.copy()
        self.asleep = live & np.where(self.asleep, lying & (self.S >= S_WAKE) & ~uneasy, lying & (self.lie_t >= LATENCY) & (self.S > S_SLEEP) & ~uneasy)
        # 의식·죽음
        self.hot = np.where(self.T > HOT_DEAD, self.hot + dt, 0.0)
        dry_frac = self.deficit() / MASS
        dead = self.dead | (self.gly + self.fat <= 0) | (dry_frac >= DEAD_DRY) | (self.T < COLD_DEAD) | (self.hot >= HOT_TIME)
        out = dead | (self.T < COLD_OUT) | (self.T > HOT_OUT)
        limp, was = out | self.asleep, self.out | asleep0
        for k in np.nonzero(limp & ~was)[0]:
            w.core.set_limp(int(k), True)
            for h in range(2): w.core.release(int(k), h)
        for k in np.nonzero(~limp & was)[0]: w.core.set_limp(int(k), False)
        self.dead, self.out = dead, out; cap = self.cap()
        for k in np.nonzero(cap != self.vcap)[0]: w.core.set_vmax(int(k), float(min(cap[k], bs.RUN)))   # 자세·물속 상한은 그 경로가 이 상한을 함께 건다
        self.vcap = cap
        self.sig = self.signals()

    def cap(self):
        """개체별 걷기 속도 상한(물을 7% 넘게 잃으면 걷기 1.4 m/s, 아니면 inf)."""
        return np.where(self.deficit() / MASS > WEAK, bs.WALK, np.inf) if len(self.T) else np.zeros(0)

    def _void(self, k, x):
        w = self.w; amt = float(self.bladder[k]); self.bladder[k] = 0.0
        wat = w.bodywater._water_at(x)
        if wat is not None: wat.surf.add(x[0], x[1], amt, water_acc(k))
        else: w.ledger.transfer(water_acc(k), w.air.account('vapor'), amt); w.air.add_mass(x, 'vapor', amt)

    # ---- 저장 ----
    def state(self):
        self.collect()
        return dict(rate=self.rate, vcap=self.vcap.copy(), **{f: getattr(self, f).copy() for f in FIELDS})

    def load(self, st):
        self.rate = float(st.get('rate', 1.0))
        for f in FIELDS: setattr(self, f, np.asarray(st[f], bool if f in BOOL else float).copy())
        self.sig = self.signals(); self.vcap = np.asarray(st['vcap'], float).copy()
