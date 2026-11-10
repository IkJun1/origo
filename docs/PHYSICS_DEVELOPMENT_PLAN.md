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
- 고정면 반력·지지 모멘트 계측은 아래 작업 C에서 추가했다.
  **다음 실제 구현:** World 물체의 실제 접촉 하중을 FEM
  경계로 전달하는 소유권·좌표·시간 계약을 설계한다. 정적 변형 모델을
  강체 적분기와 중복 적분하거나 변형 전 메시를 계속 충돌체로 쓰지 않는다.
- 구조물의 실제 가공·접합·파손, 실측 물성 교정 및 전체 열역학 장부는
  여전히 미완료다. 정식 게이트/EXP 승인은 추가하지 않았다.

## 작업 C — 정적 지지 반력 (구현 전 계약)

- 소유자: TetModel의 기준 좌표와 FEMResult의 정적 해. 기존 노드 하중 [N]과
  강성 [N/m]에서 고정 자유도의 `K*u-f`를 지지 반력 [N]으로 계산한다.
  자유 노드 반력은 0이며 기존 해·물리 상태를 변경하지 않는다.
- DamageableTetMesh도 현재 손상 강성을 사용해 같은 의미의 결과를 낸다.
  강체 충격량 [N·s] 또는 열원 [J]으로 해석하지 않는다.
- 사전 기준: 합력/원점 기준 모멘트 잔차 <=1e-9 N / N·m (단위 시험),
  순수 굽힘 기준 실험은 <=1e-10 N / N·m. 외부 하중이 고정 노드에
  가해지는 경우도 포함한다. 기존 변위·응력·에너지와 모델 상태는 그대로다.
- 반력은 World에 자동 적용하지 않는다. 실제 접촉→변형→충돌 형상 변경과
  지지 물체의 양방향 동역학 연결은 다음 작업이다.

### 작업 C 결과

- TetModel.solve와 손상 모델의 탄성 해가 `FEMResult.reaction_forces`
  (N, 지지가 고체에 가하는 힘)를 제공한다. 이전 3인자 FEMResult 생성은
  호환되며 이 경우 반력은 None이다. 자유 노드 반력은 정확히 0이다.
- 고정점의 비유한 하중과 비유한 E도 거부한다. 편심 하중·고정점 외력·
  완전 구속·손상 강성의 합력/모멘트 검사는 `tests/test_fem_reactions.py`.
- 기존 굽힘 해석해 오차는 그대로 유지된다. 0.025 m에서 반력 포함
  합력 잔차 1.61e-11 N, 모멘트 잔차 1.30e-11 N·m다.
- 접촉 하중의 경계 분배는 작업 D에서 등가 정적 관측으로 연결했다.
  다음 단계는 변형 상태와 충돌 형상의 revision 동기화 및 양방향 에너지 결합이다.
- 최종 로컬 검증: pytest 1019건 성공, full 프로필 81작업 성공/
  네이티브 9작업 skipped, SA-1.0 무결성 및 Node 모의 관찰자 성공.
  `verification_results/verification_results_20261109T132549Z.zip`에 로그·환경을
  보존했다. 코드 커밋 직전 작업 트리에서 실행했으므로 ZIP의 git_commit은
  직전 커밋을 가리킨다. 최종 커밋은 `git log`/PR에서 확인하고 CI 재검증한다.

## 작업 D 접촉 계측과 FEM 등가 정적 응답

구현 전에 다음 계약과 시험 기준을 고정했다.

- Mechanics가 CPU 접촉마다 마찰을 포함한 A에 가한 충격량 벡터 [N·s],
  서브스텝 기간 [s]과 순번, 양쪽 물체의 접촉 시점 국소 좌표 [m],
  형상 revision을 계측한다. B의 충격량은 A의 반대 부호다.
- CPU 충격량 해석의 회귀 기준은 접촉 직전·직후 선운동량 변화와
  1e-10 N·s 이내 일치하는 것이다. 지면·구형·복셀과 마찰을 포함한다.
  서브스텝 인덱스와 기간이 호출 시간창을 벗어나지 않아야 한다.
