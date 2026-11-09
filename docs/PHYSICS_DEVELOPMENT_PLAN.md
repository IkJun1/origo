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

## 다음 세션의 시작

1. AGENTS.md의 최신 Git/CI 확인 절차를 따른다. 미추적 사용자 ZIP/uv.lock은
   이번 작업의 산출물로 추가하거나 덮어쓰지 않는다.
2. 이 문서와 SYSTEM_A_IMPLEMENTATION_PROGRESS.md의 최신 결과를 읽는다.
3. 검증된 기능 단위로 커밋·푸시한다. PR CI 성공 후 main 반영과 네이티브
   CI 결과를 확인하며, 실행하지 않은 검증을 성공으로 쓰지 않는다.
4. 다음 미완성 항목을 구현하고 재현 명령·측정값·제약을 이 문서에 갱신한다.
