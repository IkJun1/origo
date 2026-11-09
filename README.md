# 인간시뮬레이션 — System A

> **최종 개발/완료 기준(SA-1.0):** [`docs/SYSTEM_A_FINAL_ACCEPTANCE.md`](docs/SYSTEM_A_FINAL_ACCEPTANCE.md) — 12개 영역·48개 승인 게이트 + 10개 통합 시나리오. 완료 표시는 [`docs/SYSTEM_A_ACCEPTANCE_EVIDENCE.json`](docs/SYSTEM_A_ACCEPTANCE_EVIDENCE.json)에 검증 증거가 있을 때만 허용한다. `docs/MASTER_MILESTONES.md`와 `docs/STATUS.md`는 중간 개발 기록이며 이 고정 목표를 대체하지 않는다.

> **통합 개발 산출물 v0.70 / 3D 자연환경 관찰과 재생·일시정지·배속을 지원하는 축약 다중물리 연구용 구현.**
>
> **중요:** 이 패키지는 8개 물리 분야의 일부 현상을 실제 계산하는 **연결된 CPU 레퍼런스**이며, 합의한 **현실 수준의 범용 3D 다중물리 세계가 완성되었다는 의미는 아닙니다.** `docs/STATUS.md`에 구현/검증/미구현을 구분했습니다. 아직 충족되지 않은 부분은 임의로 요구사항에서 제외하지 않았습니다.

## 프로젝트 방향

그래픽 품질이 아닌 물리 인과성과 일관성에 중심을 둡니다. 목표는 인간형 AI가 평생에 걸쳐 탐색, 가공, 생존, 상호작용할 수 있는 지속적 3D 물리 세계입니다. 원자·분자를 직접 계산하지 않지만 고전역학, 고체/재료, 유체, 열, 화학, 광학, 음향, 전자기학의 거시적 상호작용을 지향합니다. 동물은 임시로 규칙 기반 행동 제어를 사용하며 **System B = Human Body(인간 신체·생리)**, **System C = Human Intelligence(인간 지능·학습·언어 발달)**는 별도 범위입니다. System A의 물리 세계에서 B의 신체가 감각·운동을 담당하고, C는 B를 통해 감각을 받고 신체를 제어합니다.

기존 v0.1 기준 구현 기능: Python/NumPy 강체 기준 솔버(선형·각운동, 탄성 접촉, 마찰, 컴플라이언트 거리 관절, sweep-and-prune), 미소변형 선형 사면체 FEM, 복셀 분리/마모, 1mm급 국소 표면 마모장, 보존형 2D 표면수 이동, 열교환·상변화, 원소 균형을 검사하는 화학 반응망, RGB 핀홀 카메라, 지연 음향, 기초 전기장·자기쌍극자·회로, 식생/포식/미생물/질병 집합 모델, 규칙 기반 동물 제어, 64×64 지역의 결정론적 지연 갱신, 저장/복원, 10개 시나리오, local observer 웹 UI, GLB 내보내기.

## 바로 실행하기 (uv 권장)

Python 3.11+과 `uv`가 설치된 개발 PC의 저장소 루트에서:

```bash
uv sync                     # 프로젝트 및 개발용 pytest 의존성 설치
uv run python scripts/run_validation.py
```

기본 검증 ZIP은 `verification_results/` 폴더에 자동 저장되며 Git에서 제외됩니다. `uv run`도 환경과 의존성을 자동 동기화하므로 이후에는 두 번째 명령어만 실행하면 됩니다. 자세한 내용은 `docs/VALIDATION_WORKFLOW.md` 참고.

다른 실행 예시:

```bash
uv run pytest -q
uv run python -m systema shape-demo --out output/shape_demo
uv run python -m systema scenarios
uv run python -m systema demo --seconds 2 --out output/demo
uv run python -m systema export-glb --out output/scene.glb
uv run python -m systema background --days 3650
uv run python -m systema serve --port 8765
```

`numpy`, `scipy`, `Pillow`만으로 핵심 계산이 동작하며 `trimesh`는 GLB 내보내기용입니다. GLB 내보내기 기능은 `uv sync --extra mesh`로 해당 선택 의존성을 설치하면 됩니다. CUDA 없이도 CPU 레퍼런스는 동작합니다.

## 주요 명령

