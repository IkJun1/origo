# 현실성 개선 개발·세션 인계

SA-1.0을 변경하지 않는 작업 순서다. System A = Artificial World,
System B = Human Body, System C = Human Intelligence.
최종 승인은 `SYSTEM_A_ACCEPTANCE_EVIDENCE.json`에서만 집계한다.

## 결정과 우선순위

1. 계산 전 입력 검증과 실패 원본 보존을 먼저 확보한다.
2. 해석해/독립 기준에 대한 역학·재료 정량 시험을 만든다.
3. 실측 출처·조건·불확실도가 있는 물성으로 교정하고 별도 자료로 검증한다.
4. 작은 구조물의 지지·하중·변형·에너지·저장/재현을 결합한다.
   가공 부재·접합·파손까지 검증하기 전에는 EXP04 합격이 아니다.
5. 물·열·반응, 감각·생태 및 장기 청크 계산으로 확장한다.

기존 CPU 솔버는 기준 비교에 유지한다. 전문 솔버 도입은 동일 조건의
정확도·성능·지원 플랫폼 비교 후 결정한다. Chrono의 기존 연결을 우선
평가하되, 강체를 두 엔진이 중복 적분하지 않는다. Newton은 현재 독립
구형 실험, Cantera는 독립 밀폐 반응기, preCICE는 모의 계약 시험 수준이다.
과거 릴리스별 문서의 상태 문구보다 최신 코드/CI를 우선 확인한다.

## 작업 A — 유한 입력 사전 검사 (W03/I01/F03/C01 부분)

- 소유자: World.time, SurfaceWater.depth [m], Mixture.moles [mol]/energy_j [J].
- 재현: `create_demo().step(float('nan'))`은 수정 전 예외 전에 물을 오염시킨다.
  `Reactor.step(..., temp_k=nan, dt=1)`도 반응을 실행한다.
- 계약: coupled step은 유한 양수 dt [s], advance는 유한 비음수 기간과
  유한 양수 dt를 받는다. 역학 서브스텝은 양의 정수다. bool은 시간이 아니다.
  월드 시간 합산 오버플로도 계산 전에 거부한다.
- 물: 유한 지형·비음수 수심·양수 셀 간격, 비음수 유량계수와 강수율/기간.
  0초 수문/반응 호출은 기존처럼 항등 연산, 음수 시간은 거부한다.
- 반응: 유한 양수 절대온도 [K], 유한 비음수 dt [s].
- 사전 기준: 비정상 입력은 ValueError 및 원본 불변, 유효 입력 회귀·재시작
  일치. 이번 수정은 모든 실행 오류의 일반 롤백을 제공하지 않는다.
  다중솔버 실행 중 실패에는 기존 transactional_step/advance를 사용한다.

### 작업 A 결과 (2026-11-09)

- 회귀를 먼저 추가해 수정 전 45건 실패/10건 성공으로 결함을 확인했다.
  이어 강수 오버플로·배치 bool 입력도 검증에 추가했다.
- 수정 후 macOS ARM64 / Python 3.13.5: 전체 pytest 1013건 성공,
  기본 수치 11개·고급 수치 50개 및 Node 관찰자 모의 스모크 성공.
- 재현 명령: `uv run python -m pytest -q`,
  `uv run python scripts/validate_numeric.py`,
  `uv run python scripts/validate_advanced_numeric.py`,
  `node scripts/smoke_observer_interaction.js`.
- 원본 불변 회귀는 `tests/test_physics_input_validation.py`에 있다.
  일반 step의 임의 솔버 실패를 자동 롤백하는 변경은 아니다.
  전문 엔진·브라우저 GPU·실측 자료 검증은 이 로컬 실행에 포함되지 않는다.

## 작업 B — 구조물 기준 실험의 첫 단계 (S01/I04 부분)

기존 TetModel에 대한 선형 탄성 해석해 검증부터 시작한다. 수치 검증은
실측 재료 교정 및 실제 World 접촉/접합 통합과 구분한다. 구체적인 초기·경계
조건, 격자, 오차 임계값은 구현 및 첫 실행 전에 아래에 기록한다.

### B1 고정 기준 — 3D 직육면체의 순수 굽힘 (첫 실행 전 정의)

- SI: 길이 L=1 m, 폭 b=0.2 m, 높이 h=0.2 m, E=1e9 Pa,
  Poisson 비 nu=0, 끝단 모멘트 크기 M=1 N·m. 합성 재료이며 실측값이 아니다.
- x=0 면의 변위는 0, x=L 면의 분포하중은 t_x=-M*z/I [Pa],
  나머지 표면은 무하중. y,z는 단면 중심 기준, I=b*h^3/12 [m^4].
  끝면 삼각형에 선형 분포하중의 일관 절점하중을 적분한다.
- 독립 3D 선형탄성 해: kappa=M/(E*I),
  u_x=-kappa*x*z, u_y=0, u_z=kappa*x^2/2.
  sigma_xx=-M*z/I이고 나머지 응력은 0이다. 이 장은 nu=0에서
  평형·구성식·위 경계조건을 만족한다. 끝면 평균 변위는 M*L^2/(2*E*I),
  탄성에너지는 M^2*L/(2*E*I). 정적 문제로 dt/World.time은 해당 없음.
