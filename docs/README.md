# world-simulator 재계획: 시작점

새 세션은 이 문서를 가장 먼저 읽는다. 범위와 완료 판정은 [REQUIREMENTS.md](REQUIREMENTS.md)에, 정확도 목표는 [ACCURACY_TARGET.md](ACCURACY_TARGET.md)에, 지난 구현의 시행착오는 [LESSONS_LEARNED.md](LESSONS_LEARNED.md)에 있다.

## 무엇을 만드는가

초기 인류 수준의 AI 개체가 3D 물리 세계에서 태어나 생존·도구 제작·불·토기·건축·사냥·소리 전달을 스스로 탐색하는 **실험 기반**을 만든다. 언어·문명의 창발은 검증할 연구 질문이지, 코드가 보장하는 결과가 아니다.

| 시스템 | 책임 | 이 저장소와의 관계 |
|---|---|---|
| A — Artificial World | 3D 물리 세계, 지형·기후·자원·물질·생태, 시간, 관찰·기록·재생 | **개발 대상** |
| B — Human Body | 골격·근육·감각기·발성기·생리 | 별도 시스템 |
| C — Human Intelligence | 지각 해석·학습·기억·결정·언어 | 별도 시스템 |

- 감각은 A→B→C로 전달된다. C의 명령은 B를 거쳐 A에 힘·토크·접촉과 쥐기·놓기·감기 명령으로만 반영된다([MANIPULATION_LEVELS.md](MANIPULATION_LEVELS.md)). C는 월드 상태를 직접 바꾸지 않는다.
- 관찰자·디버그용 정답(객체 ID, 전역 좌표, 재료 정답)은 B/C에 노출하지 않는다.
- **최종 목표:** AI 개체가 학습할 때 현실과 비슷하게 인식하는 세계. 그래픽보다 물리 인과가 우선이다. 텔레포트식 상호작용이나 미리 준비한 정답 이벤트로 대신하지 않는다.
- 범위와 완료 판정은 [REQUIREMENTS.md](REQUIREMENTS.md)가 정한다. 지난 명세 SA-1.0의 48개 게이트를 다시 나누고 성능 요구를 더한 문서다.

## 큰 그림과 결정 위임 (2026-11-20 사용자 결정)

사용자가 방향을 한 번 정했다. 그 밖의 결정은 Claude가 이 방향에 맞춰 내리고 기록한다.

- **우선순위: 연구 시작이 먼저다.** 물리 충실도는 B의 감각으로 구별되는 만큼만 올리고, 나중에 올릴 수 있게 구조만 열어 둔다.
- **어떤 경우에도 지키는 것:** 결과는 재료 물성·형상·가한 힘과 열에서 나온다(레시피 금지). 개체가 악용할 수 있는 공짜 물질·에너지·통과가 없다.
- **첫 이정표:** [REQUIREMENTS.md](REQUIREMENTS.md) 4절의 1순위 실험 4개(EXP01 석기, EXP03 불, EXP04 건축, EXP09 소리)가 스크립트 제어기로 통과하고, B/C가 붙을 계약(I02)과 관찰자(I03)가 동작하는 세계. 여기에 닿으면 B/C 개발로 넘어갈 수 있다. 나머지 실험은 그 뒤에 더한다.
- **첫 이정표 뒤: A를 먼저 완성한다(2026-11-21 사용자 결정).** 순서는 ① P08 여유를 되찾고 가짜 물을 실제 물(F01~F03)로 바꾼다 → ② 2순위 실험 EXP11 묶기 → EXP02 목재 → EXP10 문양 → EXP07 수렵 → ③ 3순위 EXP05 토기 → EXP06 농경 → ④ 6단계(8 km 세계·청크, 빨리감기 P06, 장기 실행 검증). B/C 개발은 그 뒤다.
- **숫자 목표를 못 맞출 때:** 목표 숫자(P02 4배, P03 8명, 허용치)는 지키고, 감각으로 덜 구별되는 쪽의 모델 수준·해상도를 낮춘다. 그래도 안 되면 사용자에게 묻는다.
- **외부 공개는 하지 않는다(2026-11-20 사용자 결정).** 인터넷에 글을 달거나 다른 프로젝트 저장소에 이슈·PR·댓글을 남기는 등, 외부에 정보를 남기는 행위 전부다. 이 프로젝트 자신의 저장소(`origin`)에 푸시하는 것은 여기에 들지 않는다.
- **사용자가 직접 정하는 것:** 위의 '그래도 안 되는' 경우다.
- **Claude가 정하는 것:** 그 밖의 모든 것. 요구의 추가·조정, 허용치, 엔진·라이브러리 채택, 라이선스 예외, 커밋·푸시(아래 '환경과 관례')가 여기에 든다.
- **기록과 보고:** 결정은 그 사실을 담은 문서의 결정 표에 '위임 결정(Claude, 날짜)'으로 적고 이유와 잃는 것을 붙인다. 단계를 마칠 때 사용자에게 결정 목록을 요약한다. 사용자는 언제든 뒤집을 수 있다.
- **허용치를 바꿀 때:** 실패한 시험을 통과시키려고 숫자만 늘리지 않는다. 감각 문턱이나 연구 목적에 근거가 있을 때만 바꾸고 근거를 적는다.