| 명령 | 동작 | 결과 |
|---|---|---|
| `uv run python -m systema demo` | 물리·열·화학·음향·수문·전기 통합 실행 | `output/demo/{before,after}.png`, `world.json`, `report.json` |
| `uv run python -m systema shape-demo` | 점유 복셀 접촉·형상 가공·관성·OBJ 메시 검증 | `output/shape_demo/` |
| `uv run python -m systema surface-demo` | 이동 복셀 표면·기체/열 수송·부력 피드백 시연 | `output/surface_demo/` |
| `uv run python -m systema scenarios` | 10개 대표 물리 행동 실험 | `output/scenarios.json` |
| `uv run python -m systema export-glb` | 생태 환경·물체 메시 GLB 생성 | `output/scene.glb` |
| `uv run python -m systema background --days 3650` | 10년 가상 시간 후 지연 지역 상태 갱신 | `output/background.json` |
| `uv run python -m systema benchmark` | CPU 기준 시뮬레이션 처리량 | JSON stdout |
| `uv run python -m systema inspect path` | 저장된 월드 읽기 | JSON stdout |
| `uv run python -m systema serve` | 로컬 웹 관찰자/디버그 제어기 | http://127.0.0.1:8765 |
| `uv run python scripts/validate_numeric.py` | 물리 수치 불변량/수렴 검증 | `output/numeric_validation.json` |
| `uv run python scripts/check_backends.py` | 설치된 Chrono/Newton 실험 | `output/backends.json` |

## 고성능 PC에서 전문 엔진 사용

### Chrono

공식 PyChrono 설치 경로는 Conda입니다. **PyPI `projectchrono`는 자리표시자 패키지**이므로 설치하지 마세요.

```bash
conda create -n system-a-chrono python=3.12 -y
conda activate system-a-chrono
conda install projectchrono::pychrono -c conda-forge
python -m pip install -e '.[test,visualize]'
uv run python scripts/check_backends.py
```

### Newton

```bash
python3.12 -m venv .venv-newton
source .venv-newton/bin/activate
python -m pip install -e '.[test,visualize]'
python -m pip install 'newton>=1.7,<1.9'
uv run python scripts/check_backends.py
```

Newton의 Warp 설치 조건은 드라이버·CUDA 지원 조합별로 다릅니다. NVIDIA R580 미만이면 최신 표준 Warp 휠과 충돌할 수 있어, 정확한 버전을 공식 설치 안내와 비교해야 합니다. `docs/ENGINE_INTEGRATION.md` 참고.

두 어댑터는 **직접 설치한 엔진과 연결되는 예제 구현**이지만, 현재 컨테이너에는 해당 라이브러리가 설치되지 않았고 실제 호출을 검증하지 못했습니다. World가 사용하는 기본 CPU 엔진을 자동으로 교체하지는 않습니다.

## 저장·재시작

- `World.save()/load()`는 지역, 물체, 변형 기하, 표면 패치, 물질, 동물, 이벤트, 소리 등을 JSON으로 저장합니다.
- `CoupledSimulator.save()/load()`는 추가로 열, 표면수, DC 회로, 기체 공간장·화학 원소 장부, 진단값까지 저장합니다.
- 원자적 temp-file rename을 사용합니다. `World`의 스냅샷은 현재 `version=2`, `CoupledSimulator`는 현재 `version=3`이며 이전 스키마 복원 경로를 제공합니다.
- 이 버전은 대규모 월드용 분산 DB, 바이너리 스냅샷, 전역 사건 그래프를 제공하지 않습니다.

## 문서

- **[System A 최종 합격 기준 SA-1.0](docs/SYSTEM_A_FINAL_ACCEPTANCE.md):** 48개 고정 게이트·10개 통합 실험의 최종 완료 조건. 부분 구현과 최종 승인 판정을 혼동하지 않는다.
- **[System A 구현 진행표](docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md):** 이미 구현·회귀 검증한 하위 기능은 `[x]`, 아직 필요한 최종 조건은 `[ ]`로 관리한다.
- **[승인 증거 등록부](docs/SYSTEM_A_ACCEPTANCE_EVIDENCE.json):** 최종 게이트/실험을 승인할 때 검증 데이터와 재현 근거를 등록한다.


- `docs/STATUS.md`: **실제 구현/검증/미검증/미완성 범위의 정확한 표**
- `docs/ARCHITECTURE.md`: 소유권·결합/시계·지역 스케줄러·B/C 계약
- `docs/NUMERICS.md`: 수치 모델, 보존량, 근사의 한계
- `docs/ENGINE_INTEGRATION.md`: Chrono/Newton/전문 솔버 결합 설계, 설치 및 위험
- `docs/TEST_RESULTS.md`: 실제 측정값·테스트 환경·제약
- `docs/DEVLOG.md`: 진행 내역과 세션 재개 지점
- `docs/RESEARCH_SOURCE_v0.1.md`: 이전 엔진 조사와 링크
- `docs/SOURCES.md`: 공식 문서 참고 링크

## 안전 및 학술적 주의

