# 개발 기억 (DEV_MEMORY)

세션이 바뀌거나 context가 압축돼도 잃으면 안 되는 내용만 둔다.
**읽기:** 세션 시작 시, context 압축 직후. **쓰기:** 결정을 내린 즉시. 끝난 항목은 지운다. 200줄 이하.
이력은 git, 작업 목록은 [진행표](SYSTEM_A_IMPLEMENTATION_PROGRESS.md), 설계는 [ARCHITECTURE](ARCHITECTURE.md), 수치 기준은 [NUMERICS](NUMERICS.md).

## 결정 (이유와 함께)

- **System B = Human Body, System C = Human Intelligence** (2026-11-09 사용자 정정). SA-1.0 2~3절의 역전 표기는 0절 정정으로 해석하고 원문은 고치지 않는다. 이유: 2~3절은 `check_final_acceptance.py`가 SHA-256으로 고정.
- **`main` 직접 개발, 로컬/Docker 검증을 병합 근거로 인정** (2026-11-09 사용자 승인). 이유: GitHub Actions가 계정 결제·사용 한도로 시작되지 않음 → 워크플로는 지웠다(2026-11-11 사용자 요청). 위험한 구조 변경·병렬 작업만 브랜치/PR.
- **엔진 선정 공통 기준** (2026-11-11 사용자 결정): 프로젝트 완성이 우선. GPU 엔진 허용(개발 PC RTX 4070 12 GB, CPU 20코어, RAM 94 GB). 목표에 필요하면 직접 빌드도 한다(conda 단일 환경 원칙의 예외로 기록). 라이선스 방침은 아래 열린 질문.
- **엔진은 분야 개발을 시작할 때 후보 중에서 정한다, 라이선스는 허용·약한 카피레프트 기본** (2026-11-11 사용자 결정, 절차·방침은 ARCHITECTURE '엔진 선정 절차'). 이유: 분야들이 맞물려 있어 결합 조건이 보일 때 고르는 편이 정확하고, Chrono에서 문서에 없던 결함 6개가 연결 실험에서만 드러났다. 저장소는 비공개·우리 코드는 MIT라 GPL 의무는 배포 시에만 생기지만 처음부터 피한다. 허용 대안이 약한 분야는 식물 모델(WOFOST=EUPL, L-Py=CeCILL/GPL).
- **변형체 엔진은 Chrono FEA로 간다** (2026-11-11 사용자 결정). 이유: 검증된 엔진을 직접 만들지 않는다. 강체–FEA 자동 접촉, 암시적 HHT(같은 정확도에서 28배 빠름). `DynamicTetSolid`은 World의 상태 소유자(스냅샷·revision 표면·카메라)로 남고 Chrono가 적분한다(강체와 같은 구조), CPU 적분은 검증 기준선. 비교 실측: 같은 사면체 메쉬 실측(2026-11-11): ① 정적 끝단 처짐 비율 1.0000(같은 선형 사면체), 1 m 외팔보 주기 25.37 ms로 일치 ② Chrono HHT는 주기당 50스텝(dt 5.1e-4 s)으로 진폭 유지 0.779(우리 0.766), 계산 1.1 s 대 우리 30.8 s(28배). Chrono 기본 암시적 Euler는 진동을 크게 감쇠(0.10)하니 HHT 필수 ③ Chrono는 강체–FEA 접촉이 자동(`ChContactSurfaceMesh`): granite 블록(사면체 192개)에 철구가 튀고(반발 0.947, 목표 0.83 — 보정 필요) 절점이 1.4e-6 m 변형. 다만 dt 1e-5 s에서 모의 1 s당 약 775 s(매 스텝 희소 LU) ④ 우리 명시적 풀이는 granite에서 안정 dt 4.5e-6 s이고 접촉이 없다(직접 만들어야 함). 반면 World 소유권·스냅샷·revision 표면·장부 연결은 이미 있다.
- **Chrono 접촉은 SMC(Hertz)로 간다** (2026-11-11 사용자 결정). 이유: NSC는 미끄럼 접촉이 μ×미끄럼 속도로 뜨고 재료 강성을 쓰지 않는다. SMC는 미끄럼·반발·접촉 시간이 맞고 10 cm급 물체에서 더 빠르다. 정지 마찰이 없어 sleeping으로 막고, dt는 Hertz 접촉 시간으로 자동 선택한다.
- **코드는 SA-1.0 분야별 폴더** (2026-11-11 사용자 결정): `w_world/`…`i_integration/` 12개 + 분야 연결 `connections/`, 루트에는 `units.py`·`vec.py`·`cli.py`만. 구조는 [ARCHITECTURE](ARCHITECTURE.md) '코드 구조'. `field_solvers.py`는 `t_thermal/heat_field.py`·`e_electromagnetism/electrostatic_field.py`·`f_fluids/mac_fluid.py`로 나눴다. `connections/coupling.py`는 `step()`·트랜잭션·스냅샷만 남기고(710줄) 단계 메서드를 분야별 `coupling_*.py` 6개로 옮겼다(메서드 AST 동일, 기준 장면 해시 동일). 새 단계 메서드는 해당 분야 파일에 둔다.
- **허용 오차는 지각 기준(사람 식별 문턱의 약 2배)으로 완화** (2026-11-11 사용자 결정, 수치는 NUMERICS 7 P 등급·D). 이유: 강체만 구현한 지금도 Chrono 접촉 하위 스텝 때문에 돌 하나가 구르면 0.35×이고, 다른 분야를 상세히 구현하면 같은 비용 문제가 생기며 빨리감기도 필요하다. 목표는 B의 사람 수준 감각으로 현실과 구별하기 어려운 정도. 장부(A)·재현·표현 정합(E)은 그대로 둔다(누적·악용·싼 비용). NSC는 이 기준으로도 탈락(2 m/s·μ 0.5 미끄럼에서 34 mm 뜀, dt와 무관 — 2026-11-11 재측정). SA-1.0 게이트 문장에는 수치 허용치가 없어 바꾸지 않았다.
- **기본 엔진 선택은 환경 변수** (2026-11-11 사용자 결정): 기본 `chrono`, Chrono 없는 이미지·CI는 `SYSTEMA_MECHANICS=cpu`를 명시, 둘 다 아니면 오류(조용한 CPU 대체 없음).
- **Chrono 접촉 기록은 C++ 누적기로 만든다** (2026-11-11). 이유: 하위 스텝×접촉마다 Python을 부르면 54개 쌓기에서 6.6배(기존 해석)·1.9배(최소 가산)였고, C++ 누적기는 1.11배. 대가: C++17 컴파일러가 의존성(`cxx-compiler`), 처음 쓸 때 약 2 s 빌드. SWIG `system.this`는 `shared_ptr<ChSystemSMC>*`.
- **주 역학 엔진은 Chrono로 확정** (2026-11-11 사용자 결정). 이유: 검증된 엔진이 있으면 직접 구현하지 않는다. 강체 운동·접촉·관절은 Chrono가 권위 있게 적분하고, CPU 역학은 기준선·원장·롤백용으로 남긴다. 변형체(`DynamicTetSolid` vs Chrono FEA)는 K03 전에 비교 실험 후 결정. Newton은 독립 구형 실험, Cantera는 독립 반응기, preCICE는 모의 계약 수준. 한 강체를 두 엔진이 동시에 적분하지 않는다.
- **개발 환경은 conda 단일 환경 `environment.yml`** (2026-11-11 사용자 결정). 이유: 주 엔진 Chrono가 conda로만 설치되므로 CPU 레퍼런스와 네이티브 엔진을 한 환경에 둔다. uv는 쓰지 않는다. 잠금 파일(conda-lock/pixi)은 아직 없다.
- **동적 FEM(`DynamicTetSolid`)은 자기 질량·운동량·탄성에너지의 유일 소유자.** 같은 물체를 `Mechanics`에 중복 등록하지 않는다. 이유: 이중 지출·이중 적분 방지.
- **등가 정적 해석(`contact_structure_response`)은 동적 충돌 에너지의 근거가 아니다.** World 에너지에 입금하지 않는다.
- **짝 임펄스의 운동에너지 차이는 진단값.** 열·파괴 에너지 소유자가 생기기 전까지 자동 입금하지 않는다.
- **문헌값 비교는 허용치를 먼저 고정하고, 벗어나면 카탈로그 값을 고친다** (2026-11-11). 구리 영률 110→130 GPa 정정. 출처는 Wikipedia 원소 데이터 페이지가 인용한 핸드북(2차 확인)이라 1차 문헌 대조는 아직이다.
- **CPU 강체 스텝 순서는 예측 자세 검출 → 속도 임펄스 → `x=x₀+dt·v`** (2026-11-11). 이유: 예전 순서(이동 후 접촉)는 경사면 정지 물체가 매 스텝 `g·sinθ·dt²` 기었다(오래 도는 세계에서 m 단위). 시작 자세 검출(Chrono/ODE식)은 같은 스텝 충돌 의미가 깨지고 스텝 끝 관통이 남아 택하지 않았다. 반발은 힘 갱신 전 접근 속도로 정하고 2×(이번 스텝 힘 속도 변화) 이하는 정지 접촉.
- **접촉 열 = `KE(v⁰)−KE(v⁰+Δv)`(v⁰ = 힘 갱신 전 속도) − 위치 보정 위치에너지** (2026-11-11). 이유: 힘 갱신 후 속도로 재면 정지 접촉의 중력 지지가 열로 잡혀 정지 상자가 데워졌다(6 kg, 0.23 W).
- **시험 허용치는 목적별 등급(A 장부·재현, B 코드 검증, C 실측 비교, D 물리 타당성, E 표현 정합)으로 정한다** (2026-11-11 사용자 승인, NUMERICS 7절). 이유: 모든 시험에 기계정밀도급 기준을 쓰면 개발이 막힌다. 100% 현실 일치는 목표가 아니라 한계로 인정한다. K1-incline 반감비 수정도 이때 승인.
- **B1 굽힘 0.05 m 실패(17.65%)는 기록으로 보존**, 임계값 10%를 완화하지 않는다.
- **문서 구조** (2026-11-10 사용자 요청): 현재 문서는 `docs/` 최상위 9개만 둔다. 버전별 노트는 `docs/history/versions/`, 그 밖의 과거 문서는 `docs/history/`에 동결. 한 사실은 한 문서에만 쓴다.
- **AGENTS.md는 목적·System A 목표·참고 문서·체크리스트 지침·단위 규약만 둔다** (2026-11-11 사용자 결정). Git 절차·보고 형식·안전 규칙은 넣지 않는다.
- **진행표 = 작업 목록.** `[ ]`를 골라 시작하고 끝나면 `[x]` + 테스트 경로. 게이트 승인은 EVIDENCE.json만.