- 먼저 한 물체의 국소 좌표와 일치하는 기존 TetModel에 점하중을 분배한다.
  활성 사면체의 외부 삼각면에서 무게중심 좌표를 사용한다.
  점 위치의 합력·모멘트와 분배된 절점하중은 1e-10 N / N·m 이내로 일치한다.
  내부 면·영역 밖 좌표·비유한 값은 거부한다.
- CoupledSimulator의 직전 CPU 실행 창에 대해 정지 복셀 물체의 관측
  충격량을 창 기간으로 나눠 등가 평균 힘을 구성한다. native/CCD,
  변경된 형상·이동한 물체, 관측 창 없는 호출은 명시적으로 거부한다.
- 진단이 반환하는 변위·응력·탄성에너지는 등가 정적 해다.
  물체의 실제 동적 변형 상태와 구분하는 필드를 결과에 포함한다.
  World 에너지 장부에 이 에너지를 입금하지 않는다.
- 수치 기준은 힘/모멘트 분배 1e-10, 지지 포함 평형 1e-8 N / N·m,
  반복 실행 및 저장→복원→다음 실행 결과 동일, 실패 시 원본 불변이다.
  기존 CPU 충돌 궤적과 에너지 결과도 유지해야 한다.
- 실제 변형→접촉 형상 갱신과 양방향 힘·에너지 결합은 이후 작업이다.

### D의 첫 구현 단위

- CPU 접촉의 전체 충격량·국소 접점·형상 revision·서브스텝 기간과 순번을
  계측했다. 기존 충돌 연산과 에너지 계측은 유지했다.
- `tests/test_contact_impulse_vectors.py`에서 지면/평지 지형·구/복셀의
  마찰 포함 운동량 변화와 기록 벡터를 대조한다.
- CCD는 기존 이벤트의 의미를 유지하며 새 평균 하중 분석 경로에서 제외한다.

### D의 분석 경로와 결과

- `CoupledSimulator.contact_structure_response(body_id, model, fixed_nodes, young_pa, poisson)`로
  직전 성공한 CPU 스텝의 정지 복셀 상자를 분석한다. TetModel의 국소 좌표
  경계·부피는 꽉 찬 원본 복셀 상자와 일치해야 한다. 탄성 상수는 분석 입력으로
  명시한다. 재료 데이터의 실측 교정은 별도 작업이다.
- `TetModel.surface_point_forces(points, forces)`는 활성 사면체 외부 삼각면의
  선형 형상함수로 절점하중을 계산한다. 내부 공유면과 영역 밖 점은 거부한다.
- 결과의 `response_kind=equivalent_static_window_average`,
  `physical_deformation_applied=false`가 해석의 성격을 명시한다.
  접촉점·국소 충격량·서브스텝 관측 구간, 변위·응력·지지 반력과 등가
  탄성에너지를 반환한다. 실제 World 물질/열/기계 장부의 재고는 유지된다.
- 접촉 관측은 실행 중 자료다. 냉재시작 직후에는 다음 CPU 스텝을 실행한 뒤
  분석해야 한다. 복원 후 다음 스텝은 연속 실행과 같은 응답을 낸다.
  원본의 pose/revision 또는 관측 창 변경과 native/CCD 경로는 거부한다.
- 기준 장면은 1×0.2×0.2 m 정지 복셀 상자와 1 kg 구형 공구,
  공구 초기속도 (0.8,0,-1) m/s, 0.01 s/4서브스텝, 합성 E=1e9 Pa,
  nu=0.2다. 충돌의 철 참조 물성과 구조 분석의 합성 탄성 상수를 구분한다.
- 평균 하중은 약 (19.4433,0,-111.5245) N, 독립 운동량 계산과 잔차
  3.56e-15 N이다. 지지 포함 합력/모멘트 잔차는 약
  4.70e-11 N / 7.67e-12 N·m다. 수치는 실행 환경에 따른 반올림 차이가 있다.
- 재현 명령은 `uv run python scripts/validate_contact_structure.py`다.
  출력은 `output/contact_structure_validation.json`, 검증 ZIP의
  `logs/contact_structure.log`에 보존한다. quick/full 및 기본 CI에 등록했다.