시뮬레이터 결과는 **현실 세계의 건축 안전, 생체손상, 화재 안전, 감염병 의사결정에 사용하면 안 됩니다.** 물성값과 축약 모델은 검증된 실측 데이터가 아닌 경우가 많습니다. 10개 시나리오의 실행 성공은 창발적 발명·의사소통의 발생이나 정밀 재료 파괴의 검증을 뜻하지 않습니다.

## 라이선스

직접 작성한 소스는 MIT (`LICENSE`). 외부 전문 엔진·데이터는 ZIP에 포함하지 않았으며 각각의 라이선스·저작권·배포 의무를 확인해 별도 설치해야 합니다.

---

## v0.2 추가 구현 (2026-11-08)

이번 릴리스는 기존 v0.1 소스에 **실제 실행 가능한 코드를 추가**한 업데이트입니다. 기존 8개 물리 범위와 10개 시나리오를 삭제하거나 축소하지 않았습니다.

- `src/systema/field_solvers.py`: 3D 유한체적 열전도, 3D 정전기 Poisson 방정식, 3D 비압축성 MAC 격자 유동(반라그랑주 이류/점성/압력투영). 격자 크기·경계·모델 한계는 소스 docstring 참고.
- `src/systema/reactive_objects.py`: 고체·기체 화학 종 구분, 유한 반응망, 질량/원소 보존, 고체 질량 및 복셀 외형의 근사 갱신.
- `src/systema/fracture_fem.py`: 기존 사면체 FEM에 비가역 손상·강성 저하·요소 연결 성분 추출 추가. 실제 연속 균열 자동 재메시나 완전한 동적 파괴는 **아직 아님**.
- `src/systema/disturbances.py`: 산불·홍수·병원체의 시간표가 있는 광역 사건 전파 근사. 방문 순서에 따른 역사 생성 방지.
- `src/systema/regional_flux.py`: 청크 간 보존형 이동 장부와 원자적/트랜잭션 적용, 임의 방문 순서에 독립적인 자원 이동. 이동량 자체는 별도 물리 모델에서 계산해야 함.
- `src/systema/external_coupling.py`: Cantera 정압이 아닌 **밀폐 정적 부피 반응기** 실행 경로와 preCICE Python Participant의 메쉬/읽기/쓰기/반복 체크포인트 복원 어댑터. 네이티브 라이브러리와 직접 통합 검증 **미실시**(mock API 단위 테스트는 통과).
- `src/systema/mesh_interchange.py`: 3D 복셀 형상 → OBJ와 물리 속성(질량·중심·관성·현재 상태) JSON 내보내기. 외부 엔진에서 동적으로 변경된 형상의 재등록은 **추가 작업 필요**.
- `CoupledSimulator`: 국소 3D 열장-집중 열 상태 에너지 교환, 새 3D 필드 상태, 고체/가스 반응 물체, 저장/복원 통합.

새 명령:

```bash
uv run python -m systema advanced-demo --out output/advanced_demo
uv run python -m systema export-engine --out output/engine_scene
uv run python scripts/validate_advanced_numeric.py
uv run python scripts/smoke_optional_backends.py --backend chrono  # Chrono 설치된 PC에서만
uv run python scripts/smoke_optional_backends.py --backend newton  # Newton 설치된 PC에서만
uv run python scripts/smoke_optional_backends.py --backend cantera # Cantera 설치된 PC에서만
```

`output/advanced_demo/`에 고체/기체 반응, 열·유체·전기장 계산, 청크 지연 사건 샘플, 결합 스냅샷이 저장됩니다.

**중요한 제약:** 이번 신규 3D 유체 모델은 단상 일정 밀도 폐쇄 박스 근사이며 자유수면, 움직이는 장애물의 유체-구조 연성은 미지원입니다. 전기장은 정전기이며 전체 Maxwell 시간 영역 솔버가 아닙니다. 화학의 고체 형상 변화는 격자상 형태 근사이며 실제 반응 전선·열화학 총에너지 수지는 아직 미완성입니다. FEM 손상은 균열면 재메시를 대체하지 않습니다. 네이티브 Chrono/Newton/Cantera/preCICE는 현재 환경에서 실제 호출 검증하지 못했습니다.

고충실 외부 물리 시스템 통합은 **기능 축소가 아닌 그대로 유지되는 최종 연구 요구사항**입니다. `docs/STATUS.md`, `docs/DEVLOG.md`, `docs/V02_TECHNICAL_NOTES.md` 참고.


## v0.3 agent process boundary

Run `uv run python -m systema agent-demo --steps 10` to verify JSON-lines sensor/action exchange with a separate child process. See `docs/V03_IMPLEMENTATION.md`. This is an API separation, **not an OS security sandbox**.


