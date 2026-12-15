"""생리 최소판(B BP1~BP3·BP4 졸림·BP6 죽음 판정, ARCHITECTURE 15절): 물리 프로세스에서 개체 배열로 1초마다 돈다. 숫자의 출처는 B_REQUIREMENTS 5절.
- 에너지(BP1): 먹은 것은 위에 들어가 반감 2시간으로 흡수된다. 먹은 에너지의 sda 몫(재료 food.sda, A138)은 소화 비용으로 흡수를 따라 몸 열이 된다. 흡수한 에너지는 글리코겐(최대 8.5 MJ)에, 넘치면 지방에 쌓인다.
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
- physio_rate(사용자 결정 2026-11-30, A140에서 세계의 생활 시계 배율로 넓힘): 저장 에너지 쓰기·흡수·물 잃음·졸림이 그 배로 빨라진다. 열 내기·열 잃음(물리)과 먹은 에너지·질량은 그대로다.
shortcut: 지방·글리코겐 질량은 장부에 없다(에너지로만 센다, 몸 질량은 그대로 60 kg). 위에서 흡수한 마른 몫은 그때 공기의 생성 기체로 나간다(숨·똥을 나누지 않고 산소를 쓰지 않는다).
  물에 잃는 열도 공기 칸으로 간다(물 온도 배열이 없어 물 온도 = 공기 온도). 불 복사는 받는다(A118, c_chem/fire `_warm_agents`). 습도·옷·햇빛·데운 돌의 복사가 체온에 없다.
- 식중독(A120): 썩은 것의 독성이 아픔·토하기·설사(물 잃음)가 된다(아래 TOX_ 상수).
  한 마디 체온이라 찬물에서 식는 속도는 어림이다(미검증). 정확도가 필요해지면 속·겉 두 마디 모형으로 바꾼다."""
import numpy as np
from ..i_interface import body_spec as bs
from ..m_matter import materials

