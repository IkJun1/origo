# Dynamic tetrahedral FEM — 개발 계약과 다음 세션 인계 (S01 부분)

> 2026-11-09, 개발 기준 `e4b2bdc9` 이후 실험적 추가. **독립적인 국소 동적 고체 모델**이며, World 강체/충돌/시각 센서에 아직 물리적으로 결합되지 않았다. System B=Human Body, System C=Human Intelligence. SA-1.0의 최종 S01/S02/K03/I01/EXP04 게이트는 미승인이다.

## 현재 구현

- `src/systema/dynamic_fem.py`: `DynamicTetSolid(TetModel, E, nu, rho, fixed_nodes, max_strain=0.08)`; 기준 3D 사면체 메쉬에 **실제 노드별 일관된 집중 질량**, 지속 변위 `displacement_m`, 속도 `velocity_m_s`, 국소 노드 위치, 응력, 운동/탄성 에너지, 외력의 일, 외부 충격량의 운동에너지 변화 및 **부호 있는 수치 에너지 잔차**를 소유한다.
- `DynamicTetSolid.apply_surface_impulse(point_local_m, impulse_n_s)`는 현재 기준 메쉬의 **외부 표면에만** 충격량을 형상함수로 분배한다. 고정점 분량은 지지 임펄스로 기록한다. 이 함수는 외부에서 독립적으로 공급한 충격량용이며 `Mechanics.last_contacts`를 자동으로 사용하는 결합 경로가 아니다.
- `DynamicTetSolid.step(dt_s, nodal_forces_n)`는 선형탄성 `M ü + K u = f`의 lumped-mass velocity Verlet 적분이다. 매개변수와 소유 상태를 사전 검사하고, 사전에 계산한 Gershgorin 상한으로 `dt <= 1.6/√(max row sum of |M^-1/2 Kff M^-1/2|)`를 강제한다. 전체 시험 변형률 주값의 절댓값을 지정한 0.08 이하로 제한하고, 뒤집힌 Tet을 거부한다.
- 정상 입력/유효 모델에서 `step`은 **새 변위·속도·시간·원장 값을 전부 계산/검증한 뒤에만 커밋**한다. 불안정한 시간 간격, NaN/Inf, 과도한 선형 변형 및 역전 Tet은 현재 상태를 보존하고 거부한다. 일반 World 단계 실패까지 트랜잭션을 확장하는 기능은 아니다.
- `to_dict/from_dict` (schema 1)는 메쉬·물성·구속·변위·속도·외력 일·충격량 일·수치 잔차·시계·스텝을 직렬화한다. 원본 TetModel을 임의로 편집하면 재등록 없이 실행하지 못하게 한다.

## 보존량과 시뮬레이션 계약

- `m_i = ρ∑_elements(V_e/4)` (각 Tet의 4절점 등분). `K = ∑_e V_e B_eᵀ D B_e`. 고정 자유도는 정확히 0이고 외력·충격량으로 이동하지 않는다.
- `T=1/2∑ m_i |v_i|²`, `U=1/2 uᵀK u`, `W_force=∫ f·du`는 단계 내 상수 외력에 대한 정확한 구간 작업. 충격량의 일은 해당 순간의 실제 운동에너지 차이 `T_after-T_before`. `Δ(T+U)-W_force`는 **부호를 보유한 적분 오차**로 기록한다. 이를 열이나 파괴 에너지라고 가정하지 않는다.
- 고정점 지지 임펄스는 외부에서 추가한 충격량 중 고정 자유도 몫의 반작용만 기록한다. 고정 경계의 연속 반력·임펄스 통합은 별도 작업이다. 현재 코드의 `linear_momentum_n_s`는 고정 지지 유무에 따라 보존되지 않을 수 있다.
- `DynamicTetSolid`이 소유한 질량과 탄성에너지는 **World/Mechanics가 현재 소유한 동일 구조물에 두 번 더하면 안 된다.** 기존 구조 분석의 `equivalent_static_window_average`도 동적 충돌의 에너지 지불 근거로 사용하지 않는다.

## 검증과 재현

```bash
uv run python -m pytest -q tests/test_dynamic_fem.py
uv run python scripts/validate_dynamic_fem.py
uv run python scripts/run_validation.py --profile quick
```