## v0.4 workstation follow-up

See `docs/V04_IMPLEMENTATION.md` for the validated agent protocol fixes and cached sparse 3D MAC pressure projection. Run `uv run python -m pytest -q tests` and the updated `request.md` on the workstation.


## v0.6 기능 진척: 화학 반응 생성물의 3D 기체 수송 (2026-11-08)

`gas_transport.py`의 기체 종별 몰농도 장과 `CoupledSimulator`의 반응 생성물 방출 인터페이스를 연결했습니다. 현재 축약 3D 유동을 따라 CO₂·H₂O가 보존형으로 이동·확산하고, 반응 객체의 가스 재고에서 배출량이 정확히 차감되어 이중 계산을 방지합니다. 화학/기체 원소량 통합 장부, 스냅샷 버전 3, `advanced-demo` 공간 배출, 6개 새 회귀 테스트와 2개 새 수치 체크를 추가했습니다.

- **로컬 검증:** 110개 pytest 통과, 고급 수치 체크 9/9 통과 (`docs/V06_IMPLEMENTATION.md`).
- **여전히 미구현:** 기체 밀도·압력 피드백, 산소 재공급, 고체 표면의 실제 연소 전선, 발열/가스 에너지 수송, 개방 경계 및 전체 세계 통합 보존.

실행: `uv run python scripts/run_validation.py` → `verification_results/` 내부 ZIP 업로드.


## v0.7 (2026-11-08) — 점유 복셀 기반 강체 결합

- 새로운 `voxel_contacts.py`: 회전된 점유 복셀의 지면·구·다른 점유 복셀 접촉(범용 삼각 메시 솔버는 아님).
- 물체 가공/파괴/반응 후 COM·질량·관성텐서와 충돌 형상 자동 동기화; 회전 중 가공 시 debris 선운동량 장부 개선.
- 실제 점유 체적에 기반한 부력 계산(회전된 큐브 부분 침수는 선형 근사).
- `shape-demo`와 새 단위 테스트 17개, 고급 수치 체크 6개 추가. 실제 구현/한계는 `docs/V07_IMPLEMENTATION.md`.

**전체 System A 완성이 아님:** 임의 삼각 메시 충돌, CCD, 동적 파괴·재메시, 강결합 유체-구조 연동, 세계 규모 지형 및 생태계 개체 물리는 여전히 미충족이다.


## v0.8: 3D oxygen supply and localized reaction heat (2026-11-08)

- Optional `link_reactive_oxygen(body_id, fluid_id, cell, max_moles_per_s)` draws available O₂ from a 3D gas cell and returns any unused intake.
- Optional `link_reaction_heat(body_id, heat_field_id, cell, fraction)` places a fraction of reaction heat in a 3D heat cell instead of the object.
- Coupled snapshots are **v4** (previous v1–v3 remain loadable).
- These are bounded cell-to-parcel transfers, **not** physical free-front combustion CFD or a complete energy ledger.
- See `docs/V08_IMPLEMENTATION.md` for test results and explicit limits.

Run the all-in-one workstation validation (produces a ZIP under `verification_results/`):

```bash
uv run python scripts/run_validation.py
```


## v0.9: 움직이는 물체 표면을 통한 화학·열·유동 교환

- **새로운 표면 결합:** 점유 복셀의 노출된 면이 물체의 이동·회전·가공 후 실제 어떤 3D 유동 격자 셀에 속하는지 매 단계 계산. 노출 면적에 비례한 O₂ 공급 제한과 CO₂/H₂O 배출, 공간적 반응열 분배.
- **유체 열 이동:** 일정 체적열용량의 3D 격자에 한해 보존형 감열 이류 추가. Boussinesq 부력으로 국소 온도 → 유체 수직 속도 → 온도장 이동의 제한적 피드백 지원.
- **시연 및 검증:** v5 결합 스냅샷(v1~v4 읽기), `surface-demo`, 150개 단위 테스트 및 27개 고급 수치 검증.
- **미구현:** 실제 화염 전선·물질별 기체 엔탈피·압축성 기체·개방 경계·정밀 표면 교차·전역 에너지 보존. **전체 System A 완성이 아님.**

```bash
uv run python -m systema surface-demo --out output/surface_demo
uv run python scripts/run_validation.py
```

구현·검증·제약은 `docs/V09_IMPLEMENTATION.md` 참고.


## v0.10 업데이트 — 혼합 기체의 화학종별 감열 수송