- 직접 회귀는 `tests/test_contact_structure.py`,
  `tests/test_fem_surface_loads.py`, `tests/test_contact_impulse_vectors.py`다.
- 최종 로컬 full 검증은 macOS ARM64 / Python 3.13.5에서 pytest 1046건,
  실행 작업 82개 성공과 미설치 네이티브 9개 skipped다.
  `verification_results/verification_results_20261109T135250Z.zip`에 환경·로그가 있다.
  커밋 직전 작업 트리를 검증했으므로 ZIP의 git_commit은 `fb3a1c1`이다.
  최종 불변 SHA와 원격 체크는 이 문서의 Git 절차에 따라 다시 확인한다.

## 다음 물리 작업

1. 변형을 실제 상태로 소유하는 로컬 고체 모델의 질량·탄성에너지·속도를
   정의하고, 기존 강체와 중복 소유하지 않는 계약을 먼저 작성한다.
2. 정적 관측의 평균 하중을 동적 충격 응답으로 해석하지 않는다. 시간에 따른
   실제 힘/변형 일과 관성·감쇠를 연결할 적분 경로를 선택하고 교정한다.
3. 변형→충돌/시야 형상 갱신을 같은 revision으로 연결한다. 이후 접촉 하중으로
   시작되는 손상과 파편의 질량·운동량·열/반응 소유권 이전을 구현한다.
4. 고정된 해석해 굽힘 시험의 거친 격자 실패를 유지하고, 실제 재료의
   하중–변위 자료를 별도 수집해 비교한다. S01/S02/EXP04 전체 승인은 보류다.

## Git/CI 인계

Docker를 사용할 수 있다는 사용자 안내에 따라 Linux ARM64 검증을 추가한다.
재현 명령과 이미지 타깃은 `DOCKER_VALIDATION.md`에 있다.
2026-11-09에 소스 `cd861be`를 Python 3.12.16 Linux ARM64에서 검증했다.
최종 chrono 이미지의 pytest 1046건, full 91작업 및 네이티브 9작업이
모두 성공했고 skipped는 0이다. Chrono 10.0.0·Newton/Warp CPU·Cantera를
실제로 실행했다. raw ZIP과 이미지 ID는 DOCKER_VALIDATION_RESULTS.json에
기록했다. GitHub Ubuntu x86-64/Python 다중 버전·CUDA GPU는 미검증이며,
2026-11-09 사용자 승인에 따라 필요한 로컬/Docker 검증을 통과하고 기록을
보존하면 main에 병합할 수 있다. SA-1.0 최종 승인은 별도 절차를 따른다.

- 첫 기능 커밋 `1abf03f`를 `fix/finite-physics-inputs`에 푸시했다.
- 두 번째 기능 커밋 `66e2b31`: 해석해 기준·세분화 실패/성공 측정값·검증기 연동.
- 세 번째 기능 커밋 `84d5cbe`는 정적 지지 반력, `fb3a1c1`은 CPU 접촉
  충격량 벡터/기간 계측이다. 당시 작업은 단일 기능 브랜치에서 진행했다(과거 기록). 이후 기본 개발 방식은 최신 `main`에서 직접 작업·검증·커밋하며, 위험한 구조 변경이나 병렬 작업에만 별도 브랜치/PR을 사용한다.
  PR: https://github.com/IkJun1/world-simulator/pull/13
- GitHub CI는 코드 실행 전 계정 결제/사용 한도 문제로 시작되지 않았다.
  https://github.com/IkJun1/world-simulator/actions/runs/42624406716
  GitHub 진단: "recent account payments have failed or your spending limit
  needs to be increased". 사용자 승인으로 로컬/Docker 필수 검증 통과를
  병합 근거로 인정한다. 계정 문제가 해결되면 외부 CI의 추가 환경도 확인한다.

## 다음 세션의 시작

1. AGENTS.md의 최신 Git/CI 확인 절차를 따른다. 미추적 사용자 ZIP/uv.lock은
   이번 작업의 산출물로 추가하거나 덮어쓰지 않는다.