## 현재 상태 (2026-11-12)

- 지난 구현 전부를 `legacy/`로 옮겼다(커밋 `24b6727`, `git mv`라 이력이 이어진다). **`legacy/`는 동결 자료다.** 참고만 하고 고치지 않는다.
- **재시작 이유:** 구현할 때마다 큰 결정이 뒤집혔다(CPU 자체 엔진→Chrono, NSC→SMC, 허용 오차 1%→지각 기준). 원인은 두 가지다. 정확도·성능 목표를 처음에 숫자로 정하지 않았고, 측정하기 전에 결정했다. 자세한 내용은 [LESSONS_LEARNED.md](LESSONS_LEARNED.md)에 있다.
- 지난 구현의 정식 게이트 승인은 0/48, 통합 실험은 0/10이었다.

### legacy 지도

| 경로 | 내용 |
|---|---|
| `legacy/docs/SYSTEM_A_FINAL_ACCEPTANCE.md` | SA-1.0 명세: 48개 게이트와 EXP01~10 정의. 게이트 문장은 정성적이고 수치 허용치가 없다 |
| `legacy/docs/DEV_MEMORY.md` | 결정(이유 포함)·함정·환경 메모. **기술 방향을 제안하기 전에 확인한다** |
| `legacy/docs/ARCHITECTURE.md` | 상태 소유자 설계, 실행 순서, '엔진 후보 목록'(분야별 후보·라이선스, 2차 출처), 피해야 할 결함 7가지 |
| `legacy/docs/NUMERICS.md` | 수치 모델 근거, 7절 허용 오차 등급과 시험 결과 |
| `legacy/docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md` | 분야별 하위 작업 체크리스트 |
| `legacy/src/systema/` | 분야별 폴더 12개(`w_world`, `m_matter`, `k_mechanics`, `s_solids`, `f_fluids`, `t_thermal`, `c_chemistry`, `o_optics`, `a_acoustics`, `e_electromagnetism`, `g_ecology`, `i_integration`)와 결합부 `connections/` |
| `legacy/tests/` | 시험 약 1,177개. 엔진이 바뀌어도 시나리오는 재사용할 수 있다 |

## 진행 순서

현재 **5단계(실험 주도 개발)의 첫 이정표, ①(실제 물), ②, ③을 마쳤고 ④(6단계)를 시작한다**(2026-11-22): EXP01 석기·EXP03 불·EXP04 건축·EXP09 소리가 스크립트 제어기로 통과하고, I02 계약(촉각 온도·공기·청각·감기 포함)과 관찰자가 동작한다. 가짜 물 부하를 지표수(F01)·부력·항력(F02)·토양 수분(F03)·용기 속 물로 바꿨다. ②의 EXP11 묶기(돌날을 자루에 묶어 자르고 과하중에 풀린다), EXP02 목재(결 끝은 쪼개지고 결 가로는 안 쪼개진다, 막대가 휘고 부러진다), EXP10 문양(황토 선과 새긴 홈이 남고 보인다), EXP07 수렵(돌을 던져 동물을 잡고 사체를 자른다)을 마쳐 ②가 끝났다. ②의 위임 결정은 A57~A64(ARCHITECTURE 11절)와 M8·M9(MANIPULATION_LEVELS)다. ③의 EXP05 토기(젖은 점토를 공이로 빚어 화덕에 굽고, 구운 그릇은 물을 담고 덜 구운 그릇은 샌다)를 마쳤다(위임 결정 A65~A67). ③의 EXP06 농경(쪼그려 씨앗을 땅에 놓고 그릇으로 물을 붓고, 개체가 떠난 동안 빨리감기로 자라 여물고, 돌아와 씨앗을 따서 거둔다)을 마쳐 ③이 끝났다(위임 결정 A68~A71, M9 해결). 다음은 ④ 6단계다. 단계를 마치면 이 절에 결과 문서 경로를 적는다.