- `MixtureThermalLink`를 통해 v0.9의 일정 열용량 열 이류와 별도로 **화학종의 몰 열용량·이류·확산에 따른 감열 이동**을 일관되게 수송하는 선택적 3D 모델 추가.
- 같은 닫힌 격자 안에서 물질과 감열에너지가 함께 이동하며, 혼합비 변화에 따라 유효 체적 열용량이 갱신됨. 기체 외부 유입·배출의 경계 감열량은 별도 진단으로 공개.
- `CoupledSimulator` 스냅샷 v6 및 기존 v1~v5 읽기 지원. 새 예제 명령: `uv run python -m systema mixture-demo`.
- 전체 자동 PC 검증: `uv run python scripts/run_validation.py` (검증 ZIP은 `verification_results/`에 생성).
- **물리적 한계:** 고정 `cv` 감열만 검증. 실제 압축성, 온도 의존 열용량, 형성/잠열, 반응 물체와 자동 양방향 에너지 소유권, 밀도/압력 유동 피드백은 미구현. 자세한 내용은 `docs/V10_IMPLEMENTATION.md`.


## v0.11: 반응 기체 경계의 감열에너지 동반 거래 (2026-11-08)

- 이전 `link_surface_exchange` + `link_mixture_thermal_transport` 연결에 `link_reactive_sensible_energy(body_id, flow_id)`를 추가하면 물체에서 기체로 이동한 산소/생성물의 **몰수와 감열에너지를 양쪽 소유자 사이에서 쌍으로 이전**한다.
- 산소 인출/반환, 생성물 배출, 화학 반응열 분배 후 반응 물체와 공간 열장 사이의 축약 감열 보존 잔차를 계산한다.
- 새 명령: `uv run python -m systema reactive-energy-demo`. 기본 전체 검증: `uv run python scripts/run_validation.py`. 결과 ZIP은 `verification_results/`에 생성한다.
- **전역 에너지 보존 또는 현실 연소 CFD 완료 아님.** 고체·기체 내부 즉시 열평형, 상수 열용량과 지정 반응열을 사용하는 선택적 축약 모드이며 형성 엔탈피, 잠열, 압력일, 압축성 유동은 미구현. `docs/V11_IMPLEMENTATION.md` 참고.


## v0.12: 기준 화학에너지와 물의 융해 잠열 (2026-11-08)

- `enable_reactive_reference_energy()`를 명시적으로 활성화하면, 기존 유한 화학 반응의 지정 반응열이 *화학 기준에너지 → 감열* 변환에 해당하는지 검사한다. **중복 열원을 추가하지 않는다.**
- `register_phase_water()` 및 `link_phase_water()`는 반응 물체 또는 일반 열 물체와 얼음/물 융해 저장소 사이의 엔탈피 보존형 전도를 제공한다. 스냅샷 v8, 기존 v1~v7 읽기.
- 화학종 몰수의 인메모리 스냅샷 딕셔너리 공유 버그 수정. 신규 `thermochemical-demo`와 단위·고급 수치·원클릭 검증 통합.
- **중요:** 유효 화학에너지는 기존 축약 반응열에 맞춰진 장부용 기준값이지 실측 형성 엔탈피가 아니며, PhaseWater는 실제 복셀 구조·증발과 연결되지 않은 0°C 융해 모델이다. 전체 에너지 보존이나 현실의 연소·상변화 CFD가 완성된 것은 아니다.

```bash
uv run python -m systema thermochemical-demo --out output/thermochemical_demo
uv run python scripts/run_validation.py
```

상세 범위: `docs/V12_IMPLEMENTATION.md`.


## v0.13: 고체 소멸 후 열화학 에너지 소유권 유지 (2026-11-08)

소모된 고체의 강체·열 노드를 제거하더라도 잔여 반응 기체, 감열 에너지, 기준 화학에너지와 융해 잠열 저장소가 계산에서 빠지지 않도록 **퇴역 소유권 장부**를 추가했습니다. 열용량이 정확히 0이 되는 경우에는 잔여 열을 주변 격자로 이전합니다. `reactive_energy_breakdown()`은 추적 범위별 에너지 기여를 반환합니다.

```bash
uv run python -m systema retirement-demo --out output/retirement_demo
uv run python scripts/run_validation.py
```

상세 구현, 검사 및 제약은 `docs/V13_IMPLEMENTATION.md`를 참조하세요. v0.13은 범용 열화학이나 실제 상변화의 최종 구현이 아닙니다.

## v0.14 — retired material's residual gas ownership (2026-11-08)

After a reactive solid retires, its retained gas inventory can now be transferred
into its aligned 3D MAC gas field using `CoupledSimulator.release_retired_gas()`.
Species moles, carried sensible heat and fitted chemical reference energy are
moved as one explicit ownership transaction; the world's general matter/energy
ledger is **not** complete.

```bash
uv run python -m systema retired-gas-demo --out output/retired_gas_demo
uv run python scripts/run_validation.py
```

