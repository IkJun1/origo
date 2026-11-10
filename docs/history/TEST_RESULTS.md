# System A 검증 결과 (실제 실행, 2026-11-07)

## 실행 환경

- Linux x86_64, Python 3.13.5, CPU 5 vCPU, RAM 약 5.8GiB.
- NVIDIA GPU / CUDA 드라이버 사용 불가. PyChrono, Newton, Cantera 설치되지 않음.
- 외부 패키지 설치 시도: `pip install newton`은 네트워크 DNS 실패로 설치 불가. 패키지가 작동하지 않는다는 증거는 아님.

## 전체 자동 테스트

- **Pytest 46개 통과**, failures=0, errors=0, skips=0, 실행시간 1.452초.
- `bash scripts/test_all.sh` 전체 실행 **exit code 0**.
- 수치 검증 항목 **11개 전부 통과**. 자세한 수치 `output/numeric_validation.json`.
- 대표 시나리오 **10개 실행**. 자세한 결과 `output/scenarios.json`.

## 핵심 계량 결과

| 항목 | 실제 측정값 | 해석 범위 |
|---|---:|---|
| 자유낙하 오차(dt 1/30 → 1/240s) | 0.163444m → 0.020431m | 준암시적 Euler의 시간 수렴 |
| 폐쇄형 표면수 보존량 오차 | +7.105e-15m³ | 2D 닫힌 격자 내부 유량 보존 |
| 2물체 열교환 상대 에너지 오차 | 4.524e-16 | 외기 없는 집중 전도 |
| WOOD+O₂ 반응의 질량 오차 | +1.110e-16kg | 정의된 닫힌 화학반응망 |
| 절단 파편 질량 오차 | +0.000e+00kg | 복셀 2분할 |
| 10년 후 재방문 순서 별 생체량 차이 | +0.000e+00kg | 지역별 집계 생태 장기 모델 |
| 전체 snapshot 재개 후 위치 차이 | 0.000e+00m | 기준 역학 적분 |
| 2초 통합 시뮬레이션 벽시계 | 0.0431s | 단 3물체 축약 멀티피직스 예제 |
| 2500 스텝 벤치마크 | 4730 steps/s | 경량 reference 시나리오, 전체 환경 성능 예측 불가 |

## 실제 출력물

- `output/demo/after.png`, `before.png`: ray-cast RGB 센서 이미지.
- `output/demo/world.json`: 실행 후 World 스냅샷.
- `output/scene.glb`: 저해상도 생태 환경 + 3D 물체의 GLB 장면. `trimesh`로 실제 재로딩 성공.
- `output/background.json`: 3,650일 후 배경 식생/질병/미생물 상태.
- `output/scenarios.json`: 10개 시나리오별 산출값.
- `output/pytest_junit.xml`: 케이스별 결과 증거.
- `output/backends.json`: 설치된/미설치 외부 솔버 확인.

## 외부 솔버 시험 결과

| 모듈 | 감지 | 실제 실행 여부 |
|---|---|---|
| cpu_reference | True | CPU reference tests passed |
| project_chrono_available | False | 미설치/미검증 |
| newton_available | False | 미설치/미검증 |
| cantera_available | False | 미설치/미검증 |

## 물리적 타당성의 한계

46개 테스트 통과와 11개 수치 항목 통과는 **코드 동작의 증거**이지, 8개 분야의 실측 대비 신뢰성을 보장하지 않습니다. 특히 대변형/임의 균열·파괴, 복합 재료, 3D CFD, Maxwell PDE, 생물학적 질병, 비활성 청크 간 사건 전파는 수치·실험 검증 이전이며 미완성입니다. `STATUS.md`가 전체 요구와 실제 구현의 차이를 명시합니다.

---

## v0.2 continuation — executed locally 2026-11-08