- 0단계 결과: [REQUIREMENTS.md](REQUIREMENTS.md) (2026-11-12 확정)
- 0단계 보충: [MANIPULATION_LEVELS.md](MANIPULATION_LEVELS.md) (2026-11-12 확정)
- 1단계 결과: [ENGINE_SURVEY.md](ENGINE_SURVEY.md) (2026-11-12~13 조사, 12절은 2026-11-13 사용자 결정. 2단계는 MuJoCo CPU와 PhysX(SAPIEN)를 먼저 잰다)
- 2단계 결과: [ENGINE_MEASUREMENTS.md](ENGINE_MEASUREMENTS.md) (2026-11-13 실측: MuJoCo, SAPIEN, 그리고 사용자 결정으로 추가한 Jolt. 측정 코드는 `stage2/`. 엔진 결정은 10절, 결정 뒤 확인은 3.9절, 7절 2~6항은 10.1절 위임 결정)
- 3단계 결과: [ARCHITECTURE.md](ARCHITECTURE.md) (2026-11-20 위임 결정 A1~A23은 11절. 새로 잰 숫자는 10절, 측정 코드는 `stage3/`. 4단계는 9.1절 순서로 12절의 미검증 가정부터 확인한다)
- 5단계 첫 이정표 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14절(실험별 장면·결과·남은 문제), 위임 결정 A33~A51은 11절, 12절 1은 다시 확인함. 시험 91개 통과(`pytest -q`, 약 90초, P08 포함), P08 4.04~4.18배(여유 2~4%)
- 5단계 ① 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.5절(지표수·부력·토양 수분·용기), 위임 결정 A52~A56은 11절, 요구별 시험은 13.3절. 시험 108개 통과(약 100초), P08 4.00~4.44배(렌더 GPU가 흔들림의 주된 원인)
- 5단계 ③ EXP06 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.11절, 위임 결정 A68~A71(11절)·M9(쪼그리기, MANIPULATION_LEVELS). 시험 147개 가운데 146개 통과(약 300초). P08은 다른 사용자의 GPU 학습과 겹쳐 2.5~2.7배, 렌더를 끄면 4.82배(직전과 같음). GPU가 빌 때 다시 잰다
- 5단계 ③ EXP05 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.10절, 위임 결정 A65~A67(11절). 시험 135개 통과(약 230초), P08 4.09~4.10배
- 5단계 ② EXP07 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.9절, 위임 결정 A64(11절)·M9(그때는 쪼그리기 없음, EXP06에서 A69로 해결). 시험 132개 통과(약 140초), P08 4.34배
- 5단계 ② EXP10 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.8절, 위임 결정 A62(고개 숙임, I02)·A63(11절). 시험 125개 통과(약 150초), P08 4.11~4.29배
- 5단계 ② EXP02 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.7절, 위임 결정 A60·A61(11절). 시험 121개 통과(약 130초), P08 4.35배
- 5단계 ② EXP11 결과: [ARCHITECTURE.md](ARCHITECTURE.md) 14.6절, 위임 결정 A57~A59(11절)와 M8([MANIPULATION_LEVELS.md](MANIPULATION_LEVELS.md)). 시험 112개 통과(약 115초), P08 4.21~4.32배(렌더 처리량이 병목)
- 4단계 결과: 코드 `cpp/`·`src/wsim/`, 시험 `tests/`(59개 통과), 속도 `bench/p03.py`. P08은 가짜 부하를 넣고 실시간 4.16~4.36배로 통과(여유 5~10%). 가정 16개의 결과는 [ARCHITECTURE.md](ARCHITECTURE.md) 12절 마지막 열(틀림: 7 타일 비용, 10 관찰자 4배속, 16 스텝 훅 예산 일부), 속도·구현 상태는 13절, 위임 결정 A24~A32는 11절 (2026-11-20)

