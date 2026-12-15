"""B→C 계약 v1(B_REQUIREMENTS 6절 BI1~BI3, ARCHITECTURE 15.5절). 개체마다 고정 배치 구조체 하나, [개체 수] 배열로 주고받는다.
정답 차단: 물체 ID·세계 좌표·재료 이름·다른 개체 상태가 어떤 필드에도 없다(이름 조각 검사 FORBIDDEN, 값은 몸 기준).
비정상 행동(유한하지 않음·범위 밖·버전 다름)은 거부하고 그 틱은 가만히(영 명령, 쥐기 유지), 다음 관측의 rejected에 1을 준다."""
import numpy as np
from ..i_interface import body_spec as bs

VERSION = 5                                                                   # 2: 고개 좌우 gaze_yaw(행동·고유 감각, A125), 3: 입 촉각(mouth 2 → 5, A127), 4: body 8 → 10(숨참·잃은 피, 아픔에서 잃은 피를 뺌, A155), 5: body 11(어지러움, A160)
BANDS = 40
PROPRIO = [('torso_vel', 3), ('posture', 1), ('elbow', 2), ('hand_pos', 6), ('hand_q', 8), ('hand_vel', 6), ('grip', 2), ('grip_force', 6),
           ('saturated', 2), ('water', 2), ('gaze', 1), ('gaze_yaw', 1), ('l2_active', 1)]   # 고유 감각 41(몸통·손 기준)
N_PROPRIO = sum(m for _, m in PROPRIO)
OBS = np.dtype([
    ('version', '<u2'), ('tick', '<i8'), ('rejected', '<u1'),                 # rejected: 바로 앞 행동을 거부했다(BI3)
    ('vision', '<u1', (bs.CAMERA['res'], bs.CAMERA['res'], 3)),               # 눈 영상(기본 사양 한 눈). 자거나 죽으면 0(눈 감음)
    ('hearing', '<f4', (2, BANDS)),                                           # 두 귀 달팽이관 대역 세기(지난 25 ms, Pa²)
    ('touch', '<f4', (bs.TOUCH_CELLS, 3)),                                    # 칸마다 압력 Pa, 미끄러짐(접선 힘) N, 온도 K
    ('proprio', '<f4', N_PROPRIO),
    ('body', '<f4', 11),                                                      # 몸 안: 배고픔, 목마름, 체온 K, 졸림, 피로(팔·다리), 아픔, 깨어 있음, 살아 있음, 숨참, 잃은 피(A155), 어지러움(A160)
    ('chem', '<f4', 8),                                                       # 냄새 4(썩는·익는·몸·풀) + 맛 4(단·신·쓴·감칠), ln(1 + 농도 / 문턱)
    ('air', '<f4', 3),                                                        # 피부·숨으로 느끼는 공기: 온도 K, 연기 kg/m³, 산소 몫
    ('mouth', '<f4', 5),                                                      # 이 틱에 입에 든 질량, 그 물 kg(먹기·마시기), 입술 닿음(0·1), 닿은 것 온도 K, 문 이가 들어간 깊이 m(A127)
])
# 사양 '낮음'(B_REQUIREMENTS 3절): 한 눈 64², 한 귀(8 kHz: 4 kHz 밑 대역만), 손만 24칸 압력, 냄새·맛 없음. 같은 세계 감각을 B가 줄인다
BANDS_LOW = int((np.geomspace(100, 7000, BANDS + 1)[1:] < 4000).sum())      # 100 Hz~7 kHz 로그 40대역 가운데 위 가장자리가 4 kHz 밑인 것
OBS_LOW = np.dtype([
    ('version', '<u2'), ('tick', '<i8'), ('rejected', '<u1'),
    ('vision', '<u1', (64, 64, 3)), ('hearing', '<f4', (1, BANDS_LOW)), ('touch', '<f4', (24, 1)),
    ('proprio', '<f4', N_PROPRIO), ('body', '<f4', 11), ('air', '<f4', 3), ('mouth', '<f4', 5),
])