- 균일 셀 크기 0.2, 0.1, 0.05 m (길이 방향 5,10,20셀),
  각 셀 6개 선형 사면체. 각 격자의 원시 지표를 JSON으로 보존한다.
- 사전 임계값: 최종 끝면 변위 및 에너지 상대오차 각각 <=10%,
  두 오차는 매 세분화에서 감소. 하중 합력 <=1e-12 N,
  모멘트 잔차 <=1e-12 N·m, 선형 정적 일-에너지 잔차 <=1e-10 J.
- 추가 축방향 패치 시험: 같은 nu=0 막대 끝면에 100 N을 균등 분포,
  u_x=P*x/(E*b*h), U=P^2*L/(2*E*b*h), 상대오차 <=1e-10.
- 합격하지 못하면 원인을 기록하고 솔버/하중 처리를 수정한다.
  실행 후 임계값을 완화하거나 실패 격자를 제거하지 않는다.
- 이 시험은 접촉·접합·가공·파손·World 에너지 결합, 이방성 목재,
  nu!=0 일반 재료, 네이티브 엔진 및 EXP04 최종 통과를 입증하지 않는다.

### B1 첫 실행 실패와 B2 해상도 개선 (기준 완화 없음)

- B1의 0.05 m 격자에서 변위 오차 17.6481%, 에너지 오차 17.4840%로
  **실패**했다. 이 격자가 10% 정확도를 만족한다는 주장은 하지 않는다.
  축방향 패치는 약 5e-15 상대오차로 통과했고, 굽힘 오차는 0.2→0.1→0.05 m
  세분화에서 감소했다. 선형 사면체의 거친 굽힘 표현이 지나치게 강성인 것이
  관측됐으며 임계값을 완화하지 않는다.
- B2 추가 실행 전 기준: 기존 모든 격자를 유지하고 0.025 m 격자
  (40×8×8셀/15360사면체)를 추가한다. 같은 10% 변위·에너지 기준과
  전체 오차 감소, 같은 하중/에너지 수지를 적용한다. B1의 실패를 JSON에
  `coarse_target_passed=false`로 보존한다. B2 성공도 0.025 m에서의
  수치 정확도만 입증하며 일반 재료·격자의 정확도를 보장하지 않는다.

### 작업 B 결과와 다음 구현

- B2 변위/에너지 오차는 5.1706% / 5.1298%, 일-에너지 잔차는
  약 1.94e-17 J다. 축방향 변위/에너지 상대오차는 각각
  2.67e-15 / 4.78e-15다. B1 실패와 모든 격자의 측정치는
  `STRUCTURAL_BASELINE_RESULTS.json`에 보존한다.
- 재현: `uv run python scripts/validate_structural.py`.
  원시 출력은 `output/structural_validation.json`과 검증 ZIP의
  `logs/structural.log`에 있으며 quick/full 실행기에 등록했다.
- macOS ARM64 / Python 3.13.5의 full 프로필: 실행 81개 성공,
  미설치 전문 엔진 9개 skipped, pytest 1013개 성공.
  로컬 진단: `verification_results/verification_results_20261109T132213Z.zip`.
- **다음 실제 구현:** TetModel의 고정면 반력·지지 모멘트를 계측하고
  외력과의 평형을 검사한다. 이후 World 물체의 실제 접촉 하중을 FEM
  경계로 전달하는 소유권·좌표·시간 계약을 설계한다. 정적 변형 모델을
  강체 적분기와 중복 적분하거나 변형 전 메시를 계속 충돌체로 쓰지 않는다.
- 구조물의 실제 가공·접합·파손, 실측 물성 교정 및 전체 열역학 장부는
  여전히 미완료다. 정식 게이트/EXP 승인은 추가하지 않았다.

## Git/CI 인계

- 첫 기능 커밋 `1abf03f`를 `fix/finite-physics-inputs`에 푸시했다.
  PR: https://github.com/IkJun1/world-simulator/pull/13
- GitHub CI는 코드 실행 전 계정 결제/사용 한도 문제로 시작되지 않았다.
  https://github.com/IkJun1/world-simulator/actions/runs/42624406716
  GitHub 진단: "recent account payments have failed or your spending limit
  needs to be increased". 필수 CI 성공 전 main 병합을 하지 않는다.
  계정 소유자가 Billing & plans 문제를 해결한 뒤 최신 PR CI를 재실행한다.

## 다음 세션의 시작

1. AGENTS.md의 최신 Git/CI 확인 절차를 따른다. 미추적 사용자 ZIP/uv.lock은
   이번 작업의 산출물로 추가하거나 덮어쓰지 않는다.
2. 이 문서와 SYSTEM_A_IMPLEMENTATION_PROGRESS.md의 최신 결과를 읽는다.
3. 검증된 기능 단위로 커밋·푸시한다. PR CI 성공 후 main 반영과 네이티브
   CI 결과를 확인하며, 실행하지 않은 검증을 성공으로 쓰지 않는다.
4. 다음 미완성 항목을 구현하고 재현 명령·측정값·제약을 이 문서에 갱신한다.