0. **요구사항 고정 (코드 없음)**
   - 아래 항목을 사용자에게 추천값과 근거를 붙여 묻는다.
     - 성능 목표: 실시간 몇 배, 빨리감기 몇 배, 동시 활성 물체 수, 활성 영역 크기, AI 개체 수
     - 대상 하드웨어
     - EXP01~10 우선순위
     - 시각 프록시로 허용하는 것
   - 정확도는 [ACCURACY_TARGET.md](ACCURACY_TARGET.md)로 이미 정했다.
   - 결과물: 모든 항목이 숫자로 판정 가능한 요구사항 문서.
   - 보충(조작 수준): 개체에게 요구하지 않을 운동 제어(손가락 파지, 매듭, 균형 보행 등)를 실험별로 뽑고 동작마다 제어 수준을 정한다. 엔진 선정 기준과 A↔B 계약이 여기에 달려 있어 1단계보다 먼저 한다.
1. **조사 (코드 없음)**
   - 목적: 기반 물리를 직접 구현하지 않는다. legacy는 강체 관련 일부를 직접 구현하다가 수정이 끊이지 않았고 개발이 오래 걸렸다. 이미 구현돼 안정적으로 쓰이는 엔진을 골라 합치는 것이 방침이다(사용자 결정). 그래서 후보마다 성숙도와, 직접 만들어야 하는 양(엔진 사이를 잇는 코드 포함)을 본다.
   - 통합 시뮬레이터(Genesis, ThreeDWorld, Isaac Sim/PhysX)와 분야별 엔진(`legacy/docs/ARCHITECTURE.md` 후보 목록 + MuJoCo 등)의 기능·라이선스·한계를 1차 출처로 확인한다.
   - 조작 수준에서 나온 조사 항목은 [MANIPULATION_LEVELS.md](MANIPULATION_LEVELS.md) 5절에 있다.
2. **실측 비교 (버리는 코드)**
   - 같은 결합 장면으로 후보를 측정한다: 돌 굴리기·미끄러짐, 쌓기, 물 흐름, 열·불, 충돌음, 스크립트 제어기의 쥐기·타격(MANIPULATION_LEVELS 5절).
   - 판정 항목: 속도 목표, 정확도 목표, 분야 간 결합, 장부(질량·에너지) 추적 가능성.
3. **아키텍처 설계 (문서)**
   - 상태 소유자, 다중률 시간 진행, 분야 결합, 저장·복원, B/C 인터페이스를 정한다.
   - 단계별 연산 예산(프레임당 ms)과 검사 비용을 정한다.
   - 규모 확장(먼 지역 휴면, 빨리감기)을 처음부터 구조에 넣는다.
4. **걸어 다니는 뼈대**
   - 지형·강체·옵저버(실시간, 자유 시점↔캐릭터)·저장·복원·장부·속도 측정기를 최소로 끝에서 끝까지 연결한다.
   - 속도 회귀 시험을 둔다(예산 미달이면 실패).
   - 가짜 부하(물체 수천 개)로 아키텍처 가정을 일찍 검증한다.
5. **실험 주도 개발**
   - [REQUIREMENTS.md](REQUIREMENTS.md) 4절의 순위대로 EXP 하나를 골라, 필요한 물리만 정확도 목표에 맞춰 끝까지 완성한다. 그다음 분야를 더한다.
   - 실험마다 속도를 측정한다.
6. **규모 확장과 정식 검증**
   - 8 km 세계, 청크 스트리밍, 빨리감기를 구현한다.
   - 요구마다 자동 시험이 통과하는지 확인한다(REQUIREMENTS 6절).

legacy 코드를 재사용할지는 2단계 측정 결과를 보고 정한다. 그대로 가져갈 것은 실험 정의, 정확도 목표, 함정 기록, 시험 시나리오다.

## 작업 원칙