MASS = 60.0
BMR = 77.0                          # W, Schofield 남자 18~30세 60 kg
EFF = 0.24                          # 근육 효율(델타 효율)
WALK_COST, RUN_COST, RUN_V = 1.9, 4.2, 2.0   # 순 대사 J/kg/m(걷기·달리기, 사전 지식 어림), 달리기로 보는 속도 m/s
DIR_COST = dict(walk=(2.0, 3.0), run=(1.35, 1.35))   # 같은 거리 순 대사의 앞 대비 배(뒤, 옆), A153: 뒷걸음 평지 +100 %(Minetti·Ardigò), 옆걸음 3배 넘게(Handford·Srinivasan 2014), 뒤로 달리기 +35 %. 옆으로 달리기는 자료가 없어 뒤로 달리기와 같게 둔다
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
FIELDS = ('gut_E', 'gut_w', 'gly', 'fat', 'T', 'S', 'bladder', 'hot', 'wk0', 'wk1', 'x', 'y', 'lie_t', 'Wp0', 'Wp1', 'inj_t', 'inj0', 'inj1', 'blood', 'bleed', 'rad', 'gut_tox', 'inc', 'tox', 'vomit_t', 'gut_H', 'Wl', 'ex', 'bruise_t', 'dead', 'out', 'asleep')   # Wl: 다리 W'(A155), ex: 숨참(A155), bruise_t: 몸통 멍(A154). gut_H: 위에 든 소화 비용 J(A138). rad: 지난 1초에 받은 불 복사 J(c_chem/fire, A118)
# 피로(BM5, 임계 일률 모형): 팔마다 임계 일률 CP를 넘게 쓰면 무산소 저장 W'가 줄고, 밑이면 반감 30초로 돌아온다. 손 힘·일률 상한 = 0.5 + 0.5 × W'/W'최대
#   (최대 일률 500 W로 30초면 상한 50%: 윈게이트 피로 지수 40~60%, 3분이면 거의 다 돌아온다. 값은 어림·미검증).
# 부상(BP5·BM6): 몸에 온 충돌(동물 부상 모형과 같은 꼴: 둔기 E / (치사 4 J/kg × 몸통 60 kg) 또는 E / 50 J(팔), 날·끝은 관통 깊이 / 급소 깊이, 둘 중 큰 쪽)과
#   손 칸 화상(Henriques 1947 Arrhenius 적분 Ω, Ω = 1이면 손 부상 1). 다친 팔은 상한 × (1 − (부상 − 0.1) / 0.9)(멍 0.1까지는 그대로). 찔린 몸통은 피를 흘리고(출혈률 BLEED × 부상², A156, 시상수 5분에 멎는다)
#   몸통 부상 + 잃은 피 ≥ 1이면 죽는다. 부상은 시상수 3일로 낫는다(physio_rate 배). 아픔 신호 = 가장 큰 부상(몸통은 부상 + 멍). 몸통 둔기 한 번이 BRUISE_T 밑이면 멍이다(아프지만 죽음에 더하지 않는다, A154). 잃은 피는 아픔이 아니라 따로 느낀다(A155).
CP, WP_MAX, WP_TAU = 100.0, 12e3, 30.0 / np.log(2)
ARM_J, VITAL_T, VITAL_ARM, BLEED, CLOT_TAU, HEAL_TAU = 50.0, 0.35 * 0.36, 0.35 * 0.08, 0.03, 300.0, 3 * 86400.0
# 팔: 50 J이면 부상 1(아래팔 골절 에너지 수십 J 어림·미검증. 4 J/kg × 4 kg = 16 J로 두었더니 돌을 쥐고 던지기만 해도 팔이 다쳤다: EXP07)
BRUISE_T = 0.25                    # 몸통 둔기 한 번이 이보다 작으면 멍: 아프지만 죽음에 더하지 않는다(A154: 1.4 m/s로 걷던 몸 전체 운동 에너지 59 J = 0.25. 통나무에 거듭 부딪혀 쌓여 죽었다)
PART_M = (MASS, bs.UPPER['mass'] + bs.FORE['mass'] + bs.HAND['mass'])   # kg: 부딪친 몸 쪽 질량(몸통 = 몸 전체, 팔 = 팔 하나, A154)
# 숨참·다리 피로·잃은 피(A155, human-mind 후속 6·7). 값은 어림(검색 요약 수준, 원문 표 미확인):
#   숨참 = 순 대사(걷기 + 손) / P_MAX를 시상수 EX_TAU로 따라간 값(0~1). P_MAX = 최대 산소 섭취 45 − 쉼 3.5 mL/kg/min × 60 kg × 20.1 kJ/L(훈련 안 한 젊은 남자 어림),
#   EX_TAU = 산소 섭취 반응 시상수(중간 강도 20~35 s).
#   다리 W'(몸 전체 임계 속도 모형): 걷기 순 대사가 CP_LEG(임계 속도 CS 3.0 m/s로 앞으로 달리는 일률)를 넘으면 W'가 줄고(최대 = 달리기 비용 × D' 80 m:
#   여가 주자 3분 전력 시험 75~87 m), 밑이면 Skiba(2012) 시상수 546·exp(−0.01·(CP − P)·효율) + 316 s로 돌아온다. 걷기 상한 = CS + (달리기 − CS) × W'/최대.
#   잃은 피: blood 1 = 죽는 양(혈액량 약 40 %, ATLS 4등급). 0.75(30 %, 3등급: 혼란·저혈압)부터 달리지 못하고(걷기 상한), 0.9부터 의식을 잃는다.
P_MAX, EX_TAU = 41.5e-3 / 60 * MASS * 20.1e3, 30.0
CS = 3.0; CP_LEG = MASS * RUN_COST * CS; WL_MAX = MASS * RUN_COST * 80.0
BLOOD_WEAK, BLOOD_OUT = 0.75, 0.9
ACUTE = 60.0                       # 도: 이보다 무딘 날각은 찌르지 못한다(관통 모형은 90° 모서리도 끝으로 봐서 상자 돌·단 벽 모서리에 손·팔이 '찔렸다': EXP07)
BRUISE = 0.1                       # 팔 부상이 이보다 작으면(멍) 힘이 줄지 않는다(아픔은 있다): 돌을 쥐다 손에 2.5 J 부딪친 것으로 힘이 5% 줄어 EXP07 사냥이 빗나갔다
BURN_A, BURN_EaR, BURN_T = 3.1e98, 6.28e5 / 8.314, K0 + 44.0      # Henriques: Ω̇ = A exp(−Ea/RT), 44 °C 밑은 0
BOOL = ('dead', 'out', 'asleep')
# 어지러움(A160): 느끼는 회전 = 머리 회전의 고역 통과(반고리관 + 속도 저장, 시상수 TAU_SPIN). 어지러움 = 느낌과 실제의 어긋남 = 머리 각속도(세계 기준 벡터)의
#   TAU_SPIN 저역 통과. 한 번 휙 돌리면(90°) 0.1 rad/s 남짓, 제자리에서 계속 돌면 쌓이고 멈춘 뒤 TAU_SPIN으로 가라앉는다(돈 뒤 어지럼). 앞뒤로 흔들기는 서로 지운다.
TAU_SPIN = 16.0                     # s: 회전 지각이 사라지는 시상수 15.8 s(말초 7.3 + 중추 7.7), 속도 저장 15~20 s
SPIN_FULL = 2.0                     # rad/s: 어지러움 1. Bárány 의자 20초 10바퀴(π rad/s)면 π(1 − e^(−20/16)) ≈ 2.2
# 식중독(A120): 먹은 독성(먹은 질량 kg × 썩음 정도 r, A103)이 위(gut_tox) → 잠복(inc) → 몸의 독성 부하(tox)로 시상수 TOX_STAGE씩 두 단계를 거치고
#   (평균 잠복 2 × 5 = 10시간, 처음 몇 시간은 거의 아프지 않다: 고기 식중독 웰치균 6~24시간, 살모넬라 6~72시간. 한 단계만 두니 먹자마자 아프기 시작했다),
#   TOX_CLEAR로 빠진다(1~3일 앓는다: 어림). 아픔 = tox / TOX_SEVERE(1에서 자름, 부상과 큰 쪽).
#   tox가 TOX_SEVERE의 VOMIT_AT 몫을 넘고 위에 VOMIT_MIN 넘게 들었으면 토한다(VOMIT_GAP마다 한 번 넘지 않게): 위에 든 먹은 것·에너지를 잃는다.
#   독성은 그대로 남는다(앓기 시작한 뒤 토해도 낫지 않는다. 처음 판은 안 든 독성까지 버려 한 끼로는 심하게 앓지 못했다).
#   설사는 아픔 × DIARRHEA kg/s로 몸 물을 잃는다(오줌 길로 나간다). 독성 자체로는 죽지 않는다(죽음은 물 잃음·굶음으로).
TOX_STAGE, TOX_CLEAR = 5 * 3600.0, 24 * 3600.0
TOX_SEVERE, VOMIT_AT, VOMIT_GAP, VOMIT_MIN = 0.02, 0.3, 1800.0, 0.005       # kg·r: 다 썩은 고기 약 30 g이면 심하게 앓는다(어림·미검증)
DIARRHEA = 2.0 / 86400                                     # kg/s: 심한 설사 하루 약 2 L(어림)


