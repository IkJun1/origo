# System A: one-command PC verification

Docker Linux 실행은 [DOCKER_VALIDATION.md](DOCKER_VALIDATION.md)의 이미지
빌드·결과 저장 명령을 따른다. 기존 full 검증기를 컨테이너 안에서 재사용한다.

`uv run python scripts/validate_contact_structure.py`는 실제 CPU 충돌의
운동량 변화에서 독립 계산한 평균 힘과 FEM 표면 분배·지지 반력을 비교한다.
quick/full 실행에서 `contact_structure` 로그를 생성한다. 분석 대상은 고정
복셀 상자의 합성 선형 탄성 모델이며 실제 변형 형상·실측 물성·파손 검증은
PHYSICS_DEVELOPMENT_PLAN.md의 다음 단계에 기록되어 있다.

From the repository root, run (requires [`uv`](https://docs.astral.sh/uv/)):

```bash
uv run python scripts/run_validation.py
```

`uv run` synchronizes the project environment, including the default `dev` dependency group containing `pytest` and `trimesh`, before launching the runner. If an existing virtual environment lacks pytest, run `uv sync` first or use the command above instead of calling Python directly.

The script executes the project's available Python tests, numeric checks, scenarios, agent process demo, advanced demo, and optional native backend smoke checks. Each command has a timeout. Missing optional backends are marked `skipped`, not failed. By default, it creates `verification_results/verification_results_YYYYMMDDTHHMMSSZ.zip` under the repository root. The `verification_results/` directory is created automatically and excluded from Git by `.gitignore`. The ZIP contains:

- `summary.json`: command-level pass/fail/timeout/skipped and duration; also per-testcase pytest counts (including skips) when pytest emits a JUnit report
- `pytest-junit.xml`: pytest per-test outcomes (when pytest runs), preserving skipped test reasons
- `environment.json`: Python, platform, CPU count, dependency versions, git commit
- `logs/*.log`: per-command stdout and stderr, including errors

Upload the generated ZIP from `verification_results/` in the conversation. Previous ZIP files are retained there for comparison. You can override the destination with `--output path/to/result.zip`. Existing ZIP files saved directly in the repository root are not moved automatically. The script uses only the Python standard library itself; project tests still need their normal dependencies.

For a short run:

```bash
uv run python scripts/run_validation.py --profile quick
```

To skip optional native checks:

```bash
uv run python scripts/run_validation.py --skip-native
```

The runner returns nonzero when any executed test fails, times out, or cannot start due to missing required dependencies, **but still produces a ZIP**. Inspect the ZIP before sharing: test output can include local file paths, exception messages, and other diagnostic details. The runner does not intentionally include environment variables, usernames, hostnames, or project source files. This is a diagnostic collector, not a security sanitizer.

New functionality should add its automated verification to the existing test suite or extend this runner with a bounded test command. Do not treat test success as proof that all physics are correct.

## Interpreting optional checks

- A passing `pytest` command can still have skipped *test cases*. Check `results[].testcases.counts.skipped` in `summary.json` and `pytest-junit.xml` for the details. `trimesh` is now a default development dependency under `uv run`, so the GLB export test should normally execute; other Python invocation methods can still omit it.
- Chrono, Newton and Cantera are optional native integrations, not installed by the default `uv` project environment; missing packages are reported as **skipped** and are **not automatically considered a product defect**. Validating them requires separate platform-compatible installations and a new ZIP.
- Tests passing does **not** establish scientific validity or that the full System A research requirements are complete.


## v0.6 추가 검증

`tests/test_gas_transport.py`가 기본 `pytest`에 자동 포함됩니다. `scripts/validate_advanced_numeric.py`에 3D 기체 종별 질량 보존과 반응기→기체 공간장 원소 보존 검증 2개가 추가되어 총 9개입니다. `advanced-demo`도 CO₂/H₂O 공간장 방출을 실행하므로 기존 원클릭 ZIP 명령 그대로 새로운 기능의 결과를 수집합니다.


## v0.7 geometry checks

The full profile now includes `shape_demo` in addition to the earlier advanced-demo checks. The same command `uv run python scripts/run_validation.py` tests all 17 new `tests/test_voxel_dynamics.py` cases, runs 15 advanced numeric checks and emits the shape demo's logs into the ZIP. The full example geometry and OBJ files remain in `output/validation_shape/` (not included in the diagnostic ZIP by default); they can be regenerated with `uv run python -m systema shape-demo`.


## v0.8 validation scope

The same `uv run python scripts/run_validation.py` command now automatically includes the new spatial oxygen intake, reaction-heat partition, and snapshot replay tests in `pytest`, plus five new advanced numeric invariants. No new flags or manual test steps are required. Inspect the resulting ZIP's `summary.json` and `logs/advanced_numeric.log`.


## v0.9 surface and thermal transport checks

The full validator now runs `surface_demo` (logs in `logs/surface_demo.log`) alongside the existing demos. Pytest includes moving voxel-face exchange, bounded O₂ uptake, surface-weighted exhaust/heat, heat advection and Boussinesq buoyancy regression tests. The advanced numeric checker now has **27** scoped checks. Optional native backends remain independently installable and are skipped when absent.


### v0.10

`full` 프로필은 이제 `mixture-demo`를 포함해 10개 검증 작업(네이티브 3종 제외)을 실행한다. 새 테스트는 혼합물의 종별 질량·감열에너지 보존과 화학종 외부 유입의 경계 감열량을 확인한다. 실행 명령은 동일하다: `uv run python scripts/run_validation.py`. 검증 ZIP의 기본 저장 위치도 `verification_results/`로 유지된다.


### v0.11

The default **full** profile also runs `reactive-energy-demo`, examining the opt-in gas/parcel energy ownership and recording its report under `output/validation_reactive_energy`. Recommended PC command remains `uv run python scripts/run_validation.py`. Output ZIP stays inside `verification_results/`.


### v0.12

기존 명령 `uv run python scripts/run_validation.py`은 `thermochemical_demo`도 실행하여 **12개 기본 실행 작업**과 별도의 선택적 네이티브 검사 3개를 수행한다. 신규 단위 테스트에는 화학 기준에너지/반응열 중복 방지, 물의 잠열 평탄부, 메모리 스냅샷 독립성, v7→v8 이어 실행 검증이 포함된다. 고급 수치 검증은 **38개** 항목이다. 생성된 ZIP은 이전과 같이 `verification_results/`에 저장된다.


### v0.13 신규 검증

전체 프로필은 `retirement_demo`를 추가 실행하며, `tests/test_retired_reactive_energy.py`의 고체 소멸·잔여 기체 감열·잠열 링크 정리·스냅샷·정확한 열용량 0 경계 검증을 포함한다.

```bash
git pull origin main
uv run python scripts/run_validation.py
```

결과는 기존과 동일하게 `verification_results/`에 생성된다. 이전 ZIP의 `environment.json.git_commit`과 현재 `git rev-parse HEAD`를 비교해 **낡은 버전에서 실행한 결과를 최신 검증으로 취급하지 않는다**.

## v0.14 integration coverage

The full profile additionally runs `retired_gas_demo`, which checks explicit
post-retirement transfer of retained gas inventory with local sensible and
chemical-reference energies. Parameterized regression tests cover partial and
complete release, snapshot v10 and legacy v9, invalid transactions, heat-grid
capacity mismatch and zero-material stranded heat. The default PC command
remains `uv run python scripts/run_validation.py` and reports are retained in
`verification_results/`.


### v0.15 대규모 통합 검증

`uv run python scripts/run_validation.py` 전체 프로필에서 `composite-demo`도 자동 실행합니다. 동일한 결과 ZIP에 216개 단위 테스트와 기본·고급 수치 검증, 새 데모의 예외/로그가 포함됩니다. `composite-demo`의 외부 엔진 변경 이벤트는 프로토콜만 확인하며 실제 전문 물리 엔진에 적용하지 않았습니다.

## v0.16 native World probe

The full validation profile additionally checks `native_world_chrono` using `scripts/smoke_native_world.py`. This performs a real `World.advance()` through PyChrono if `pychrono` is installed in the active environment, otherwise is explicitly `skipped`. A mock-based unit test is **not** a substitute for this native smoke test.

## v0.17 native voxel collision validation

`uv run python scripts/run_validation.py` automatically includes `native_voxel_chrono` in the full profile. When PyChrono is installed in the interpreter used by `uv run`, this checks real compound-voxel collision with a ground plane, rebuild after a geometry edit, and fragment re-registration. Otherwise it is **skipped**, not passed. The suite now contains **five** optional native jobs in the full profile (Chrono, Newton, Cantera, native World Chrono, native voxel Chrono). Native test failures include logs in `verification_results/*.zip`.



## v0.18 실제 PyChrono 신규 검증

`native_contact_chrono`는 실제 `ReportAllContacts` 접촉 콜백 및 다중물리 `observe_only` 실행을 검사. `native_joint_chrono`는 실제 `ChLinkTSDA` 거리 관절과 변동 시 재등록을 검사. 두 검증은 PyChrono 설치 시 **필수로 실행**되며, 미설치 시 `skipped`로 기록된다. 기존 macOS Conda 환경에서 `uv run --no-project --python "$CONDA_PREFIX/bin/python" python scripts/run_validation.py`로 전부 실행 후 ZIP 제출.

## 자동 네이티브 검증 (GitHub Actions)

`.github/workflows/native-chrono.yml`은 `main`의 소스/테스트/스크립트
변경 및 수동 실행에 대해 실제 Linux x86_64 + Python 3.12 환경을
준비하고 Chrono 10.0/Cantera/Newton/Warp를 설치하여
`scripts/run_validation.py --profile full`을 수행합니다.

실패·성공 여부와 무관하게 `native-linux-validation` 아티팩트에
검증 ZIP을 저장합니다(기본 보관 14일).
`system-a-reference-tests`는 Python 3.11/3.12/3.13의 테스트·수치
시연을 별도로 실행합니다. Linux의 네이티브 스모크 통과만으로
macOS ARM64나 NVIDIA CUDA, 복잡한 FEM/FSI 정밀도를 보증하지 않습니다.

## v0.42 — 전 영역 연속 검증 및 실패 분석

전체 실행기는 일반 물리/생태/수치/감각 테스트 외에
`voxel_vision`, `terrain_glb`, `plant_colliders`,
`regional_climate`, `soil_transport`, `living_world_stress`,
`voxel_audio` 스모크를 실행합니다.

동일한 Linux GitHub Actions 실행기에서는 실제 설치된
Chrono 10, Newton, Cantera를 별도로 검증합니다. Actions의 성공은
**Linux의 정해진 작은 테스트 장면에서 실행 가능**하다는 뜻이며,
사용자 macOS ARM64의 SWIG 바인딩/경계나 대규모 계산·현실
실험 정확도는 별개입니다. 실패한 작업의 로그 하단은
Actions 콘솔에도 출력되고 전체 ZIP도 아티팩트에 보관됩니다.


## v0.43–v0.52 신규 전 영역 스모크

전체 프로필은 sediment_terrain, soil_excavation, snow_melt,
proprioception, ballistic_ccd, contact_soil, transaction_batch,
snow_thermal, voxel_dda, plant_shadow 작업을 실행합니다.
CI 성공은 등록된 작은 테스트 범위에서의 실행·내부 보존을 뜻하며
현실 실험 정확도·대규모 세계 장기 안정성 또는 모든 플랫폼
일관성의 검증을 뜻하지 않습니다.