The full validator includes the new demo and new regression tests automatically.
Snapshots v1–v9 still load; releasing gases from a **legacy v9 retired owner**
needs the caller to provide the missing source temperature explicitly.
See `docs/V14_IMPLEMENTATION.md` for limitations and exact evidence.


## v0.15 — 이종 재료·동적 연결성·형상 엔진 계약 통합

단일 복셀 물체 내 재료별 밀도/질량/관성, 재료별 마모와 충돌 물성, 가공 이후 선택적 연결 성분 분리 및 파편 강체 등록을 공통 경로로 연결했습니다. 외부 엔진 OBJ에는 면별 재료 메타데이터를 추가했고, `GeometrySync`가 추가/수정/삭제 변경 사항을 승인 가능한 트랜잭션으로 구성합니다. **실제 네이티브 엔진의 임의 메시 동적 충돌은 아직 실행되지 않았습니다.**

```bash
uv run python -m systema composite-demo --out output/composite_demo
uv run python scripts/run_validation.py
```

새 고체를 만들려면 `VoxelSolid.from_material_grid(material_names, pitch)`를 사용하고, 연결부 절단 후 강체 분리가 필요하면 `World.engrave(..., split_disconnected=True)`를 사용하세요. 외부 열/화학 소유자가 등록된 물체는 자원 이동 명세가 확보되기 전까지 분리를 안전하게 거부합니다. 상세: `docs/V15_IMPLEMENTATION.md`, `docs/MASTER_MILESTONES.md`.

## v0.16: 선택적 Chrono 월드 주역학 경로

구형 강체·관절 없는 장면에서는 `world.use_native_mechanics('chrono')` 후 `world.advance(dt)`가 CPU 역학 적분이 아니라 설치된 PyChrono의 계산 결과를 사용한다. 물체 추가·삭제 및 물성 변경 시 재등록하며 외력/토크 및 회전 상태를 동기화한다. **복셀 메시·복합 재료·관절·네이티브 충돌 이벤트·CoupledSimulator 통합은 미지원**이며, 지원되지 않는 장면에서는 오류를 낸다. PyChrono가 설치되지 않았다면 CPU 기준 경로를 그대로 사용한다.

검증 ZIP: `uv run python scripts/run_validation.py`; Chrono가 설치된 환경이라면 `native_world_chrono`가 실행된다. 자세한 구현·실측 검증의 한계는 `docs/V16_IMPLEMENTATION.md`.

## v0.17 — 네이티브 Chrono 복셀 충돌체 통합 (2026-11-08)

- 세계의 점유 복셀을 재료별 직육면체 집합으로 변환해 `ChBody.AddCollisionShape`에 등록할 수 있는 선택적 실행 경로 추가. 빈 셀은 비어 있고 재료별 마찰과 전체 질량·관성텐서를 사용한다. 추가·삭제·가공·분리된 강체는 재등록한다.
- 현재 PyChrono가 설치되지 않은 CPU 환경에서 235/235 pytest, 50/50 고급 수치, 15/15 필수 작업 통과. **실제 PyChrono 네이티브 충돌은 아직 미검증**이며 원클릭 결과의 `native_voxel_chrono`를 확인해야 한다.
- `uv run python scripts/run_validation.py` 실행. 상세 구현·한계: `docs/V17_IMPLEMENTATION.md`.



### v0.18 — Chrono 접촉 관찰·거리 관절·다중물리 실행 경로

`World.native_contact_observations()`가 실제 PyChrono 접촉 콜백의 위치·법선·국소 반력 데이터를 CPU 임펄스와 분리해 전달한다. `CoupledSimulator.step(..., native_contact_mode='observe_only')`와 `advance`는 Chrono 단독 역학 적분과 열/화학/유체의 시간 진행을 결합하되, 네이티브 반력으로 임펄스/마모/소리를 **추정하지 않는다**. `DistanceJoint`는 Chrono `ChLinkTSDA` 스프링-댐퍼로 구현되고 수정 시 자동 재등록된다. `native_contact_chrono`, `native_joint_chrono` 실제 패키지 검증은 로컬 네이티브 설치가 없어 다음 사용자 PC ZIP에서 확인 필요. 상세: `docs/V18_IMPLEMENTATION.md`.

## v0.19–v0.22 통합 물리·생태·진단 업데이트 (2026-11-08)

- **v0.19 지형 공통화:** 선택적 3D 연속 지형/표면 재질/법선,
  CPU 강체 및 점유 복셀 지형 접촉, 수문·지역 메타데이터 연동.
  Native Chrono 지형 충돌은 오구현을 피하기 위해 명시적으로 거부.