## 함정

- `tests/test_implementation_progress.py`: 진행표의 모든 `[x]` 줄에 실제 존재하는 `tests/`·`scripts/` 경로가 있어야 한다. 서술문에 존재하지 않는 테스트 파일명을 쓰면 실패한다.
- `tests/test_system_roles_documentation.py`: AGENTS.md, README.md, ARCHITECTURE.md의 A/B/C 역할 문구를 검사한다. 이 문구를 바꿀 때 같이 고친다.
- 과거 F1a/F1b/F3 검증은 저장소가 아닌 ZIP 작업 트리에서 `PYTHONPATH=src uv run --no-project ...`로 돌린 부분 실행이었다. 저장소에서는 conda 환경에서 `python -m pytest -q`로 전체를 돌린다.
- 활성 변형체가 있으면 `World.use_native_mechanics`와 ballistic CCD 경로는 거부된다(의도된 동작).
- 지면/지형 접촉 기록은 복셀 물체당 하나다(다중 점을 풀어도). `Contact.point`는 지면 위 압력 중심, `penetration_m`은 보정 전 겹침. 지렛대 팔은 물체 꼭짓점/구 표면점 기준(지면점으로 바꾸면 구름 미끄럼 조건이 깨진다).
- `Mechanics.step`은 시작·끝에 모든 강체 상태를 유한성 검사한다. 시험에서 `b.force[:]=nan`을 넣으면 상태 변경 없이 `FloatingPointError`.
- K01 벤치마크(`scripts/validate_rigid_contact.py`)는 약 18초. pytest 전체가 그만큼 늘었다.
- 기본 `Body` 재료가 granite이고 granite–granite e=0.83(측정값)이라, 재료를 지정하지 않은 구끼리는 잘 튄다. 비탄성 충돌을 기대하는 시험은 재료를 명시한다.
- `DynamicTetSolid`의 변위·속도는 읽기 전용 뷰다. 시험의 초기 조건은 `set_initial_state`(첫 스텝 전에만)로 넣는다.
- 카메라 지형 색은 이제 재료 색(granite·soil·snow 카탈로그 RGB)이다. 예전 녹색 [94,116,73]은 평지(지형 없음) 경로에만 남아 있다.
- 변형체 렌더 색은 재료가 없어 회색 고정(`optics.DEFORMABLE_RGB`). 관찰자 장면 JSON에는 `deformables`가 있지만 WebGL 페이지(`observer_page.py`)는 아직 그리지 않는다.
- `VoxelSolid.cells`는 읽기 전용이다. 시험에서도 `cells=s.cells.copy(); ...; s.edit(cells=cells)` 후 World에 있으면 `refresh_body_geometry`(독립 Body면 `body.geometry_revision=s.revision`). 빠뜨리면 `stale geometry`.
- `coupling.py`는 2,858줄 단일 클래스다. 수정 시 영향 범위가 넓으니 관련 테스트를 넓게 돌린다.
- 셸 glob `docs/V*.md`는 `VALIDATION*.md`도 잡는다.
- Chrono 10.0.0 NSC 접촉 반력(`react_forces`): 공식 문서엔 의미가 없고, 소스상 충격량/dt인 **스텝 평균 힘[N]**(접촉면 좌표계, X=법선). 낙하 시험에서 Σ반력×dt = 운동량 변화(7e-14)로 확인했다(`tests/test_k02_chrono_ground.py`).
- Chrono 지면을 8192 m×1 m 상자 하나로 만들면 Bullet 구–상자 접촉이 틀린다(구가 16 mm 가라앉고 떠돎, 위치에 따라 관통). 몸체 주위 유한 조각(`build_flat_ground_patch`)으로 바꿨다. 극단적 종횡비 상자를 다시 만들지 않는다.
- Chrono NSC는 미끄러지는 접촉이 μ×미끄럼 속도로 튄다(CCP 완화, 순수 pychrono로도 재현). 그래서 SMC를 쓴다.
- Chrono SMC 실측(granite E=55 GPa, 단일 스레드): 미끄럼→구름 5/7·Hertz 접촉 시간(공식과 2% 이내)이 맞다. 정지 마찰이 없어 15° 경사(μ=0.57) 상자가 1.1 mm/s로 기었고(OneStep·MultiStep·미끄럼 문턱 무관) sleeping으로 막는다. dt는 접촉 중 가장 작은 물체가 정한다: r=10 cm 1e-4 s, 1 cm 정지 2e-5·충돌 5e-6, 3 mm 정지 5e-6·충돌 1e-6. pychrono에서는 접촉력 알고리즘을 Python으로 바꿀 수 없다(추상 클래스).
- Chrono 고정 몸체도 SMC 감쇠의 유효 질량에 자기 질량이 들어간다. `ChBody()` 기본 1 kg 지면이 1 kg 공의 유효 질량을 반으로 줄여 반발 과다·상자 떨림(미끄럼 가속도 3.9% 오차)을 만들었다 → 지면 질량 1e15 kg. World의 static 물체는 실제 질량이 그대로 들어간다(가벼운 고정물에 닿으면 감쇠가 약함).
- Chrono 외력 누적기는 `DoStepDynamics` 사이에 유지된다. 하위 스텝마다 다시 넣으면 Python 비용이 90%였다. 접촉 보고도 기본은 호출 끝 1회(매 하위 스텝은 7배 비용, `report_every_substep=True`로만).
- Chrono SMC 반발: 입력→실제가 0.12→0.266, 0.5→0.55, 최저 ~0.15(속도·강성 무관). `chrono_restitution_input`이 역보정하고 0.15 미만은 못 낸다.
- Chrono SMC 잠든 물체는 마지막 속도를 들고 있다 → 스텝 뒤 0으로 둔다. 잠든 물체는 `GetNumContacts()`에 안 잡히고 중력도 적분되지 않는다(운동량 수지·바닥 접촉 확인에 쓸 때 주의).
- Chrono FEA 절점은 생성 위치가 변형 전 기준(X0)이다. 변형된 위치로 만들면 그 모양이 기준이 되어 탄성력이 0이 된다 → 정지 형상으로 만들고 `SetPos`.
- Chrono HHT의 자체 스텝 제어는 월드 좌표(~64 m)에서 수렴 판정이 깨져 스텝당 Newton 38,000회(260 ms)까지 간다 → `SetStepControl(False)`(우리가 스텝을 나눈다). 원점 근처에서는 문제 없음.
- HHT는 가속도 이력을 들고 있어 (x, v)만으로 재시작하면 2e-6 m 어긋난다 → `DynamicTetSolid.native_acceleration_m_s2`에 저장(다른 상태 변경 시 버림).
- Chrono에 직교이방성 3D(사면체) 재료 클래스는 없다(쉘·보만 있음). 대신 `ChContinuumElastic.GetStressStrainMatrix()`가 6×6 행렬의 참조라 직접 써 넣을 수 있고, `ChElementTetraCorot_4`가 그 행렬을 쓴다(2026-11-11 실측: D_zz ×10 → 정적 처짐 1/10.7, 정적만 확인). `SetYoungModulus`/`SetPoissonRatio`가 행렬을 다시 계산하므로 그 뒤에 써 넣는다.
- Chrono SMC는 감쇠 때문에 인력이 된 법선 힘을 0으로 자른다 → 겹친 채 힘이 0인 접촉이 있고, 그때 남은 Hertz 탄성 에너지는 운동에너지로 돌아오지 않는다(소산). 접촉 일은 하위 스텝 전후 점 속도 평균으로 적분해야 한다(끝 속도만 쓰면 충돌 일이 10~24% 어긋남). Bullet 상자 접촉 manifold가 하위 스텝마다 바뀌어 탄성 추정이 흔들리므로 쌍별로 음수 잔액을 이월한다.
- Chrono 기록은 호출 하나에 쌍 하나다. 접촉 시간이 호출 dt보다 길면 충돌 하나가 여러 기록으로 나뉘어, 기록별 비선형 소비자(소리 문턱, `J²/2m` 마모)가 dt에 따라 달라진다(진행표 [ ]). Bullet 상자 접촉점은 면에서 ~1e-7 m 벗어나 FEM 하중점용 국소점은 1e-6 m 안에서 격자면으로 붙인다.
- `ChLinkTSDA` 힘 함수는 스텝 끝 `Update`에서 한 번 평가되고 그 값이 다음 스텝 적분에 쓰인다(첫 스텝만 시작 시각에 한 번 더). 감쇠 열은 '평가 일률×다음 평가까지 시간'으로 쌓는다. 반환값 음수 = 당김. 영 길이 스프링은 길이 0에서 방향이 정의되지 않는다.
- 트랜잭션 후보는 원본의 기본 Chrono 런타임을 공유한다(`World.adopt_native_runtime`). 런타임은 지문이 같으면 엔진을 이어 쓰고 다르면 다시 만든다. 후보마다 새 엔진을 만들면 잠듦 타이머(0.2 s)가 매 스텝 초기화되어 정지 마찰 대용이 사라진다.
- Chrono 엔진은 형상 변경이 있으면 통째로 다시 만들어 모든 물체의 잠듦 타이머가 초기화된다. 그래서 형상 동기화 해시는 정적 몸체의 질량·관성·revision을 빼고 충돌 형상만 본다(자라는 식물). 물체별 증분 갱신은 아직 없다. 동기화 해시는 매 스텝 모든 복셀을 JSON으로 만들어 큰 장면에서 비쌀 수 있다(미측정).
- Chrono 지형은 0.15 m 삼각형 메시(꼭짓점은 해석 높이, C++ `mesh_fill`로 채움)다. pychrono에는 높이장 충돌 형상이 없다. Bullet 메시는 내부 모서리 접촉 때문에 메시 간격보다 훨씬 큰 물체(1 m 철구)를 평지에서도 굴린다(2 s에 1.9 cm). 작은 물체는 영향 없음. 하위 스텝 분할의 접촉 근접 판정은 경사 법선 거리여야 한다(수직 높이로는 경사에서 폭발).
- Chrono `SetSleeping(False)`는 잠듦 시작 시각을 되돌리지 않아 곧바로 다시 잠든다 → 깨운 뒤 잠듦 시간(0.2 s) 동안 `SetSleepingAllowed(False)`. 초기화 뒤 시스템에 추가한 몸체는 `GetCollisionSystem().BindItem(body)`를 불러야 충돌한다.
- Chrono 지면 접촉 기록의 점 높이는 해석 지형면으로 투영한다(CPU 규약; Bullet 점이 1e-7 m 아래라 열 격자 칸을 잘못 골랐다). 잡힌 두 물체는 잠들지 못하게 한다(잠든 물체는 링크 힘을 무시해 공중에 얼어붙는다).
- Chrono 결과는 절대 좌표에 약간 민감하다: 같은 장면을 x로 64 m 옮기면 접촉 하중이 상대 ~1e-4 달라진다(Bullet 접촉 거리 ~1e-7 m). CPU는 1e-9 N까지 같다(그 시험은 CPU 고정). 스냅숏 하나를 두 번 재생하면 Chrono도 비트 단위로 같다.
- 관찰자 실시간(2026-11-11 측정, 자연 장면, 브라우저식 클라이언트): CPU 1.00×, 키를 떼면 0.22~0.27 s에 멈춤. Chrono 0.27× — 1.8 kg 부싯돌이 구르거나 튀는 동안 0.02 s당 하위 스텝 50~90개×약 1.2 ms. 원인 정리: 식물 그림자 광선(스텝의 85%) → 모의 1 s마다 갱신(스냅숏에 저장), 하위 스텝을 장면 최강 재료 대신 닿을 수 있는 쌍의 재료로, 닿을 수 없는 잠든 물체 제외, 지면 패치는 움직이는 물체만·여유 6 m·가장자리에서 엔진 재구성 없이 지면 이동(`ground_moves`), 재생 기록 후보가 실행 엔진을 이어받음(첫 행동·실패 다음만 재구성, 영수증 `engine_rebuild`), 엔진 지문의 지형은 값으로(id면 복제마다 재구성), 단계 진단 유한성 검사 벡터화, 캐릭터 조종 힘을 매 스텝 재적용(`transactional_advance(before_step=)`; 전에는 첫 0.02 s에만 작용해 '키를 떼도 계속 감'의 원인), 제동 25 m/s², 브라우저는 요청 시작 시각 기준으로 진행 요청(끝 시각 기준이면 항상 실시간보다 느림), 좌우 반전(`right=[f_y,-f_x]`).
- Chrono 하위 스텝 수는 호출 중 잠든 물체를 운동량 검사에서 빼야 맞는다(잠든 동안 적분 안 됨, 누적기 `slept`). 부싯돌 돌처럼 작은 단단한 구는 구름 저항이 없어 경사에서 0.1 m/s로 계속 굴러 잠들지 않는다.
- 누적기 `.so`는 소스·Chrono 버전·컴파일러 경로 해시로 캐시된다. 컴파일러를 바꾸면 새로 빌드되고 옛 파일은 남는다(`~/.cache/systema`).
- FEA 시험은 느리다: 접촉하는 granite FEA 블록은 호출 1 ms당 하위 스텝 225회(4.4e-6 s), `tests/test_k03_chrono_fea.py` 약 50 s.
- pychrono SWIG 재료 포인터(`int(mat.this)`)는 접촉 콜백 안 형상 재료와 일치하지 않는다 → 재료 id를 SMC 재료의 kn 칸(Hertz에서 안 씀)에 실어 보낸다. 빈 Python 접촉 콜백만으로도 SMC 비용이 2배라 교차 쌍이 있는 장면에서만 등록한다. `UseMaterialProperties(False)`로 바꾸면 kn이 실제 강성이 되므로 이 표지를 먼저 치워야 한다.