2. 이 문서와 SYSTEM_A_IMPLEMENTATION_PROGRESS.md의 최신 결과를 읽는다.
3. 최신 `main`에서 직접 개발하고 검증된 기능 단위로 커밋·푸시한다. 위험한 구조 변경·병렬 작업·브랜치 보호 정책상 필요한 경우에만 별도 브랜치/PR을 사용한다. 로컬/Docker/CI에서 필요한 검증을
   통과한 뒤 main에 반영하고 실제 실행한 환경·결과를 확인한다.
4. 다음 미완성 항목을 구현하고 재현 명령·측정값·제약을 이 문서에 갱신한다.


## 작업 E — 독립 3D 동적 사면체 모델 (S01 부분; 다음 세션 인계)

`src/systema/dynamic_fem.py`의 `DynamicTetSolid`가 기준 TetModel의 집중 절점 질량·변위·속도·탄성 에너지/외부 일 및 단계별 수치 잔차를 소유한다. 자유 진동의 고유모드 해석해 수렴, 표면 충격량, 고정 노드, 롤백, 동일 저장/재시작 실험과 `scripts/validate_dynamic_fem.py`를 추가했다. 이 상태는 **독립 물리 모델**이지 기존 강체와 같은 물질을 동시에 적분하는 월드 결합이 아니다. 다음 개발자는 반드시 **`docs/DYNAMIC_FEM_HANDOFF.md`**를 읽고 F1 단일 물질/기계 에너지 소유권 → F2 양방향 충돌 → F3 변형 형상 revision → F4 파괴/열/파편 이전 순으로 발전시킨다. 임의의 정적 평균 하중을 동적 충격 에너지로 간주하거나 기존 Mechanics의 같은 충격을 다시 적용하는 것은 금지한다. 이 구현은 최종 S01/S02/EXP04 승인과 별개다.


## 작업 F — World 단일 변형체 소유권 F1a (2026-11-09)

독립 `DynamicTetSolid`를 실제 `World`에 **다른 강체 ID와 중복되지 않는 물리 소유자**로 등록하고, World.advance/step_mechanics에서 안정적인 마이크로스텝과 선택적 스냅샷으로 적분하는 경로를 추가했다. 같은 ID의 기존 강체·복셀/화학/파편 소유를 거부하고, 우회 동시 소유는 스텝·저장에서 검사한다. `tests/test_world_deformable_owners.py`로 소유권, 강체와 공존하되 미결합, 탄성 진동의 실제 시간 진행, 저장/재시작, 잘못된 충격량/과도 변형의 무변경 거부, fast_background/달력 동결 방지를 회귀 검증하도록 했다. **중요:** 이 단계는 양방향 강체-변형체 접촉 및 변형된 실제 렌더/충돌 형상은 구현하지 않는다. 이후 F1b 단일 동력학 인터페이스/접촉 권위 확립 → F2 실제 짝 힘/충격량 → F3 형상 revision/감각 동기화 → F4 파손/에너지 계정으로 이어간다. 구체 계약과 검증 명령은 `docs/DYNAMIC_FEM_HANDOFF.md` 참조. 원격 코드의 CI 실행 결과는 별도 확인하여 기록한다.

- F1a 독립 해석해 검증기 `scripts/validate_world_deformable.py`를 등록했다. 균일 3D 병진 `x(t)=x₀+vt`, `∑m_i`, 선운동량, 운동에너지, 소유 참조 identity 및 checkpoint replay가 독립 기준이다. PR의 원격 CI가 시작되는지 반드시 확인하고, 코드를 실행하지 못한 경우 성공으로 적지 않는다.


### 2026-11-10 F1a 실패 원자성 및 네이티브 경계 보완