def water_acc(k): return ('body', 'water', int(k))
def food_acc(k): return ('body', 'food', int(k))


def walk_power(dx, dy, q, dt):
    """걷기 순 대사 W: 수평으로 간 (dx, dy) m(dt s 동안), 몸통 자세 q (w, x, y, z). 같은 거리라도 뒤·옆은 DIR_COST배(A153).
    방향은 간 쪽과 지금 몸통 앞(서 있는 몸통이라 z축 둘레 각) 사이 각. shortcut: dt 안에 돌면 끝의 앞을 쓴다, 걸으며 자주 돌아 비용이 틀어지면 제어 틱마다 쌓는다."""
    v = np.hypot(dx, dy) / dt; run = v > RUN_V
    hd = np.arctan2(dy, dx) - 2 * np.arctan2(q[:, 3], q[:, 0]); c, s = np.cos(hd), np.sin(hd)
    kb = np.where(run, DIR_COST['run'][0], DIR_COST['walk'][0]); ks = np.where(run, DIR_COST['run'][1], DIR_COST['walk'][1])
    return MASS * np.where(run, RUN_COST, WALK_COST) * v * (v > 0.05) * (np.maximum(c, 0) ** 2 + kb * np.maximum(-c, 0) ** 2 + ks * s * s)


def _qmul(a, b):
    """쿼터니언 곱 (n, 4)(w, x, y, z)."""
    aw, ax, ay, az = a.T; bw, bx, by, bz = b.T
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw], 1)