- 단위 테스트 9개: 무구속 강체 병진·선운동량/에너지, 고정점 충격량과 지지 반작용, 진동 후 비영 응력, 비정상 시간·하중의 롤백, 선형 변형률 제한, JSON 냉재시작 동일 궤적, 참조 메쉬 변경 거부, 이산 진동모드 해석해와의 시간 수렴, 외력 일 장부, 손상된 스냅샷 거부.
- 해석해: 같은 `TetModel`에서 독립적으로 구한 일반화 고유모드 `Kv=ω²Mv`를 이용하고 `u(t)=A sin(ωt)v`를 기준으로 비교한다. 모델은 0.1 m 정육면체 6 Tet, `E=1e6 Pa`, `ν=0.2`, `ρ=1000 kg/m³`, `x=0` 고정, `A=2e-5 m`, 한 진동의 1/4 주기.
- **초기 격리 테스트(2026-11-09):** GitHub의 최신 TetModel 핵심 구현을 동일 연산으로 재현한 격리 Python 환경에서 pytest 9개 PASS; 시간 간격 0.00041489/0.00020745/0.00010537초에서 상대 변위오차 0.1207%/0.03013%/0.007772%, 에너지 상대 드리프트 0.2415%/0.06028%/0.01554%. **이는 전체 저장소 원본이나 GitHub CI를 실행한 검증이 아니다.** 정확한 원격 커밋의 확인은 추가 실행이 필요하다.
- 새 수치 실행기는 `output/dynamic_fem_validation.json`을 생성하고 기본 CI 및 quick/full 진단 ZIP의 `dynamic_fem` 항목으로 연결한다. 실제 CI가 시작되지 않으면 별도로 `미실행`으로 기록한다.

## 반드시 남겨야 할 미완성 / 다음 개발 단계

1. **F1 실제 소유권 계약:** `World`의 정적 복셀 물체/기존 역학 강체와 동적 구조물 중 어느 쪽이 **질량·속도·충격량·탄성에너지의 유일 소유자**인지 정의한다. 물리적 결합을 선택하기 전에는 같은 접촉 충격량을 `Mechanics`와 `DynamicTetSolid`에 중복 지출하지 않는다.
2. **F2 양방향 접촉:** `mechanics.py`의 실제 접촉 벡터 `[N·s]`, 접촉 시간창, 국소좌표·revision을 사용하되 **예측/수정의 단일 권위 적분 경로**에서 상대 물체의 운동량 변화와 구조물 노드 임펄스가 작용·반작용하도록 한다. 지지점 반력·마찰열·외력 일이 같은 원장으로 닫히는 시험을 먼저 정의한다.
3. **F3 실세계 형상:** `node_position_local_m`에 대응하는 실제 삼각 표면·충돌체·카메라/음향·질량중심과 shape revision을 갱신한다. 서브스텝 동안 이동 경계를 재사용하거나 이전 형상을 그대로 충돌시키면 안 된다. 월드 시간과 구조물 시간의 잠금 및 롤백을 추가한다.
4. **F4 인과적 파괴:** 보정된 압축/인장/전단 재료 모델에서 실패된 요소를 실제 파편 및 물질/열/운동량 소유자로 전환한다. 해상도 의존 파괴 에너지를 고정된 실험과 대조한다. 선형 FEM의 작은 변형 범위를 벗어나면 그 전에 다른 솔버를 선택한다.
5. **검증:** 자유 진동의 주파수·수렴, 충격→진동의 에너지/운동량 장부, 저장→복원, 강체/변형체의 지지 반력, 비관통, Native/CPU 비교, 해상도·dt 수렴, 실제 재료 실험. SA-1.0 게이트를 변경하거나 조기 승인하지 않는다.

## 세션 종료 체크리스트

현재 `main` SHA와 미병합 PR, CI 차단 이유, 새 코드가 **독립 모델인지 실제 World에 반영된 모델인지**를 명시한다. 검증 환경·Python/SciPy 버전, 실행 명령, 1개 이상 독립 오차 지표와 실패 로그를 남기고, `docs/PHYSICS_DEVELOPMENT_PLAN.md`와 `docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md`의 하위 구현·미완성 문구만 적절히 갱신한다.


## F1a — World의 배타적 변형체 소유권/시간 연결 (2026-11-09)