CPU-only environment. Existing 46 baseline tests were retained; **78/78 tests passed** after new features and snapshot compatibility tests. `bash scripts/test_all.sh` additionally executes the original 11-item numeric suite, advanced 7-item numeric suite, all 10 original scenarios, advanced integrated sample, 2-second CPU demo, GLB and engine OBJ export, 3650-day background continuation and optional backend status check. Native third-party engines not installed and **not tested**.

`output/advanced_validation.json`:

| Check | Measured error | Target |
|---|---:|---:|
| 3D heat energy relative conservation | 0 | <= 1e-12 |
| MAC field post-projection divergence (1/s) | 4.9960e-14 | <= 1e-9 |
| Parallel-electrode potential absolute error (V) | 3.553e-15 | <= 1e-9 |
| Closed chemistry parcel mass error (kg) | 0 | <= 1e-9 |
| Closed chemistry parcel element inventory error (mol) | 0 | <= 1e-9 |
| Deactivated FEM element mass ledger error (kg) | 0 | <= 1e-10 |
| Chunk transfer conservation error (m³) | 0 | <= 1e-12 |

`output/advanced_demo/report.json` demonstrates reduced-order reactive object, 3D heat/flow/electrostatic fields, and long-term regional event catch-up. It is **not** a realistic pyrolysis/CFD/FSI benchmark. `output/engine_scene/engine_scene.json` stores exported collision candidate geometry information.

Scope and external verification limitations are listed in `docs/STATUS.md` and `docs/V02_TECHNICAL_NOTES.md`; do not interpret a unit-test passing as an empirical validation of the general-purpose physics engine.

## 2026-11-08 user workstation diagnostics follow-up (v0.5)

Source: uploaded `verification_results_20261108T002656Z.zip`, git commit
`22a088b382e5950ca00d42cb30708b35e2d3929f`, macOS arm64, Python 3.13.5.

- Summary: **6 passed**, **1 failed** (`pytest`), **3 skipped** optional native backends.
- `pytest` failed before test collection with `No module named pytest`; this is an
  installation/dependency-provisioning issue, **not evidence of failed physics tests**.
- The 11 basic and 7 advanced numerical assertions passed, plus scenario, agent,
  advanced demo and backend discovery commands.
- Chrono/Newton/Cantera were unavailable in this PC environment; their behavior
  remains unverified in this ZIP.
- Remediation: add pytest to the default `uv` dev dependency group so
  `uv run python scripts/run_validation.py` provisions it automatically. The
  validation runner also reports an actionable error in its ZIP when pytest is missing.
- Container-side regression after the fix: **94/94 pytest tests passed** (the
  original 91 plus three runner regression tests); full validation profile with
  `--skip-native` completed **7/7 commands successfully**. These results do not
  establish macOS native-engine compatibility or real-world physics fidelity.
- uv online dependency locking/synchronization was **not** exercised in this
  isolated execution environment because package-index DNS access was unavailable.
  It must be confirmed by the next workstation run.


## PC validation — 2026-11-08 00:35:47 UTC (macOS arm64)

Input: `verification_results_20261108T003547Z.zip`; source revision `5305ccaa8dca1d2597b84b85eb69d00d6754c036`.

- Runner: seven executed commands passed; zero failed/timeouts/errors; native Chrono/Newton/Cantera smoke checks skipped because not installed.
- pytest: **93 passed, one skipped** (the GLB export test in `tests/test_visualize.py` because `trimesh` was not installed).
- Numerical probes: 11 basic checks and 7 advanced checks passed. This is limited reference-model verification, not physical fidelity certification.
- Follow-up: the `uv` default dev dependencies now include `trimesh` and the runner records detailed pytest case results in bundled JUnit XML and in `summary.json`.
- Native engine validation still depends on compatible local installations; neither success nor failure can be inferred from these skipped checks.


## PC validation — 2026-11-08 00:44:37 UTC (macOS arm64)

Input: `verification_results_20261108T004437Z.zip`; source revision `8f5e7072b688cb61292e7bcdf386d2799a1c2fef`.