- 상태 소유자: `World.deformables`는 FEM 노드 질량/탄성에너지, `Mechanics.bodies`는 강체 운동량/접촉 원장을 각각 단독 소유한다. 교환되는 물리량은 아직 없으며 미구현 결합을 거부한다.
- 입력: 양의 유한 `dt` [s], FEM 후보와 독립 CPU 강체 스텝. 기대 보존/안정성: 실패 시 강체 위치·속도·힘·원장과 변형체 상태 불변, 기존 객체 참조 유지; 성공 시 독립 FEM 자유 병진과 저장/재생 동일성.
- 구현: 활성 FEM에서 native runtime 생성을 사전 거부; 강체 스텝 예외 시 기존 Body 참조를 보존하며 역학 상태를 복구.
- 재현 (Linux Python 3.13): `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py` → 20 passed. `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python scripts/validate_world_deformable.py` → passed; 최대 변위 오차 1.4210854715202004e-14 m, 운동량 오차 9.936877048100784e-19 N·s, 저장/복원 동일. 초기 실행은 PYTHONPATH 미설정으로 import 실패했으나 환경 설정 후 재검증 성공.
- 위험/다음: 전체 회귀·실제 네이티브 미검증. `Mechanics.step` 예외 후 외부에 유지된 세부 진단 참조와 native/terrain 경계까지 완전 원자성 검증이 필요. F1b 단일 접촉 권위와 F2 짝 임펄스 계약 정의 후 구현. 48 게이트/10 EXP 최종 승인 상태 변경 없음.


## F1b 초기 구현 — 외부에서 공급한 강체–FEM 짝 임펄스 (2026-11-10)

- `World.apply_paired_deformable_impulse(rigid_id, deformable_id, contact_world_m, impulse_on_deformable_n_s)`를 추가했다. **두 개의 서로 다른 물리 소유자** 사이에 외부에서 계산·공급한 임펄스 `J [N·s]`를 FEM에는 `+J`, 강체에는 `-J`로 적용한다. 자유 FEM 노드의 선운동량 변화와 강체의 선운동량 변화를 합하면 0이며 고정 FEM 노드에서는 지지 반작용을 별도로 기록한다.
- 강체 접촉점이 질량중심과 일치할 때만 지원한다. 회전/토크를 무시하는 편법을 피하기 위한 제한이다. FEM 점은 현재 구현의 **기준 메쉬 표면**에 있어야 하며, 실제 변형 표면/접촉 탐지·반발 계수·마찰·관통 해결은 구현하지 않았다.
- 강체 속도·FEM 노드 속도·지지 반력·충격량 에너지 장부를 후보에서 먼저 검사하고, 성공할 때만 두 소유자에 커밋한다. 운동에너지 합의 변화는 `unresolved_contact_energy_delta_j`로 **진단값만 반환**하며 열이나 파괴 에너지로 자동 입금하지 않는다. 이 값은 누적 에너지 저장소가 아니다.
- 회귀: 선운동량 쌍 보존, 에너지 변화의 명시적 반환, 저장·복원, 잘못된 내부 FEM 점/강체 중심 이탈 시 무변경 거부. 로컬 Python 3.13 `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py` → **22 passed**; `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python scripts/validate_world_deformable.py` → passed, 최대 꼭짓점 오차 1.4210854715202004e-14 m, 운동량 오차 9.936877048100784e-19 N·s, checkpoint/continuation exact. 이 실행은 동일한 F1b 변경을 적용한 **로컬 ZIP 기반 작업 트리**에서 수행했으며, 최신 GitHub 커밋 자체를 체크아웃한 전체 검증은 아직 하지 않았다.
- **다음 작업:** 실제 움직이는 강체의 표면 접촉점에서 회전 임펄스/관성 텐서와 FEM 변형 표면의 일관된 충돌 geometry/revision을 먼저 정의한 뒤, 비관통·마찰·접촉 시간창의 단일 권위 solver를 구현한다. 자동 충돌 검출/해결 없이 이 API를 F2 완료로 간주하지 않는다. SA-1.0 최종 게이트 및 EXP 신규 승인 없음.


## F1b 확장 — 비중심 강체 회전 임펄스 (2026-11-10)