- \`World.add_deformable(entity, DynamicTetSolid, origin_world_xyz)\`는 해당 ID를 \`World.deformables\`에 등록하고 월드 프레임 변환을 별도로 소유한다. 같은 ID의 \`Mechanics.bodies\`, \`World.geometry\`, 화학/파편 소유자와 중복되지 않아야 한다. \`World.add_body\`와 등록 경로 둘 다 충돌을 거부하며, 우회 등록은 \`step_mechanics\` 및 \`to_dict\`에서 거부한다.
- \`World.step_mechanics\`는 **변형체가 존재하는 경우에만** 독립 동적 후보 상태를 먼저 적분한 후 기존 강체 스텝을 실행한다. 강체와 변형체는 지금 서로 다른 물체이고 접촉·힘·열 교환이 없다. 변형체 자체의 소변형/시간 간격 실패는 후보에서 거부되어 원본 강체·세계 시간 상태는 보존된다. 기존 강체 단계 자체의 중간 실패는 기존과 마찬가지로 완전 롤백 보장이 없다.
- 변형체 적분은 각 고체의 \`max_dt_s\`에 따라 독립 미소 시간 간격을 선택한다. \`>50000\`회가 필요한 스텝은 즉시 거부한다. Native/ballistic CCD 경로는 동적 변형체가 있을 때 **지원되지 않는 결합을 수행하지 않고** 거부한다.
- \`World.advance\`는 변형체만 존재해도 시간을 건너뛰지 않고 실제 탄성 운동을 적분한다. \`fast_background\` 및 \`advance_calendar\`는 활성 변형체를 동결하는 지름길을 허용하지 않는다.
- \`World.to_dict/from_dict\`는 활성 변형체의 노드 상태/물성/원점 좌표를 선택적 \`deformables\` 필드에 저장하고 재시작한다. 이 필드는 변형체가 없는 기존 월드 스냅샷에는 추가하지 않아 기존 포맷 출력을 유지한다.
- \`World.deformable_world_vertices(id)\`는 좌표를 조회하는 **진단 전용** API다. 출력은 정식 가시 메쉬·충돌체나 BodyPort 감각이 아니다. 별도의 관성/에너지 중복 없이 정적 세계 원점 + 국소 변형 좌표를 반환한다.
- 회귀 테스트: \`tests/test_world_deformable_owners.py\`. 필수 재현: \`uv run python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py\` 및 \`uv run python scripts/validate_dynamic_fem.py\`.
- **검증 상태:** 저장소 전체/이 PR의 실행 검증은 GitHub Actions 사용 한도 차단에 따라 별도 확인이 필요하다. 성공한 검증만 기록하고 CI 코드 미실행은 통과로 간주하지 말 것.
- **미완성:** F1a는 외부 세계 시간과 분리된 단일 동적 물질 소유자를 월드에 등록하는 수준이다. 정적인 세계 프레임 외 실세계 물체 이동, 월드 물성/유체와 탄성 교환, 정식 접촉 솔버의 양방향 힘-변형 연결, 동적 충돌 geometry 및 시각·감각 반영은 F1b/F2/F3 미구현이다. 기존 정적 복셀을 동시에 등록해 충돌체로 사용할 수 없도록 막았으며, 이를 우회해서 겉보기 충돌 기능을 구현하지 말 것.

- 구현 보완: 동일한 `DynamicTetSolid` 인스턴스를 여러 ID에 등록하지 못한다. 성공한 스텝의 후보 상태는 기존 owner 인스턴스에 제자리 커밋해 외부 객체 참조를 유지한다. 등록된 원점이 NaN 등으로 변조되면 소유권 검사를 거부한다.

- 독립 물리 기준 검증기: `uv run python scripts/validate_world_deformable.py`. 무구속 균일 병진의 정확해 `x(t)=x₀+vt`에 대한 실제 월드 꼭짓점 오차, 선운동량·운동에너지, 동일 오브젝트 identity, 저장/재시작 비트동일성 검사. `scripts/run_validation.py`의 quick/full 및 기본 GitHub CI 등록. 수치 검증 성공은 실제 월드 충돌·센서·파괴가 지원된다는 의미가 아니다.


## F1a 안전성 보완 — 2026-11-10

- 활성 변형체가 존재하면 `World.use_native_mechanics('chrono')`는 네이티브 런타임 생성 전에 거부한다. CPU↔native 간 미구현 접촉/질량 소유권 혼합을 방지한다.
- 변형체 후보를 계산한 뒤 CPU 강체 스텝에서 예외가 발생하면 강체 객체의 외부 참조 identity를 유지하면서 강체 상태·역학 원장·접촉 진단을 복구한다. 변형체 후보는 커밋되지 않는다.
- 검증: Linux Python 3.13, `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py` → 20 passed. `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python scripts/validate_world_deformable.py` → passed, 최대 위치 오차 1.4210854715202004e-14 m, 운동량 오차 9.936877048100784e-19 N·s, snapshot/continuation exact. 초기 PYTHONPATH 누락 실행은 수집 단계에서 ModuleNotFoundError로 실패했으며 수정 후 재실행했다.
- 범위: 독립 변형체와 강체의 실패 원자성만 보완. F1b/F2 양방향 충돌, F3 revision 센서, F4 파괴는 여전히 미구현. 네이티브 통합 테스트·전체 저장소 pytest는 이번 회차에서 미실행.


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

- 추가 확장 회귀: `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py tests/test_mechanics.py tests/test_contact_impulse_vectors.py tests/test_contact_energy.py tests/test_world_integration.py tests/test_snapshot_compatibility.py` → **55 passed** (로컬 ZIP 작업 트리, Linux Python 3.13). 기존의 35개와 별도로 합산하지 않으며, 전체 저장소 pytest/원격 CI/네이티브 테스트 결과를 의미하지 않는다.


## 2026-11-10 F3 부분 구현 — 변형 표면 임펄스와 revision 토큰

- `DynamicTetSolid.apply_surface_impulse(..., deformed_surface=True)`는 현재 노드 좌표로 만든 임시 tetrahedral boundary에서 barycentric 힘 분배를 계산한다. 기존 기본값은 reference boundary를 유지하여 하위 호환된다. 기준 표면과 변형 표면을 혼동한 접촉 입력은 오류로 거부한다.
- `DynamicTetSolid.geometry_revision`은 성공한 적분 스텝 수를 노출한다. `World.deformable_geometry_revision(id)`와 `World.apply_paired_deformable_impulse(..., expected_geometry_revision=..., deformed_surface=True)`로 오래된 표면 토큰을 거부한다. 임펄스만 가해 속도가 변할 때는 위치/geometry가 변하지 않으므로 revision은 증가하지 않는다.
- 로컬 작업 트리 Linux Python에서 `PYTHONPATH=src python -m pytest -q tests/test_f3_deformed_surface_revision.py tests/test_dynamic_fem.py tests/test_world_deformable_owners.py` → **26 passed**. 검증 항목: 변형 표면의 임펄스 선운동량 전달, 기준 표면 점 거부, 적분 후 stale revision 무변경 거부. 기존 전체 pytest, 원격 GitHub SHA 체크아웃, 실제 native/CI는 미검증.
- **한계:** 현재 revision은 적분 스텝 기반이므로 직접 노드 displacement를 외부에서 바꾸는 비공식 경로는 추적하지 않는다. collision/visual/sensor geometry consumer 전체와의 revision 계약은 미연결. 이는 실제 양방향 자동 충돌·센서 동기화·파괴가 아니며 F3/SA-1.0 최종 승인 대상이 아니다.
- **다음 작업:** 노드 변위의 단일 변경 경로 및 강제 검증, revision-aware surface collision geometry 생성/센서 캐시 무효화, 강체–변형체 자동 접촉 solver의 비관통·마찰·회전 결산, F4 파손/열/파편 보존 검증. 기존 48 게이트와 10 EXP 승인 상태는 변경하지 않는다.

- F3 확대 로컬 회귀: `PYTHONPATH=src python -m pytest -q tests/test_f3_deformed_surface_revision.py tests/test_dynamic_fem.py tests/test_world_deformable_owners.py tests/test_mechanics.py tests/test_contact_impulse_vectors.py tests/test_contact_energy.py tests/test_world_integration.py tests/test_snapshot_compatibility.py` → **57 passed (0.96 s)**. 이 숫자는 26개 테스트를 포함하며 별도 합산하지 않는다. GitHub Actions PR-triggered run 검색 결과는 0건이었으며 push-triggered 실행 전체를 조회한 결과는 아니다.