## 환경 메모 (개발 PC, 2026-11-11 확인)

- Linux x86_64, Docker 29.9. conda 도구는 `~/.local/bin/micromamba`(셸 초기화 안 함, `MAMBA_ROOT_PREFIX=~/micromamba`). 실행: `micromamba run -n world-simulator python ...`.
- `world-simulator` 환경에서 Chrono 10.0.0·Cantera 3.2.0·Newton 1.7.0이 로컬로 동작한다. `run_validation.py --profile full` 93개 작업 통과, skipped 0.
- 전체 pytest 약 130초(실제 Chrono 시험 포함), full 검증 약 3분.
- pychrono는 버전 메타데이터가 없어 검증 ZIP의 버전이 null이다.
- 이전 uv 환경의 `uv.lock`은 지웠다(2026-11-11 사용자 요청). 빈 `.venv/` 디렉터리만 남아 있다(미추적, 쓰지 않음).

## 현재 작업

- **계획 A 끝** (2026-11-11): World 기본이 Chrono, CPU는 동결 기준선(`mechanics='cpu'`). 남은 Chrono 한계·작업은 진행표 K02의 `[ ]`(반발 0.15 하한, 작은 파편, 지역 분리, 충돌 사건 묶기, 큰 물체 메시 내부 모서리, Docker `chrono` 재실행). 전체 pytest는 기본 Chrono 약 240초, CPU 약 165초.
- 엔진 후보는 [ARCHITECTURE](ARCHITECTURE.md) '엔진 후보 목록'(분야 개발 시작 시 결정).