- `World.apply_paired_deformable_impulse`가 이제 강체 질량중심과 다른 외부 공급 접촉점에서 `r × (-J)`를 계산하고 강체의 `inv_inertia_world`로 각속도 변화량을 적용한다. 강체의 병진+회전 운동에너지 변화와 FEM 운동에너지 변화를 함께 반환하며, 에너지 차이를 열로 임의 환산하지 않는다.
- **독립 물리 수치 기준:** 외부 지지 없는 FEM의 노드별 `Σ xᵢ × (mᵢ vᵢ)`, 강체의 `x × (mv) + I_world ω` 합산 각운동량이 짝 임펄스 전후 동일해야 한다. 외부에서 지정한 동일 세계 접촉점에서 두 소유자에 반대 방향 임펄스를 적용한다. FEM 지지 노드가 있는 경우 지지 반작용이 존재하므로 자유계 보존을 주장하지 않는다.
- **실행 검증:** 기존 ZIP 기반 로컬 작업 트리 Linux Python 3.13에서 `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py tests/test_mechanics.py` → **35 passed**. `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python scripts/validate_world_deformable.py` → passed; 최대 꼭짓점 병진 오차 1.4210854715202004e-14 m, 선운동량 오차 9.936877048100784e-19 N·s, checkpoint/continuation exact. 첫 추가 회귀 명령은 존재하지 않는 `tests/test_world.py`를 지정하여 pytest exit 4, 파일명을 수정해 35 passed 재실행했다. GitHub 원격 SHA 자체 체크아웃/전체 pytest/네이티브 테스트는 수행하지 않았다.
- **현재 한계:** 접촉점은 외부 공급이며 FEM 기준 표면만 허용한다. 실제 변형 표면의 재투영, 형상 revision, 접촉 탐색/비관통/마찰/반발, 소산에너지 저장소 및 실제 파괴·열 이전 미구현. 강체 회전 관성 텐서는 현재 orientation 기준이며 임펄스 동안 orientation 불변 가정. 이 기능은 F2 최종 충돌 구현이 아니다.
- **다음 정확한 구현 지점:** `src/systema/dynamic_fem.py::apply_surface_impulse`의 기준 표면 점 분배를 변형된 삼각형 표면 barycentric 매핑으로 확장하고 `src/systema/world.py::step_mechanics`에서 유일한 접촉 권위 및 revision 일치 확인을 도입한다. 그 다음 비관통/마찰 solver, 에너지/열/파괴 장부를 구현·독립 검증한다. SA-1.0 48 gate/10 EXP 신규 승인 없음.


## 2026-11-10 F3 부분 구현 — 변형 표면 임펄스와 revision 토큰

- `DynamicTetSolid.apply_surface_impulse(..., deformed_surface=True)`는 현재 노드 좌표로 만든 임시 tetrahedral boundary에서 barycentric 힘 분배를 계산한다. 기존 기본값은 reference boundary를 유지하여 하위 호환된다. 기준 표면과 변형 표면을 혼동한 접촉 입력은 오류로 거부한다.
- `DynamicTetSolid.geometry_revision`은 성공한 적분 스텝 수를 노출한다. `World.deformable_geometry_revision(id)`와 `World.apply_paired_deformable_impulse(..., expected_geometry_revision=..., deformed_surface=True)`로 오래된 표면 토큰을 거부한다. 임펄스만 가해 속도가 변할 때는 위치/geometry가 변하지 않으므로 revision은 증가하지 않는다.
- 로컬 작업 트리 Linux Python에서 `PYTHONPATH=src python -m pytest -q tests/test_f3_deformed_surface_revision.py tests/test_dynamic_fem.py tests/test_world_deformable_owners.py` → **26 passed**. 검증 항목: 변형 표면의 임펄스 선운동량 전달, 기준 표면 점 거부, 적분 후 stale revision 무변경 거부. 기존 전체 pytest, 원격 GitHub SHA 체크아웃, 실제 native/CI는 미검증.
- **한계:** 현재 revision은 적분 스텝 기반이므로 직접 노드 displacement를 외부에서 바꾸는 비공식 경로는 추적하지 않는다. collision/visual/sensor geometry consumer 전체와의 revision 계약은 미연결. 이는 실제 양방향 자동 충돌·센서 동기화·파괴가 아니며 F3/SA-1.0 최종 승인 대상이 아니다.
- **다음 작업:** 노드 변위의 단일 변경 경로 및 강제 검증, revision-aware surface collision geometry 생성/센서 캐시 무효화, 강체–변형체 자동 접촉 solver의 비관통·마찰·회전 결산, F4 파손/열/파편 보존 검증. 기존 48 게이트와 10 EXP 승인 상태는 변경하지 않는다.
