# 정확도 목표 (확정, 2026-11-11 사용자 결정. A 등급 대상은 2026-11-12에 질량으로 좁힘)

**목표:** System B의 사람 수준 감각으로 보았을 때 현실과 구별하기 어려운 정도. AI 개체가 학습할 때 세계를 현실과 비슷하게 인식하면 충분하다.

**원칙**
- 감각에 닿는 관찰량은 사람 식별 문턱(JND)의 약 2배를 허용한다. JND는 두 자극을 나란히 비교할 때의 문턱이고, 하나만 보고 판단하는 "그럴듯함"은 더 관대하다(O'Sullivan 2003).
- 해상도·dt·접촉 강성은 이 허용치를 만족하는 **가장 싼 값**으로 고른다. 분야를 상세히 구현할수록 연산 비용이 늘고 빨리감기도 지원해야 하기 때문이다.
- 사람 문턱을 쓰는 것은 B의 감각기가 사람 수준이라는 가정에 기댄다. B 설계가 달라지면 다시 본다.
- 허용치를 바꾸는 결정은 [WORKING.md](WORKING.md)의 '큰 그림과 결정 위임'을 따른다(2026-11-20부터 Claude에게 위임). 바꾸면 근거와 날짜를 이 문서에 적는다. 시험 기준은 실행 전에 적고, 통과시키려고 숫자만 늘리지 않는다.

## 등급

| 등급 | 대상 | 허용치 |
|---|---|---|
| A 장부·재현 | 질량 장부 닫힘, 저장→복원 | 상대 1e-9, 재현은 비트 동일. **완화하지 않는다:** 오차가 누적되고, 학습 개체가 악용할 수 있으며, 맞추는 비용이 작다 |
| P 지각 | 감각에 닿는 관찰량 | 아래 P 표 |
| B 코드 검증 | 같은 모델의 해석해·독립 해 | 운용 해상도에서 해당 관찰량의 P 허용치. P에 없는 내부량은 상대 10%. 3개 이상 시험 해상도에서 관측 차수 ≥ 0.8×이론 차수 (시험에서만 돌아 운용 비용과 무관하고 구현 버그를 잡으므로 유지) |
| C 실측·문헌 비교 | 측정값·문헌값 | `|S−D| ≤ max(2·u_val, P 허용치)`, `u_val = √(u_자료² + u_입력² + u_수치²)` (ASME V&V 20) |
| D 물리 타당성 | 해석해 없는 안정성·이상 동작 | 아래 D 목록 |
| E 표현 정합 | 같은 상태를 다른 소비자(충돌·카메라·수문·관찰자)가 읽음 | 위치 1e-9 m, 방향 1e-9, 재료 일치, RGB ±1 |

**A 등급에서 뺀 양** (이유는 [REQUIREMENTS.md](REQUIREMENTS.md) 1절 D2)
- 에너지: D 기준의 '근거 없는 에너지 증가'와 지정 경로 시험(마찰→열, 연소열, 잠열: B 등급)으로 본다.
- 운동량: 닫힌 계 엔진 시험(B 등급)으로 본다.
- 원소: 반응별 질량 보존(A 등급)으로 대신한다.
- 전하: 전자기를 범위에서 빼서 대상이 없다.

**D 기준**
- 정지 관통 ≤ max(1 mm, 최소 치수 1%)
- 충돌 중 순간 관통 ≤ 최소 치수 25%이면서 20 ms 이내. 화면 한 프레임 안에 끝나면 보이지 않는다.
- 뜬 틈 ≤ 1 mm. 가려지지 않아 관통보다 엄격하다(시력 1분각은 2 m 거리에서 약 0.6 mm).
- 통과(터널링)·끼임 0, 근거 없는 에너지 증가 ≤ 계 에너지의 0.1%/모의 초. 크기와 무관하게 학습 개체가 악용할 수 있다.
- 정지 물체 이동 ≤ 1e-5 m/s, NaN 0.

## P 표

`잠정`은 2차 출처 수치라 그 분야를 작업할 때 원문을 확인하고 고정한다.

| 관찰량 | 허용치 | 사람 문턱 | 출처 |
|---|---|---|---|
| 위치·속도·궤적 | 상대 10% | 속도 5~7% | McKee 1981(재인용), MT 속도 식별 연구 |
| 가속도 (중력 상수 g는 정확값) | 상대 25% | 시각은 임의 가속도에 둔하고 1g를 강한 사전지식으로 씀 | Lacquaniti 2013, Werkhoven 1992 |
| 사건 시각 (충돌 반응·소리·빛 시작) | 지연 ≤ 50 ms | 충돌 지연 평균 ~60 ms 허용, 소리–영상 동기 +45/−125 ms | O'Sullivan 2003, ITU-R BT.1359 |
| 질량·힘 | 상대 15% | 6~10% | 손가락 힘 식별 연구 |
| 마찰·강성의 효과 | 상대 30% | 마찰 11~20%, 강성 8~22% | J R Soc Interface 2017. 학습 전이는 마찰 ±30%에서도 성립(OpenAI 2018) |
| 피부·접촉 온도 | ±1 K (잠정) | 손바닥 중립 구간 1~1.3 K, 차가움 문턱은 따뜻함의 약 절반 | Filingeri 2017 |
| 소리 레벨 / 주파수 | ±2 dB / ±0.5% (잠정) | 0.5~1 dB(미확인) / 1 kHz에서 0.2% | Moore 1974(재인용) |
| 색 | ΔE*ab ≤ 5 (잠정) | ΔE*ab ≈ 2.3 | CIE76 |
| 유체·화학·생태 결과 | 감각에 닿는 관찰량(위 행)으로 판정, 질량 장부는 A | 직접 지각 연구 없음. 액체는 실측 영상과 쌍대비교로 정성 판정 | Um 2017 |

## 함께 지킬 원칙

- **소비자 값은 실제 재료로:** 수치 접촉을 부드럽게 해서 생긴 접촉 시간·충격 파형을 소리·마모·열 계산에 그대로 쓰지 않는다. 실제 재료값(예: Hertz 접촉 시간)으로 계산한다.
- **장시간 정성 검사:** 단계마다 P 안이어도 오차는 쌓인다. 분야마다 장시간 실행 결과(쌓인 돌, 물길, 연소 지속)가 정성적으로 맞는지 보는 시험을 하나 둔다.
- **아무도 보지 않는 지역:** 관찰자·개체가 없는 지역은 P보다 거칠게 계산해도 된다(다중률). A·D와 정성 결과는 지킨다.
- **음향 방향 단서:** 두 귀 시간차 문턱 10~20 µs는 경로 차 약 7 mm에 해당해 파동 격자로는 표현할 수 없다. 귀 위치까지의 도달 시간을 기하학적으로 계산해야 한다(B의 귀 설계와 함께 정함).

## 근거 연구 요약

- **원문 확인:** O'Sullivan 2003, Peng 2018, OpenAI 2018, Lacquaniti 2013.
- **2차 출처:** 나머지(검색 요약·재인용).

| 연구 | 내용 |
|---|---|
| O'Sullivan, Dingliana, Giang, Kaiser 2003 (TOG) | 정확도보다 그럴듯함. 충돌 지연은 평균 ~60 ms까지 허용됐다. 충돌 후 빨라지는 오차가 느려지는 오차보다 덜 보이고, 회전 속도 오차는 더 관대하다. 틈이 보이는지가 중요하다. 각도 문턱은 그림으로만 제시됐다 |
| Reitsma & Pollard 2003 (TOG) | 사람 동작에서 수평 속도 오차가 수직보다 잘 보이고, 가속이 감속보다 잘 보인다 |
| Lacquaniti et al. 2013 (Front. Integr. Neurosci.) | 시각은 영상 가속도 추정이 매우 부정확하지만, 중력으로 가속되는 물체의 지각·요격은 정밀하다. 뇌는 g ≈ N(9.81, σ²) 사전분포를 쓴다는 해석이다 |
| Werkhoven, Snippe, Toet 1992 (Vision Res.) | 속도 변조 문턱 17%, 방향 9% (초록, 2차) |
| 속도 식별 | 최적 범위에서 Weber 비 5~7% (McKee 1981 재인용, PLOS ONE 2019, 1984 주변시 연구 ~6%) |
| Peng et al. 2018 (sim-to-real) | 랜덤화 범위: 링크 질량 ×[0.25, 4], 관절 감쇠 ×[0.2, 20], 퍽 질량 0.1~0.4 kg, 퍽 마찰 [0.1, 5], 퍽 감쇠 0.01~0.2 N·s/m, 제어 이득 ×[0.5, 2]. 모의 dt 0.002 s. 실제 로봇으로 전이 성공 |
| OpenAI 2018 (손 조작) | 치수 ×[0.95, 1.05], 질량 ×[0.5, 1.5], 마찰 ×[0.7, 1.3], 관절 감쇠 loguniform[0.3, 3.0], 구동 이득 loguniform[0.75, 1.5], 중력 축마다 +N(0, 0.4) m/s² |
| Sanborn, Mansinghka, Griffiths 2013 (Psych. Rev.) | 사람의 직관 물리는 잡음 섞인 뉴턴 역학(noisy Newton)으로 설명된다 |
| 촉각 | 무게 2~5%, 힘 6~10%, 강성 8~22%, 마찰 0.11(순간 변화)~0.18–0.20(표면 비교). 마찰계수보다 stick-slip이 식별을 좌우한다는 반론이 있다(eLife 2025) |
| 열 | Filingeri 2017: 손바닥 중립 구간 ~1~1.3 °C, 차가움–따뜻함 사이 ~2.3~2.5 °C |
| 청각 | 1 kHz 주파수 DL 1.8 Hz (Moore 1974), ILD 0.5~1 dB, ITD 10~20 µs, ~1500 Hz 이상에서 ITD 민감도 없음 |
| 소리–영상 동기 | ITU-R BT.1359 감지 문턱 +45 ms(소리가 앞섬) / −125 ms(늦음). 출처마다 부호 표기가 엇갈린다 |
| 색 | CIE76 ΔE*ab ≈ 2.3 = 1 JND (1차 출처 미확인) |
| 액체 | Um, Hu, Thuerey 2017: 실측 영상 기준 쌍대비교 크라우드 평가로 방법별 순위만 매김(수치 문턱 없음). 기준 영상이 있으면 평가가 일관된다 |

## 출처

- O'Sullivan 2003: http://gv2.scss.tcd.ie/cosulliv/Pubs/fidelity.pdf
- Reitsma & Pollard 2003: https://www.ri.cmu.edu/?p=8709
- Lacquaniti 2013: https://www.frontiersin.org/journals/integrative-neuroscience/articles/10.3389/fnint.2013.00101/pdf
- Werkhoven 1992: https://www.academia.edu/21209741/Visual_processing_of_optic_acceleration
- MT 속도 식별: https://pmc.ncbi.nlm.nih.gov/articles/PMC6725555
- Peng 2018: https://arxiv.org/abs/1710.06537
- OpenAI 2018: https://arxiv.org/abs/1808.00177
- Sanborn 2013: https://escholarship.org/uc/item/1t35k0g8
- 마찰 Weber 비: https://pmc.ncbi.nlm.nih.gov/articles/PMC5746570 , https://pmc.ncbi.nlm.nih.gov/articles/PMC3565724
- 접선력: https://pmc.ncbi.nlm.nih.gov/articles/PMC6730021/
- stick-slip 반론: https://elifesciences.org/reviewed-preprints/104543v2
- 힘 식별: https://typeset.io/pdf/manual-discrimination-of-force-using-active-finger-motion-2samyvtca7.pdf
- 액체 지각 평가: https://arxiv.org/pdf/2011.10257
- 주파수 JND: https://ccrma.stanford.edu/~malcolm/correlograms/text/33%20Frequency%20Difference%20Limen%20Or%20Jnd.html
- ITD: https://web.pa.msu.edu/acoustics/brughera.pdf
- 소리–영상 동기: https://en.wikipedia.org/wiki/Audio-to-video_synchronization
- 색 JND: https://colour.readthedocs.io/en/latest/generated/colour.difference.JND_CIE1976.html

**미확인:** McKee 1981·Wier 1977·Jesteadt 1977·ITU 원문, 소리 크기 JND, ΔE 2.3의 1차 출처, Filingeri 2017 원문.