1. **측정 없이 결정하지 않는다.** 결정하기 전에 작은 시험으로 숫자를 만들고, 결정과 이유는 즉시 기록한다. 제안하기 전에 기록된 결정을 확인하고, 기각된 선택지를 다시 제안하지 않는다.
2. **속도는 첫날부터 매 커밋 측정한다.**
3. **엔진 경로는 하나만 둔다.** 기준 비교는 해석해나 작은 참조 계산으로 시험 안에서만 한다(전체 기준선 엔진을 따로 유지하지 않는다).
4. **실험 단위로 끝까지 완성한다.** 분야별로 깊게 파 들어가지 않는다.
5. **정직한 표기:** 기능마다 실제 구현 / 근사 / 모의 / 시각 프록시 / 미구현 중 무엇인지 밝힌다. 사전 지식은 "미검증"으로 표시한다.
6. **결정은 '큰 그림과 결정 위임' 절을 따른다.** 사용자가 정할 일만 추천안과 함께 묻는다. 나머지는 정해서 기록하고 단계를 마칠 때 알린다.
7. **핵심이 아닌 난제는 덜어 낸다.** 연구 질문(도구·협력·언어)의 핵심이 아닌데 그 자체로 풀리지 않은 문제가 되는 요구를 발견하면, 단계와 상관없이 바로 사용자에게 알리고 수준을 조정한다. 조작에 대한 기준은 [MANIPULATION_LEVELS.md](MANIPULATION_LEVELS.md)에 있다.
8. **한 사실은 한 문서에만 쓴다.** 버전별 문서를 만들지 않는다(이력은 git). 문서를 고칠 때는 낡은 문장부터 지운다.

## 환경과 관례

- 개발 PC: Linux x86_64, RTX 4070 12 GB, CPU 20코어, RAM 94 GB, Docker 있음. GPU 엔진 사용은 허용됐다.
- conda 환경 `~/micromamba/envs/world-simulator`
  - 셸에 `conda` 명령이 없다. `/home/ikjun/micromamba/envs/world-simulator/bin/python`을 직접 쓰거나 `~/.local/bin/micromamba run -n world-simulator python ...`을 쓴다.
  - 설치된 것: pychrono 10.0.0, Cantera 3.2.0, Newton 1.7.0. 의존성 정의는 `legacy/environment.yml`.
  - `systema` editable 설치가 `legacy/src`를 가리킨다. legacy 시험은 `legacy/`에서 `python -m pytest -q`로 돈다(CPU 역학은 `SYSTEMA_MECHANICS=cpu`).
- 환경은 conda 단일 환경을 썼다(Chrono가 conda로만 설치됨). uv와 `.venv`는 쓰지 않는다.
- **4단계부터의 환경 `ws-a`**(설계 근거는 [ARCHITECTURE.md](ARCHITECTURE.md) 9.3절). 정의는 저장소 루트 `environment.yml`이다. 위의 `world-simulator` 환경과 legacy 시험은 그대로 둔다.
  - 만들기: `~/.local/bin/micromamba create -y -f environment.yml`
  - C++ 코어 빌드(Jolt v5.6.0 tarball을 SHA-256으로 고정해 받고 `stage2/jolt/patches/contact_impulses.patch`를 적용한다. 결과 `src/wsim/_core*.so`, 둘 다 git 밖):
    `PATH=~/micromamba/envs/ws-a/bin:$PATH cmake -S cpp -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DPython_EXECUTABLE=$HOME/micromamba/envs/ws-a/bin/python && PATH=~/micromamba/envs/ws-a/bin:$PATH cmake --build build -j 18`
  - 시험: `~/micromamba/envs/ws-a/bin/python -m pytest -q`(패키지 설치 없이 `pyproject.toml`의 `pythonpath`로 찾는다). P08 속도 시험만: `~/micromamba/envs/ws-a/bin/python bench/p03.py`(결과는 `bench/history.jsonl`에 덧붙고 git 밖이다)
  - 커밋 전에 P08을 돌린다(아래 커밋 관례). git 훅으로 강제하지는 않는다(같은 폴더를 쓰는 다른 세션의 커밋을 막지 않으려고).
- GitHub Actions는 계정 사용 한도 때문에 쓰지 않는다. 검증은 로컬(필요하면 Docker)에서 한다.
- `main`에 직접 커밋·푸시한다. 위험한 구조 변경이나 병렬 작업만 브랜치를 쓴다.
  - 커밋 명령: `git -c user.name="IKJUN LIM" -c user.email="120614924+IkJun1@users.noreply.github.com" commit`
  - 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`를 붙인다.
  - 기능 단위로 커밋하고 푸시한다. 4단계부터는 커밋마다 P08(`bench/p03.py`)을 돌려 기록을 남긴다.
- 단위는 SI만 쓴다(온도 K, 각도 rad). 우수 좌표계, Z-up, 자세는 단위 쿼터니언. 시간 기준은 실제 계산을 마친 월드 시간이다(배속을 요청했다고 시간을 더하지 않는다).
- 사용자와의 대화는 한국어로 한다.