- **97/97 pytest passed**, zero skipped; 11 basic and 7 advanced numeric checks passed. Seven executed verification commands passed; no failures/timeouts/errors.
- Optional native Chrono, Newton and Cantera checks were **skipped because the packages were not installed**, not because they failed.
- The `building` scenario printed `joint_length_m=1.0` and `distance_m≈1.2511`. This *does not itself establish a broken joint*: `DistanceJoint` is a compliant damped spring, not a rigid fixed-distance constraint. Scenario output now makes that model and its extension explicit. A true rigid constraint is still not implemented.
- During code review of the mechanical stepper, an independent **confirmed bug** was found: external force and torque were consumed after the first substep, incorrectly scaling their time-integrated impulse by `1/substeps`. The implementation now holds externally supplied loads across all substeps, while recomputing joint forces for each substep, and consumes loads at the end. Static bodies also clear unused accumulated torque.
- After this fix in the isolated CPU container: **104/104 pytest tests passed**, including new force/torque/substep regressions; both 11-item basic and 7-item advanced numerical validations passed. Mac native backends were not tested here.


## 2026-11-08 — v0.6 기능 개발 후 로컬 검증

- 실행: `PYTHONPATH=src uv run --no-project python -m pytest -q tests` — **110 passed** (종전 104 + 신규 6), 격리 CPU 환경. `--no-project`는 이 환경의 사전 설치 의존성을 사용하기 위한 옵션이며 일반 PC 실행은 `uv run python ...`를 권장.
- `PYTHONPATH=src uv run --no-project python scripts/validate_advanced_numeric.py` — **9/9**: 기존 7개 + 3D 기체 총질량 상대오차(`0.0`), 반응→가스 총 원소 오차(`1.42e-14 mol`).
- 기본 수치 검증, 10개 시나리오, `advanced-demo` 실행 성공. Demo: `gas_co2_mol≈0.0749531`, `gas_h2o_mol≈0.0624610`, `chemically_conserved_mass=true` (격자/시간·원소량·모델 설정에 종속).
- 스냅샷 v3 저장/복원 및 동일 초기 상태 재진행 비교 통과. 일부 가스 연산은 수동 수송으로 실제 압축성 유동/연소장 물리 수렴을 검증하지는 않음.
- 사용자 macOS 및 native Chrono/Newton/Cantera 검증은 **아직 미실시**; 다음 `verification_results/` ZIP에서 확인 필요.


## 2026-11-08 — v0.7 개발기 로컬 테스트

- 격리 CPU 사전 설치 환경: 127개 pytest 통과(이전 110개 + 17개), 기존 기본 수치 항목 통과, 고급 수치 15/15 (이전 9개 + 6개).
- 점유복셀 narrowphase: 포괄 구 허위 충돌 제거, 구-복셀 실제 충격량, 복셀-복셀 쌍 접촉·선운동량, 회전 물체 지면 지지, COM/관성/스냅샷, 파괴 후 관절 정리, 응집물 반응 형상 변화, 체적 부력, 가공 모멘텀을 포함해 검증.
- `shape-demo`는 형상 가공→물리 접촉→월드 저장 및 엔진 메시 내보내기를 실제 실행. PC 원클릭 `run_validation.py`의 full 프로필에도 포함.
- **네이티브 Chrono/Newton/Cantera, CUDA/macOS 환경 테스트는 아님**. 수치 정확도의 현실 실험 데이터 비교나 대규모 성능 검증을 대신하지 않는다.


## 2026-11-08 — v0.7 Mac validation + v0.8 continuation

Uploaded `verification_results_20261108T012011Z.zip` (macOS arm64, commit `370551d6382c730447f5ba79262ac2e49f051cb4`):

- 127 passed / 0 failed / 0 skipped pytest; 11 basic + 15 advanced numeric checks passed.
- Eight of eight executed runner tasks passed; zero failures, errors or timeouts.
- Native Chrono/Newton/Cantera: uninstalled, skipped, not verified.