class Physiology:
    def __init__(self, world, rate=1.0):
        self.w = world; self.rate = float(rate)
        for f in FIELDS: setattr(self, f, np.zeros(0, bool if f in BOOL else float))
        self.sig = np.zeros((0, 11), np.float32); self.vcap = np.zeros(0); self.q_rad = np.zeros(0)      # vcap: 코어에 건 생리 속도 상한(바뀔 때만 건다)
        self.spin = np.zeros((0, 3)); self.hq = np.zeros((0, 4))           # 어지러움(A160): 머리 각속도 저역 통과 rad/s, 직전 제어 틱 머리 자세(0이면 아직 없음)
        self.log = []                                                          # 부상 기록: (틱, 개체, 부위(−1 몸통, 0·1 팔), 둔기·날, E, 부상)

    # ---- 개체 늘고 줄기 ----
    def add(self, k, x, y, fund=None):
        """개체 k를 만들 때: 배부르지도 고프지도 않은 쉰 어른(글리코겐 가득, 위 빔, 37 °C, 졸림 0). 몸 물 계정을 연다(몸과 함께 생긴다).
        fund: 세계가 돈 뒤 들어오는 사람(보충, A135)의 몸 물을 가져올 계정(장부 재고는 세계를 만들 때만 새로 생긴다)."""
        L = self.w.ledger
        if water_acc(k) not in L.index:
            if fund is None: L.open(water_acc(k), WATER0)
            else: L.open(water_acc(k)); L.transfer(fund, water_acc(k), WATER0)
        if food_acc(k) not in L.index: L.open(food_acc(k), 0.0)
        init = dict(gly=GLY_MAX, fat=FAT0, T=T_SET, x=x, y=y, Wp0=WP_MAX, Wp1=WP_MAX, Wl=WL_MAX)
        for f in FIELDS: setattr(self, f, np.append(getattr(self, f), init.get(f, 0)).astype(bool if f in BOOL else float))
        self.spin = np.vstack([self.spin, np.zeros(3)]); self.hq = np.vstack([self.hq, np.zeros(4)])
        self.sig = self.signals(); self.vcap = np.append(self.vcap, self.cap()[-1])   # 처음 상한(쉰 다리 = 달리기): 바뀔 때만 코어에 건다

    def pop(self): self.remove(len(self.T) - 1)

    def remove(self, k):
        """개체 k가 빠졌다(뒤 번호가 당겨진다)."""
        for f in FIELDS: setattr(self, f, np.delete(getattr(self, f), k))
        self.sig = np.delete(self.sig, k, axis=0); self.vcap = np.delete(self.vcap, k); self.spin = np.delete(self.spin, k, axis=0); self.hq = np.delete(self.hq, k, axis=0)

    def ingest(self, k, water, energy, tox=0.0, sda=0.0):
        """먹기(A103)가 한 입마다 부른다: 위에 든 물(kg)·에너지(J)·독성(kg·r, A120). 질량은 이미 ('body', 'food', k) 계정에 있다.
        sda: 소화 비용 몫(A138, 재료 food.sda). 그 몫은 저장으로 가지 않고 흡수되는 동안 몸 열이 된다(식이 열 생성)."""
        self.gut_w[k] += water; self.gut_E[k] += energy * (1 - sda); self.gut_H[k] += energy * sda; self.gut_tox[k] += tox

    # ---- 신호 ----
    def deficit(self):
        """잃은 물 kg(양수 = 모자람)."""
        L = self.w.ledger
        return WATER0 - np.array([L[water_acc(k)] for k in range(len(self.T))]) + self.bladder

    def signals(self):
        """몸 안 신호 (n, 11): 배고픔, 목마름, 체온 K, 졸림, 피로, 아픔, 깨어 있음(의식), 살아 있음, 숨참, 잃은 피(A155), 어지러움(A160)."""
        n = len(self.T); s = np.zeros((n, 11), np.float32)
        if not n: return s
        s[:, 0] = np.clip(1 - (self.gut_E + self.gly) / (GUT_FULL + GLY_MAX), 0, 1)
        s[:, 1] = np.clip(self.deficit() / (WEAK * MASS), 0, 1); s[:, 2] = self.T; s[:, 3] = self.S
        s[:, 4] = 1 - np.minimum(np.minimum(self.Wp0, self.Wp1) / WP_MAX, self.Wl / WL_MAX); s[:, 5] = np.clip(np.maximum.reduce([self.inj_t + self.bruise_t, self.inj0, self.inj1, self.tox / TOX_SEVERE]), 0, 1)   # 피로(팔·다리 W'), 아픔(부상·식중독)
        s[:, 6] = ~(self.out | self.asleep); s[:, 7] = ~self.dead          # 깨어 있음: 의식이 있고 자지 않는다
        s[:, 8] = np.clip(self.ex, 0, 1); s[:, 9] = np.clip(self.blood, 0, 1); s[:, 10] = np.clip(np.linalg.norm(self.spin, axis=1) / SPIN_FULL, 0, 1)
        return s

    # ---- 진행 ----
    def collect(self):
        """손이 한 일을 코어에서 꺼내 쌓는다(저장 전에도 부른다: 코어 누적값을 비워 스냅숏이 Python 쪽만 갖게)."""
        if len(self.T): W = self.w.core.take_work(); self.wk0 += W[:, 0]; self.wk1 += W[:, 1]

    def consume(self, rows):
        """충돌 사건(코어 30열)에서 몸이 다친다(동물 부상 모형과 같은 꼴, g_ecology/animals.py)."""
        w = self.w; mat = materials.get('flesh'); part = {}
        for k, a in enumerate(w.agents):
            part[a['torso']] = (k, -1)
            for h in range(2):
                for b in (a['upper'][h], a['fore'][h], a['hand'][h]): part[b] = (k, h)
        for r in rows:
            a, b = int(r[2]), int(r[3])
            for me, other in ((a, b), (b, a)):
                if me not in part or not r[10] > 0: continue
                k, h = part[me]
                if self.dead[k] or other in part and part[other][0] == k: continue
                mo = w.reduced_mass(a, b); mu = 1 / (1 / mo + 1 / PART_M[h >= 0]) if mo > 0 else 0.0   # 몸 쪽은 무한 질량이 아니다(A154: 1.3 t 바위에 0.7 m/s로 걸어 들어가 죽었다)
                E = 0.5 * mu * r[10] ** 2; n_in = np.asarray(r[7:10]) * (1 if me == b else -1)
                d = w.animals._penetrate(other, E, n_in, mat) if self._acute(other, n_in) else 0.0
                sharp = d / (VITAL_T if h < 0 else VITAL_ARM) if d > 2e-3 else 0.0
                blunt = E / (mat['blunt_lethal'] * MASS) if h < 0 else E / ARM_J
                if sharp < 1e-3 and blunt < 0.05: continue                     # 가벼운 닿음은 다치지 않는다(동물과 같은 문턱)
                hurt, kind = (sharp, 'sharp') if sharp >= blunt else (blunt, 'blunt')   # 무거운 물체의 모서리는 찢으면서 둔하게도 친다: 큰 쪽(동물 모형은 날이면 날만 센다)
                if h < 0:
                    if kind == 'blunt' and hurt < BRUISE_T: self.bruise_t[k] += hurt
                    else: self.inj_t[k] += hurt
                    if sharp >= 1e-3: self.bleed[k] += BLEED * sharp ** 2   # A156: 출혈률은 깊이의 제곱(얕은 찔림 0.1은 잃은 피 0.09, 0.33이면 죽는 양)
                else: getattr(self, f'inj{h}')[k] += hurt
                self.log.append((w.clock.tick, k, h, kind, float(E), float(hurt)))

    def _acute(self, body, n_in):
        """닿은 쪽 날·끝이 예리한가: 3 mm 들어간 단면의 날 폭 W로 본 날각 2·atan(W / 6 mm)이 ACUTE 밑(칼 약 11°). 90° 모서리(상자 돌·단 벽)는 둔기다."""
        w = self.w; o = w.body_obj.get(body)
        if o is None or 'V' not in w.geom.get(o): return False
        from ..s_solids.cutting import tool_contact
        from ..s_solids.section import edges
        g = w.geom.get(o)
        if 'E' not in g: g['E'] = edges(g['F'])
        Wd = tool_contact(w.mesh_world(o)[0], g['E'], np.asarray(n_in, float), depth=3e-3)[3]
        return 2 * np.degrees(np.arctan(Wd / 6e-3)) < ACUTE

    def turn(self, dt):
        """제어 틱마다: 머리 자세(몸통 × 고개 좌우 × 숙임)의 변화로 세계 기준 머리 각속도를 재어 어지러움 저역 통과에 넣는다(A160)."""
        w = self.w; n = len(w.agents)
        if not n: return
        if not hasattr(w, '_torso_ids') or len(w._torso_ids) != n: w._torso_ids = np.array([a['torso'] for a in w.agents], np.uint32)
        q = w.core.poses64(w._torso_ids)[:, 3:7]
        for ang, ax in ((w.gaze_yaw, 3), (w.gaze, 2)):                     # 몸통 z축 둘레 좌우, 돈 고개의 y축 둘레 숙임(eye_pose와 같은 순서)
            r = np.zeros((n, 4)); r[:, 0] = np.cos(ang / 2); r[:, ax] = np.sin(ang / 2); q = _qmul(q, r)
        ok = np.abs(self.hq).sum(1) > 0
        d = _qmul(q, self.hq * [1, -1, -1, -1]); d *= np.where(d[:, :1] < 0, -1, 1)   # 세계 기준 회전 q·hq⁻¹, 짧은 쪽
        v = np.linalg.norm(d[:, 1:], axis=1); ang = 2 * np.arctan2(v, d[:, 0])
        om = np.where(ok[:, None], d[:, 1:] * (ang / np.maximum(v, 1e-12) / dt)[:, None], 0.0)
        a = np.exp(-dt / TAU_SPIN); self.spin = self.spin * a + (1 - a) * om; self.hq = q

    def tick(self, cut):
        if len(self.T): self.step(PERIOD * 0.002)

    def step(self, dt):
        w = self.w; L = w.ledger; n = len(self.T); r = self.rate
        self.collect()
        Xq = w.core.poses64(np.array([a['torso'] for a in w.agents], np.uint32)); X = Xq[:, :3]
        live = ~self.dead
        # 걷기: 1초 동안 수평으로 간 거리
        dx, dy = X[:, 0] - self.x, X[:, 1] - self.y; d = np.hypot(dx, dy); self.x, self.y = X[:, 0].copy(), X[:, 1].copy()
        v = d / dt; walk = walk_power(dx, dy, Xq[:, 3:7], dt)
        P_arm = np.stack([self.wk0, self.wk1], 1) / dt; hand = P_arm.sum(1) / EFF; self.wk0[:] = 0.0; self.wk1[:] = 0.0
        # 피로(팔마다 W', 빠른 과정이라 physio_rate를 곱하지 않는다)와 손 화상, 부상 낫기·피
        t = w.last_touch
        for h in range(2):
            Wp = getattr(self, f'Wp{h}'); P = P_arm[:, h]
            setattr(self, f'Wp{h}', np.where(P > CP, np.maximum(0.0, Wp - (P - CP) * dt), WP_MAX - (WP_MAX - Wp) * np.exp(-dt / WP_TAU)))
            if t is not None and len(t) == n:
                c = t[:, 48 + 24 * h:72 + 24 * h].astype(float); Tc = np.where(c[..., 0] > 1e-6, c[..., 2] / np.maximum(c[..., 0], 1e-12), 0.0)
                om = np.where(Tc > BURN_T, np.exp(np.log(BURN_A) - BURN_EaR / np.maximum(Tc, 1.0)), 0.0).max(1) * dt   # 로그 공간(A = 3e98은 float32를 넘는다)   # 손 칸 가운데 가장 뜨거운 것(shortcut: 마지막 제어 틱 접촉을 1초 동안으로 본다)
                setattr(self, f'inj{h}', getattr(self, f'inj{h}') + np.where(live, om, 0.0))
        tau = 546 * np.exp(-0.01 * np.maximum(CP_LEG - walk, 0) * EFF) + 316   # 다리 W'(A155)
        self.Wl = np.where(walk > CP_LEG, np.maximum(0.0, self.Wl - (walk - CP_LEG) * dt), WL_MAX - (WL_MAX - self.Wl) * np.exp(-dt / tau))
        self.ex = (walk + hand) / P_MAX + (self.ex - (walk + hand) / P_MAX) * np.exp(-dt / EX_TAU)
        heal = np.exp(-dt * r / HEAL_TAU); self.inj_t *= heal; self.bruise_t *= heal; self.inj0 *= heal; self.inj1 *= heal
        self.blood = self.blood * heal + self.bleed * dt; self.bleed *= np.exp(-dt / CLOT_TAU)   # 잃은 피도 낫기 시상수로 다시 찬다(A155, 혈장 1~2일·적혈구 몇 주의 어림)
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
        self.q_rad = self.rad / dt; self.rad[:] = 0.0                        # 불 복사(A118, W): 불 주기마다 쌓인 것
        f = 1 - 0.5 ** (dt * r / GUT_HALF)                                  # 위 흡수 몫(반감, 배율)
        sda = np.where(live, f * self.gut_H, 0.0); self.gut_H -= sda         # 소화 비용(A138): 흡수를 따라 몸 열로
        heat_in = BMR + walk + hand * (1 - EFF) + shiver + self.q_rad + sda / dt   # 몸 안에서 열이 되는 몫(기계 일은 세계로 나갔다) + 받은 복사 + 소화 비용
        evap = (INSENSIBLE + sweat) * L_V
        self.T = np.where(live, self.T + (heat_in - dry - evap) / C_BODY * dt, self.T)
        # 에너지: 흡수(반감, 배율) → 글리코겐·지방, 쓰기
        for k in np.nonzero(live)[0]:
            m = L[food_acc(k)]
            if m <= 0: continue
            dm = f * m; dw = min(f * self.gut_w[k], dm); dE = f * self.gut_E[k]
            self.gut_w[k] -= dw; self.gut_E[k] -= dE
            L.transfer(food_acc(k), water_acc(k), dw)
            L.transfer(food_acc(k), air.account('products'), dm - dw); air.add_mass(X[k], 'products', dm - dw)
            g = min(dE, GLY_MAX - self.gly[k]); self.gly[k] += g; self.fat[k] += dE - g
        # 식중독(A120): 위 독성 → 몸 독성 부하, 빠짐, 토하기
        f_st = 1 - np.exp(-dt * r / TOX_STAGE)
        a = self.gut_tox * f_st; b = self.inc * f_st; self.gut_tox -= a; self.inc += a - b
        self.tox = self.tox * np.exp(-dt * r / TOX_CLEAR) + b
        sick = np.where(live, np.clip(self.tox / TOX_SEVERE, 0, 1), 0.0); self.vomit_t = np.maximum(0.0, self.vomit_t - dt)
        for k in np.nonzero(live & (self.tox > VOMIT_AT * TOX_SEVERE) & (self.vomit_t <= 0))[0]:
            if L[food_acc(k)] > VOMIT_MIN: self._vomit(k, X[k])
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
            self.bladder[k] += min(max(have, 0.0), (URINE_MIN + max(0.0, have - WATER0) / URINE_TAU + DIARRHEA * sick[k]) * dt * r)   # 설사는 오줌 길로(A120)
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
        dead = self.dead | (self.gly + self.fat <= 0) | (dry_frac >= DEAD_DRY) | (self.T < COLD_DEAD) | (self.hot >= HOT_TIME) | (self.inj_t + self.blood >= 1)
        out = dead | (self.T < COLD_OUT) | (self.T > HOT_OUT) | (self.blood >= BLOOD_OUT)
        limp, was = out | self.asleep, self.out | asleep0
        for k in np.nonzero(limp & ~was)[0]:
            w.core.set_limp(int(k), True)
            for h in range(2): w.core.release(int(k), h)
        for k in np.nonzero(~limp & was)[0]: w.core.set_limp(int(k), False)
        self.dead, self.out = dead, out; cap = self.cap()
        for k in np.nonzero(cap != self.vcap)[0]: w.core.set_vmax(int(k), float(min(cap[k], bs.RUN)))   # 자세·물속 상한은 그 경로가 이 상한을 함께 건다
        self.vcap = cap
        for h in range(2):                                                    # 손 힘·일률 상한 = 피로 × (1 − 팔 부상)
            hc = (0.5 + 0.5 * getattr(self, f'Wp{h}') / WP_MAX) * np.clip(1 - np.maximum(0, getattr(self, f'inj{h}') - BRUISE) / (1 - BRUISE), 0, 1)
            for k in range(n): w.core.set_cap(k, h, float(hc[k]))
        self.sig = self.signals()

    def cap(self):
        """개체별 걷기 속도 상한: 물을 7 % 넘게 잃었거나 피를 BLOOD_WEAK 넘게 잃으면 걷기 1.4 m/s, 다리 W'가 줄면 CS까지(A155)."""
        if not len(self.T): return np.zeros(0)
        return np.where((self.deficit() / MASS > WEAK) | (self.blood >= BLOOD_WEAK), bs.WALK, CS + (bs.RUN - CS) * self.Wl / WL_MAX)

    def _vomit(self, k, x):
        """토하기(A120): 위에 든 것을 모두 잃는다. 물 몫은 발밑 지표수(없으면 수증기), 마른 몫은 공기 생성 기체로(흡수한 마른 몫과 같은 길)."""
        w = self.w; L = w.ledger; m = float(L[food_acc(k)]); wm = min(self.gut_w[k], m)
        if wm > 0:
            wat = w.bodywater._water_at(x)
            if wat is not None: wat.surf.add(x[0], x[1], wm, food_acc(k))
            else: L.transfer(food_acc(k), w.air.account('vapor'), wm); w.air.add_mass(x, 'vapor', wm)
        if m - wm > 0: L.transfer(food_acc(k), w.air.account('products'), m - wm); w.air.add_mass(x, 'products', m - wm)
        self.log.append((w.clock.tick, int(k), -2, 'vomit', m, float(self.gut_E[k])))   # (틱, 개체, 입, 토함, 잃은 kg, 잃은 J)
        self.gut_w[k] = 0.0; self.gut_E[k] = 0.0; self.gut_H[k] = 0.0; self.vomit_t[k] = VOMIT_GAP

    def _void(self, k, x):
        w = self.w; amt = float(self.bladder[k]); self.bladder[k] = 0.0
        wat = w.bodywater._water_at(x)
        if wat is not None: wat.surf.add(x[0], x[1], amt, water_acc(k))
        else: w.ledger.transfer(water_acc(k), w.air.account('vapor'), amt); w.air.add_mass(x, 'vapor', amt)

    # ---- 저장 ----
    def state(self):
        self.collect()
        return dict(rate=self.rate, vcap=self.vcap.copy(), spin=self.spin.copy(), hq=self.hq.copy(), sig=self.sig.copy(), **{f: getattr(self, f).copy() for f in FIELDS})   # sig: 1초마다 만든 신호(어지러움 상태는 틱마다 바뀌어 복원 때 다시 만들면 달라진다)

    def load(self, st):
        self.rate = float(st.get('rate', 1.0))
        for f in FIELDS: setattr(self, f, np.asarray(st.get(f, np.full(len(st['T']), WL_MAX if f == 'Wl' else 0.0)), bool if f in BOOL else float).copy())   # A155 전 스냅숏: 다리는 쉰 상태
        n = len(st['T']); self.spin = np.asarray(st.get('spin', np.zeros((n, 3))), float).reshape(n, 3).copy(); self.hq = np.asarray(st.get('hq', np.zeros((n, 4))), float).reshape(n, 4).copy()   # A160 전 스냅숏: 어지럽지 않음
        self.sig = np.asarray(st['sig'], np.float32).copy() if 'sig' in st and np.shape(st['sig'])[1:] == (11,) else self.signals(); self.vcap = np.asarray(st['vcap'], float).copy()