## 다음 물리 작업 (진행표 기준)

SA-1.0 선행 관계(K03←K02, S02←K03)와 Chrono 결정에 따라 바닥 게이트부터 간다.

1. **M01 잔여:** 나머지 재료·물성의 출처 확보(현재 reference는 순수 금속 7종×5물성뿐), 기체·액체 확충, 기존 모듈의 `get_material` 공칭값 사용을 조건 지정 조회로 전환. M01은 범위가 커서 K01에 필요한 재료쌍 마찰·반발 표를 먼저 만들고 나머지는 이어서 한다.
2. **K01 잔여:** granite–granite 외 반발계수(0.12 unsourced), 암석–토양·서로 다른 암석 마찰. Byerlee 법칙은 MPa 이상 법선응력용이라 쓰지 않았다. Rocscience 낙석 계수(RN 0.25~0.53)는 식생·구름을 포함한 사면 규모 묶음 값이라 재료쌍 e로 쓰지 않았다. Thornton(1997) 탄소성 반발 모델은 연철(Y=250 MPa)에서 1 m/s e≈0.2로 측정과 동떨어질 수 있어 보류. 복셀 쌍 다중 접점은 K03.
3. **M02 잔여:** 부착(두 물체 결합). 임의 형상은 복셀화(`from_shape`)로만 다루고 메쉬 원형은 보존하지 않는다. W01은 LOD 이음매만 남음(LOD 표현이 생기는 W02에서).
4. **K02 잔여:** 반발 0.15 미만(C++ 빌드 필요), 작은 파편 하한(M03과 함께), 지역별 Chrono 분리(W02와 함께), Docker `chrono` 타깃 재실행. 그 밖의 K02 하위 항목은 끝. 이후 K03 잔여 → S02(F4).

## 열린 질문 (사용자 결정 필요)


- 루트 `MANIFEST_SHA256.json`은 v0.3 이후 갱신되지 않음 → 삭제하거나 릴리스 때만 생성.