Development continuation v0.8 local CPU: **138/138 pytest**, **20/20 advanced numeric invariants**, eight executable runner checks pass. New checks exercise spatial O₂ element and uptake accounting, heat-source partition and field-energy increment. The macOS v0.8 run and native engine correctness remain unverified; see `docs/V08_IMPLEMENTATION.md`.


## v0.8 uploaded PC ZIP and v0.9 local continuation (2026-11-08)

Uploaded `verification_results_20261108T013457Z.zip` (SHA `3b92093`, macOS ARM64/Python 3.13.5): **138 passed**, 11 basic and 20 advanced numerical checks passed, 8/8 executed command checks passed; 3 optional native engines skipped. No blocking issue reported.

v0.9 isolated CPU local tests: **150/150 pytest**, **27/27 advanced numerical checks**, basic checks, scenarios and `surface-demo` passed. The one-command validator with native checks omitted (`--skip-native`) executed **9/9 commands**, generating a ZIP. This is local reduced-order validation only; physical calibration, target Mac v0.9 run and actual external native engines remain unverified.

## 2026-11-08 — 사용자 macOS v0.9 결과 분석 및 v0.10 자체 검증

- 입력: `verification_results_20261108T015033Z.zip`; Git SHA `9adf460356c9aea6dafec08873f99bd6c3209f3a`.
- 사용자 Mac ARM64, Python 3.13.5: **150 passed, 0 failed, 0 skipped**; 기본 수치 11/11, 고급 수치 27/27, 실행 작업 9/9 통과. 네이티브 Chrono/Newton/Cantera 3개는 **패키지 미설치로 건너뜀**.
- 새 개발: 화학종별 정적 몰 열용량을 적용한 닫힌 MAC 격자의 몰수·감열에너지 동반 수송, 유효 열용량 동기화, 외부 물질 유입의 감열 장부, 스냅샷 v6.
- 자체 검증: `PYTHONPATH=src uv run --no-project python scripts/run_validation.py --skip-native` — 실행 10개 작업 **10/10 pass**, 단위 테스트 **161/161 passed** (기존 150개 + 신규 11개), 고급 수치 **31/31 pass** (기존 27 + 신규 4), 기본 수치/시나리오/시연 정상 완료, ZIP 생성 확인.
- 3D 혼합 기체 데모: 닫힌계 종별 총 질량 오차 `0 kg`, 감열 총에너지 오차 `0 J`, 외부 CO₂ 유입 시 감열 장부 차이 `~8.5e-14 J`. **해당 수치는 작은 기준 격자·이산식 내부 보존 확인이지 현실 정확도 검증이 아님**.
- `--no-project`는 격리 실행 환경의 사전 설치 패키지를 사용하기 위한 선택. 사용자 PC 기본 실행 명령은 `uv run python scripts/run_validation.py`.
- 사용자 macOS에서의 **v0.10 재검증은 아직 수행하지 않았음**. 전문가용 네이티브 엔진도 이 격리 환경에서는 검증하지 않았음.


## 2026-11-08 PC validation v0.10 and v0.11 isolated CPU verification

User ZIP `verification_results_20261108T020357Z.zip` at `9a1ee73288b3754615ab4038e9b2eb701bced852` (macOS arm64): **161 passed/0 skipped pytest; 11/11 basic, 31/31 advanced numeric, 10/10 commands; native Chrono/Newton/Cantera skipped (not installed)**. No reported failure. v0.11 local verification: **169 pytest passing**, **34/34 advanced numeric**, **11/11 executed validation commands**; new reactive energy demo total-energy-source residual ~1.8e-9 J and element residual ~2.8e-14 mol. No native engine run or external physical-accuracy validation performed in v0.11 local environment.

## 2026-11-08 — 사용자 macOS v0.11 ZIP 및 v0.12 로컬 개발 검증