- **v0.20 물/생태 물질량 소유권:** 같은 표면 격자로 연결된 토양수
  침투, 명시적 탄소/물 원장을 가진 개별 식물 모형.
  지역 집계 생태 모형과 분리되어 중복 생물량으로 간주하지 않음.
- **v0.21 열·물체 분리:** 외부 연결이 없는 열소유자만 물체 절단 후
  조각으로 재배분. 미지원 화학·회로·열 연결은 기존대로 거부.
- **v0.22 연산 단계 추적:** 선택적 수치 진단 및 단계별 오류 위치,
  재현 가능한 사전 스텝 스냅샷 저장(네이티브 내부상태는 미포함).

```bash
uv run python scripts/smoke_terrain_world.py
uv run python scripts/smoke_ecohydrology.py
uv run python scripts/smoke_thermal_topology.py
uv run python scripts/smoke_stage_diagnostics.py
uv run python scripts/run_validation.py --profile full
```

GitHub Actions `system-a-reference-tests`는 Python 3.11–3.13,
`system-a-native-engines`는 설치된 실제 Chrono 10/Newton/Cantera로
기본·네이티브 스모크를 수행하고 검증 ZIP을 아티팩트로 보관합니다.
최신 문서 `docs/V19_IMPLEMENTATION.md`부터
`docs/V22_IMPLEMENTATION.md`까지 실제 지원 범위와 제한을 확인하세요.

**엄격한 최종 48개 완료 기준은 아직 충족되지 않았습니다.**
시스템은 거시 3D 전 물리·생태계의 고충실 완제품이 아닌, 검증된
축약 모델과 부분적인 통합 모델을 포함한 연구용 구현입니다.

## v0.23–v0.42 추가 통합 결과 (2026-11-08)

기존 v0.18~v0.22 설명의 미검증/미지원 표기는 **당시 시점의
기록**입니다. 아래 최신 실험 결과와 구현·미구현 표기를 우선 확인하세요.

| 영역 | 2026-11-08 새로 실행 가능한 경로 |
|---|---|
| 역학/지형 | v0.23 실제 PyChrono 정적 비평면 충돌 타일, 활물체 경계 이동 시 재구축, v0.24/0.31 CPU/기본 Chrono 상태 복사 후 승인 방식 |
| 보존/물질 | v0.25 유한 대기–지표수–토양–식물 물순환, v0.27 정지 접촉의 가짜 마모 방지, v0.28 외부 물리/열 상태 고아화 예방 |
| 생태/생리 | v0.26 개별 동물에 힘으로 구동되는 강체·대사 연결, v0.30 개별 식물→동물→대기 탄소 장부, v0.38 실제 개별 식물 고정 복셀 충돌·질량 공유 |
| 대기/토양 | v0.39 전역 시드 기반 지역 일별 기후의 로컬 강우·기온·일사량 경계 연결, v0.40 수분 포화도 기반 보존형 수평 토양 확산 |
| 파동/감각 | v0.32 실제 진공 Maxwell 방정식의 주기 경계 수치 적분, v0.33 3D 음향 파동, v0.34 실제 소리 발생 이벤트→압력 소스, v0.35–v0.37 공통 지형·점유 복셀 형상·개별 재료 RGB/GLB |
| 동일 감각 형상 | v0.42 RGB 카메라와 원거리 음향 차폐의 공통 점유 복셀 사용, 가상의 bounding-sphere 사운드 차폐 제거 |
| 재현/진단 | v0.29/0.41 시뮬레이션 복합 장기 실행, 내부 물/탄소 잔차 기록, 독립 재시작 결정성 검증 |

재현 가능한 전체 검증과 실제 선택적 네이티브 라이브러리 실행은
`scripts/run_validation.py --profile full` 및
`.github/workflows/native-chrono.yml`에서 제공됩니다.

```bash
uv run python scripts/run_validation.py --profile full
uv run python scripts/benchmark_living_world.py --steps 300
uv run python scripts/smoke_plant_colliders.py
uv run python scripts/smoke_terrain_glb.py
uv run python scripts/smoke_voxel_audio.py
```

**현재 여전히 미구현인 것:** 범용 강결합 FEM/MPM 파괴, 실제 자유수면
FSI, 물성 실험 보정 및 정량적 현실 정확도, 임의 다상 화학/상변화
강결합, 완전한 동물 신체·장기·근육·운동학, 장기 고충실 기상/생태계,
수십억 셀 규모 다중 해상도 세계 운용. 기존 **12개 분야·48개
엄격 완료 기준은 전부 충족되지 않았으며 변경하거나 축소하지 않았습니다.**


## v0.43–v0.52 교차 물리·생태·감각 개발 업데이트 (2026-11-08)