# 사양 '사람'(B_REQUIREMENTS 3절): 두 눈(6.4 cm) 넓은 시야 256²(2.0 rad) + 가운데 오목 128²(0.3 rad), 두 귀 32 kHz(기본 대역 간격으로 14.7 kHz까지 47대역),
# 촉각 384칸 × 압력·미끄러짐·온도·진동, 근육 긴장. 냄새·맛은 기본과 같다(shortcut: 8 + 6 통로가 아니라 A가 만드는 4 + 4, A117)
BANDS_HUMAN = 47
EDGES_HUMAN = 100 * 70 ** (np.arange(BANDS_HUMAN + 1) / BANDS)              # 기본 40대역(100 Hz~7 kHz 로그)의 가장자리를 그대로 이어 간다
OBS_HUMAN = np.dtype([
    ('version', '<u2'), ('tick', '<i8'), ('rejected', '<u1'),
    ('vision', '<u1', (2, bs.HUMAN['res'], bs.HUMAN['res'], 3)),             # 왼·오른 넓은 시야
    ('fovea', '<u1', (2, bs.HUMAN['res'] // 2, bs.HUMAN['res'] // 2, 3)),    # 왼·오른 가운데 오목
    ('hearing', '<f4', (2, BANDS_HUMAN)),
    ('touch', '<f4', (bs.TOUCH_FINE, 4)),                                     # 칸마다 압력 Pa, 미끄러짐 N, 온도 K, 진동(닿은 상대 속도 2차 차분 실효값, m/s, 100~250 Hz)
    ('proprio', '<f4', N_PROPRIO),
    ('tension', '<f4', (2, 2)),                                               # 손마다 근육 긴장: 구동 힘 N, 손목 토크 N·m
    ('body', '<f4', 11), ('chem', '<f4', 8), ('air', '<f4', 3), ('mouth', '<f4', 5),
])


def obs_dtype(spec='basic'):
    return {'basic': OBS, 'low': OBS_LOW, 'human': OBS_HUMAN}[spec]


L2_NONE, L2_STOP, L2_MAX = 0, 5, 5                                    # 1~4 동작(b_body/l2.py), 5 하던 동작 멈추기(그 틱부터 L1 손 명령을 따른다)
ACT = np.dtype([
    ('version', '<u2'), ('tick', '<i8'),
    ('torso', '<f4', 3),                                                      # 걷기 vx vy(몸 기준 m/s), 돌기 rad/s
    ('hand_x', '<f4', (2, 3)), ('hand_q', '<f4', (2, 4)), ('hand_v', '<f4', (2, 3)), ('stiff', '<f4', 2), ('ff', '<f4', (2, 3)),   # 손 L1(몸통 기준)
    ('grip', '<i1', 2),                                                       # 손마다 0 그대로, 1 쥐기, 2 놓기
    ('l2', '<u1'), ('l2_hand', '<u1'), ('l2_args', '<f4', 16),               # L2 동작 형태(0 없음, 1 휘두르기, 2 누르며 움직이기, 3 감기, 4 던지기: b_body/l2.py), 손 0 왼쪽·1 오른쪽
    ('voice', '<f4', 7),                                                      # 조음 매개변수(BD5, b_body/voice.py): f0 Hz, 크기 dB SPL(1 m, 0 = 조용), 유성 몫, F1, F2, F3, 마찰 대역 Hz
    ('gaze', '<f4'), ('posture', '<u1'), ('eat', '<u1'),                      # 고개 숙임 rad, 자세 0 서기·1 쪼그리기·2 눕기, 먹기·마시기
    ('gaze_yaw', '<f4'),                                                      # 고개 좌우 rad(+ 왼쪽, ±1.3, A125)
])
FORBIDDEN = ('id', 'object', 'material', 'world', 'global')


def still(n):
    """가만히: 손 강성 0, 쥐기 유지."""
    a = np.zeros(n, ACT); a['version'] = VERSION; a['hand_q'][..., 0] = 1.0; return a