- 입력: `verification_results_20261108T021551Z.zip` / `a537810b4009c96ecc759214bbcd5279e7d5f248` (macOS arm64, Python 3.13.5, NumPy 2.5.4, SciPy 1.18.1). 단위 테스트 **169/169**, 기본 수치 **11/11**, 고급 수치 **34/34**, 종합 실행 **11/11** 모두 통과. 오류 0건. Chrono/Newton/Cantera 패키지는 미설치로 미실행(3 skipped).
- 추가 기능: 유한 반응망에 맞춘 화학 기준에너지(표준 생성 엔탈피가 **아님**), 화학→감열 전환 장부, 물의 융해/응고 잠열을 담는 별도 집중 저장소와 암시적 전도, 스냅샷 v8, 인메모리 화학종 dict alias 수정.
- 격리 CPU 로컬: `PYTHONPATH=src uv run --no-project python scripts/run_validation.py --skip-native` → **12/12 명령 pass**, **181/181 pytest**, **11/11 기본 수치**, **38/38 고급 수치**, 시나리오·demo 모두 통과. `verification_results/` ZIP 생성.
- `thermochemical-demo`: `Δ(U_sensible+U_reference+H_fusion)≈7.45e-9 J`, 내부 반응 전환 잔차 약 `7.67e-10 J`, 수분 융해 온도 `273.15 K`, 최대 원소량 잔차 약 `2.84e-14 mol`.
- 위 오차는 작은 **격리된 축약 하위계**의 숫자 재현성일 뿐, 표준 열역학 물성·정밀 연소·세계 규모의 에너지 보존 또는 네이티브 엔진 신뢰도를 인증하지 않는다.
- 사용자 macOS v0.12와 네이티브 엔진의 실제 실행은 아직 수행하지 않았다.


## 2026-11-08 v0.13 검증 (격리 CPU 컨테이너)

- 사용자 ZIP `verification_results_20261108T023735Z.zip`은 **커밋 a537810 (v0.11)** 대상: macOS ARM64 Python 3.13.5, pytest 169 통과, 기본 11/11, 고급 34/34, 종합 11/11, 실패 0, 네이티브 3개 skipped. v0.12/13 Mac 검증으로 해석하지 않는다.
- v0.13 내부 회귀 테스트: **187 passed**; 기본 수치 검증 **11 passed**, 고급 수치 검증 **42 passed**. `retirement-demo`에서 고체 소멸 전후 총 에너지·질량·원소 보존 및 저장/복원 후 계속 실행의 수치 잔차는 모두 0.
- 누락된 선택적 네이티브 엔진(Chrono, Newton, Cantera), 현실 물성 교정, 임의 접촉/유체강결합 검증은 통과로 판정하지 않는다.

## 2026-11-08 — Mac v0.13 ZIP and v0.14 local continuation

- Mac upload `verification_results_20261108T025106Z.zip`: macOS ARM64, Python 3.13.5, revision `42dab5c8090a65158f65318e53b87885b13f25ed`; pytest **187/187**; basic **11/11**; advanced **42/42**; runner **13/13** pass; 0 failures and timeouts. Chrono/Newton/Cantera not installed and therefore not validated.
- v0.14 isolated CPU: **201/201** pytest, basic **11/11**, advanced **46/46**, one-command full runner with `--skip-native`: **14/14** executed commands passed, output ZIP generated. CLI `retired-gas-demo`: mass, atom, tracked energy, and restart residuals all zero for tested closed finite owner subset.
- These are reduced-order algebraic conservation checks, not real-world material-property calibration, external engine integration or proof of unrestricted material transformations. macOS v0.14 has not yet been tested.


## v0.15 — 범용 형상/역학 통합 1차 (격리 CPU 환경)