| 버전 | 구현한 제한적 실제 계산 경로 |
|---|---|
| v0.43 | 유한 토사 침식·운반·퇴적, 지형·센서 동기화 |
| v0.44 | 물질 보존형 도구 토사 굴착·배치 |
| v0.45 | 유한 눈 적설·융설·지표수 이동 |
| v0.46 | 신체 국소 힘점·실제 토크와 자이로·중력 방향 관찰 |
| v0.47 | 제한된 구형 강체의 분석적 연속 충돌 TOI |
| v0.48 | 실제 CPU 지면 충격에 따른 토사 제거 |
| v0.49 | 물·탄소·토사 보존을 검사하는 다중 스텝 복사 트랜잭션 |
| v0.50 | 열물체의 실소모 열로 인한 제한적 눈 잠열 융해 |
| v0.51 | 점유 복셀의 계산량 절감을 위한 3D DDA 광선 검사 |
| v0.52 | 실제 3D 물체·지형 그림자로 개별 식물의 탄소 고정 변화 |

전체 검증은 uv run python scripts/run_validation.py --profile full 로 실행합니다.

**남은 과제:** 범용 탄소성·FEM/MPM 손상과 도구 조립,
3D 유체-구조 강결합, 전체 원소·질량·에너지 자동 분배,
동물/인간의 해부학·근육·기관, 현실 실험 기반 정량 정확도,
대규모 세계의 처리 성능과 검증된 장기 안정성.
기존 12개 분야·48개 최종 완료 조건은 축소하거나 완료 처리하지 않았습니다.


## v0.53–v0.58 — 직접 실행 가능한 통합 프로토타입

자세한 설치 및 실행 지침: **[프로토타입 Quickstart](docs/PROTOTYPE_QUICKSTART.md)**.

    uv run python -m systema living-demo --out output/living_prototype --steps 30 --export-glb
    uv run python -m systema serve --scene living --port 8765
    uv run python -m systema living-agent-demo --out output/agent.json --steps 8
    uv run python -m systema living-agent-demo --agent-script examples/agent_forward.py --out output/agent_motor.json --steps 10
    uv run python -m systema tool-demo --out output/tool_work
    uv run python -m systema timeline-demo --out output/prototype_timeline.json

- **v0.53**: 지형·표면수·토양·기후·식물·동물·복셀을 하나의 World에서
  구동하는 CPU 레퍼런스 장면. RGB, GLB, 전체 체크포인트 및 로컬 웹 관찰기.
- **v0.54**: 노출된 점유 복셀 표면에 한정한 강체 힘점·토크.
- **v0.55–0.56**: 별도 프로세스 System C 에이전트의 RAW 감각, 신체 부착
  카메라와 v3 신체 좌표계의 안전 제한 운동 명령. 제로 액션/반응형 기준 에이전트.
- **v0.57**: 통나무 가공에 의한 실제 점유복셀·질량·잔해 변화, RGB·
  음향 이벤트, 보존된 물/탄소 장부와 저장·재시작.
- **v0.58**: 관찰자 명령마다 분리된 후보 상태를 검사한 뒤만 적용하고,
  스냅샷 SHA-256과 입력을 기록해 개별 행동 번호에서 정확히 재현.

**수치 검증과 현실 정확도의 차이:** 지금은 작은 프로토타입이 실제로
기동하며 지정된 내부 상태·물질량 불변량을 보존한다는 뜻입니다.
임의의 도구 제작, 일반 3D 유체·열·구조 강결합, 생물·인간의 완전한
신체와 실측에 기반한 고충실 물성/생태는 여전히 미완성입니다.
프로토타입을 최종 48개 완료 조건과 혼동하지 않습니다.

## v0.70 — 자연환경 3D 관찰자와 시간 제어

  uv run python -m systema serve --port 8765

브라우저에서 http://127.0.0.1:8765/ 에 접속하면 WebGL 3D 지형과 실제 복셀 객체, 수면, 개별 동식물을 관찰할 수 있습니다. 재생·정지, 0.25배~8배 요청 배속, 한 스텝 진행, 마우스 카메라 회전/확대, 객체 선택, 저장/복원이 가능합니다. 외부 CDN 없이 작동합니다. 나뭇잎·동물 외형·지표 풀은 **시각적 근사**이며 기존 물리/생물 구조가 갑자기 정교해진 것은 아닙니다. 표시는 실제 World.time의 적분 결과이며 CPU 속도 한계로 설정 배속을 달성하지 못할 수 있습니다. 자세한 내용은 docs/V70_IMPLEMENTATION.md 및 docs/PROTOTYPE_QUICKSTART.md를 참고하세요.