- 단위·회귀 테스트 **216/216 통과**.
- 기본 수치 검증 **11/11**, 고급 수치 검증 **50/50**.
- 원클릭 `scripts/run_validation.py --skip-native`: **15/15 실행 작업 통과**, ZIP 자동 생성.
- `composite-demo`: 두 재료가 결합한 물체의 연결부를 가공한 후 개별 강체 두 개로 분리, 물체 및 부스러기의 총질량·선운동량·재료별 질량 보존 확인. 예제에서 질량 잔차 ≈ 1.42e-14 kg, 선운동량 잔차 ≈ 1.04e-13 kg·m/s.
- 이것은 **참고 구현의 수치 장부 검사**입니다. 실제 연소·파괴·충돌의 실측 정확도, Chrono/Newton/Cantera 네이티브 동작이나 macOS v0.15 실행을 검증한 것이 아닙니다.

## v0.15 PC ZIP 확인 및 v0.16 자체 검증 — 2026-11-08

- PC: `verification_results_20261108T033130Z.zip`, commit `1e73bce`; macOS arm64 Python 3.13.5; pytest 216, numeric 11, advanced numeric 50, 실행 15 **전부 통과**. Native Chrono/Newton/Cantera 3건 미설치로 skipped.
- v0.16에서는 네이티브 월드 주적분 경로를 새로 추가. API 스텁·계약 백엔드 테스트는 네이티브 API 실제 실행과 별도임. 실제 Chrono는 미설치 및 미검증.

## v0.16 로컬 CPU 및 native World 계약 검증

- 전체 pytest **229/229**, 기본 11 및 고급 50 수치 검증 통과, one-command runner **15/15 executed** 통과.
- `native_chrono`, `native_newton`, `native_cantera`, `native_world_chrono`는 설치 부재로 **4건 skipped**. 별도로 패키지 설치 환경에서 실제 Chrono World 검증 필요.
- 네이티브 API mock 테스트(수치 일관성 포함)는 host/adapter 호출 계약만 검증하며 실제 Chrono 충돌/접촉/성능을 보증하지 않는다.

## v0.16 PC 검증 분석과 v0.17 로컬 검증 (2026-11-08)

- 사용자 ZIP `verification_results_20261108T034534Z.zip`, revision `6e11a2cc3d21c8f70bcb638673af7f6fed66a58c`: macOS arm64 Python 3.13.5, pytest 229/229, 기본 수치 11/11, 고급 수치 50/50, 15 command jobs passed. Four optional native jobs skipped; none failed.
- v0.17 로컬 CPU: `uv run --no-project` 기반 pytest **235 passed**, 기존 50 advanced numeric pass, one-command runner **15 pass / 5 skipped**. Native four previously skipped + newly added native_voxel_chrono; these skips are not native passes.
- New `native_voxel_chrono` tests actual Chrono only when installed; local mock registration is not native integration validation.



## v0.18 implementation CPU check (2026-11-08)

- 기존 Apple Silicon v0.17 ZIP: 235/235 pytest, advanced numeric 50/50, 20/20 runner jobs incl. five actual native backends.
- 네이티브 접촉 관찰/관절 + 선택적 다중물리: 해당 코드는 격리 CPU 환경에서 fake PyChrono 계약 테스트로 검증. **실제 PyChrono callback·TSDA는 이 환경에서 실행되지 않았음**.
- 전체 검증 결과는 `docs/V18_IMPLEMENTATION.md`에 기록.

### v0.18 local complete runner result (2026-11-08)

`PYTHONPATH=src uv run --no-project python scripts/run_validation.py`: **15/15 required jobs passed**, 0 failed, 7 optional native jobs skipped because native packages are unavailable in isolated CPU environment. JUnit **249 passed / 0 failed / 0 skipped**; 11 basic and 50 advanced numerical checks passed. Generated ZIP `verification_results_20261108T042421Z.zip` locally. macOS installed native v0.18 `native_contact_chrono`, `native_joint_chrono` remain pending; this result does not claim those real APIs ran.
