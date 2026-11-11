# System A 아키텍처: 코드·상태 소유권·시간 결합

현재 코드의 사실만 적는다. 바뀌면 이 문서를 고친다(이력은 git). 수치 모델은 [NUMERICS.md](NUMERICS.md).

## 시스템 경계

**System A = Artificial World**(이 저장소), **System B = Human Body**, **System C = Human Intelligence**. 정의와 원칙은 [AGENTS.md](../AGENTS.md) 1장.

- `BodyPort`(`interfaces.py`)는 A–B 물리 입출력의 **제한된 호스트 측 프록시**다. 신체에 힘을 가하고 발성하며 RGB/음압/접촉/온도를 읽는다. 객체 ID·재료 정답은 반환하지 않는다. C가 이를 직접 소유하거나 World 객체에 접근해서는 안 된다.
- `agent_boundary.py`는 별도 프로세스 에이전트용 버전 JSON-lines 프로토콜이다. 보안 격리가 아니다(외부 코드는 OS/컨테이너 샌드박스 필요).
- 관찰자 서버(`server.py`, `observer_*.py`)는 디버깅용 **특권 뷰**다. 127.0.0.1 전용, 인증 없음. B/C 입력으로 연결하지 않는다.

## 코드 구조 (`src/systema/`)

| 영역 | 모듈 |
|---|---|
| 세계·시간 | `world.py`(World, 지역, 사건, 저장), `terrain.py`(C1 연속 높이장), `vec.py`/`units.py`(좌표·SI), `state_digest.py`, `transaction.py`(copy-on-write 단계 검증), `prototype_timeline.py`(조작 이력) |
| 청크 소유·수송 | `active_region_runtime.py`, `active_region_fields.py`, `active_region_water.py`, `local_region_fields.py`, `region_residency.py`, `disk_region_store.py`, `region_transport.py`, `regional_flux.py`, `region_path.py`, `{surface,soil,heat,gas}_boundary_transport.py`, `inter_region_wind.py`, `inter_region_wind_heat.py`, `climate_boundary.py`, `disturbances.py` |
| 역학 | `mechanics.py`(CPU 강체·접촉·관절·그리퍼), `voxel_contacts.py`, `continuous_collisions.py`(구 전용 CCD), `gripper.py`, `explorer.py` |
| 형상·고체 | `geometry.py`(VoxelSolid), `surface.py`(mm 마모장), `fem.py`, `fracture_fem.py`, `dynamic_fem.py`(DynamicTetSolid), `mesh_interchange.py`, `engine_sync.py` |
| 네이티브 엔진 | `engines.py`, `native_runtime.py`, `native_collision.py`, `native_contacts.py`, `native_terrain.py`, `external_coupling.py` |
| 유체·수문 | `fluids.py`(2D 지표수), `field_solvers.py`(3D MAC·열장 등), `gas_transport.py`, `surface_coupling.py`, `sediment.py`, `snowpack.py`, `water_cycle.py`, `ecohydrology.py` |
| 열·화학 | `thermal.py`, `phase_exchange.py`, `snow_thermal.py`, `radiative_heat.py`, `surface_vapor_phase.py`, `mixture_thermal.py`, `chemistry.py`, `reactive_objects.py`, `reactive_sensible.py`, `energy_reference.py`, `materials.py`, `material_processes.py` |
| 광학·음향·전자기 | `optics.py`, `voxel_vision.py`, `voxel_raymarch.py`, `sunlight.py`, `body_sensors.py`, `acoustics.py`, `acoustic_wave.py`, `acoustic_sources.py`, `electromagnetism.py`, `maxwell.py` |
| 생태 | `ecology.py`, `animal_physics.py`, `biophysics.py`, `grazing.py`, `plant_colliders.py` |
| 결합 | `coupling.py`(CoupledSimulator: 솔버 간 연결·실행 순서·진단·스냅샷), `stage_diagnostics.py`, `physics_audit.py` |
| B/C 경계 | `interfaces.py`, `agent_boundary.py` |
| 관찰·실행 | `server.py`, `observer_page.py`, `observer_scene.py`, `visualize.py`(GLB), `cli.py`, `prototype.py`, `scene.py`, `experiments.py`, `*_demo.py`, `nature_showcase.py`, `cooperative_gripper.py`, `tool_work_prototype.py` |

## 상태 소유자

하나의 물리량은 한 소유자만 가진다. 도메인 간 이동은 원 소유자 출금과 새 소유자 입금을 한 거래로 처리한다.

| 소유자 | 소유하는 상태 |
|---|---|
| `World` | 시간, 객체 ID, 물성, 생성/소멸, 지역 생태, 소리, 지역 사건, geometry·화학 혼합물 레지스트리 |
| `Mechanics` | 강체 위치·속도·자세·각속도, 접촉·관절·그리퍼, 접촉 충격량 계측 |
| `VoxelSolid` / `SurfaceWearField` | 점유 셀·셀별 재료·revision(셀·라벨은 읽기 전용, 형상·질량 변경은 `edit()`만 — 항상 revision 증가) / 국소 마모 높이(자체 revision, 강체 revision과 섞지 않음) |
| `World.deformables` (`DynamicTetSolid`) | FEM 노드 질량·변위·속도·탄성에너지·월드 원점 (강체와 배타적) |
| `CoupledSimulator` | 열 노드, 유체장, 기체장, 열장, 전기회로, 각종 링크와 진단 |
| `ReactiveObject` | 반응 중인 응축상·기체 재고 |
| `retired_reactive_energy` | 소멸한 반응 고체의 감열 에너지·관련 장 ID |
| 활성 지역 소유자 (`ActiveRegionFieldWorld`, residency, disk store) | 청크별 지표수·토양수·3D 열·기체 재고 |

### 소유권 계약

**형상 → 역학**
- `World.geometry[id]`와 `Mechanics.voxel_shapes[id]`는 **같은 객체 참조**다. 스냅샷은 형상을 한 번만 저장하고 복원 시 매핑을 되살린다.
- `World.refresh_body_geometry(id)`가 COM·질량·관성 텐서·충돌 범위·revision을 갱신하는 **유일한 경로**다. 형상 변경 후 `body.mass`/`radius`만 직접 바꾸지 않는다.
- `World.split_disconnected`는 연결 성분별로 형상·위치·속도장·질량·선운동량을 분배한다. 열/화학 소유자가 원래 ID를 참조하면 분할을 미리 거부한다. 제거된 재료는 재료별 부스러기 장부(`World.debris`)로 간다.
- `GeometrySync`(`engine_sync.py`)는 외부 엔진용 위상 변경 의도와 ACK 수명주기다. 네이티브 백엔드 자체가 아니다.

**반응 → 기체·열**
- 반응 전 기체는 `ReactiveObject.gas`, 배출 후에는 `GasSpeciesField3D` 셀(mol/m³)이 소유한다. `_release_gas`는 반응기에서 뺀 몰수만 같은 종으로 공간장에 더하고 원소·질량 장부로 검증한다.
- O₂는 반응 적분 중에만 `ReactiveObject`가, 그 외에는 연결된 기체장이 소유한다. 쓰지 않은 O₂는 기체 수송 전에 돌려준다.
- 반응열은 지정 분율대로 `ThermalNode` 또는 지정 `HeatField3D` 셀로 간다.
- 표면 교환(`link_surface_exchange`)은 구조물의 노출 복셀 면을 MAC 셀에 매핑해 산소 수급·생성물 배출·열원을 연결한다. 고정 셀 링크와 중복 등록은 거부한다.
- 감열 결합은 opt-in이다: `link_mixture_thermal_transport`(종별 감열 이류를 한 번만 수행), `link_gas_heat_advection`, `link_thermal_buoyancy`, `link_reactive_sensible_energy`(같은 MAC 흐름을 먼저 연결해야 함). 열 거래 없이 기체만 바꾸면 반응 전에 거부한다.
- 반응 고체가 사라져도 `ReactiveObject`는 화학 재고를 유지하고 `retired_reactive_energy`가 감열·관련 장 ID를 기록한다. 에너지·원소 집계에서 활성·퇴역 소유자를 합하되 공유 장과 융해 저장소는 한 번만 센다.

**접촉 → 열·구조**
- 충돌 운동에너지 손실은 지정 분율만큼 `ThermalNode`나 등록된 3D 열장 셀로 가고, 나머지는 미해결 손실로 남는다. 한 충돌의 분율 합은 1 이하이고 재처리는 거부한다.
- 그리퍼 감쇠열은 `register_grasp_heat`로 연결 강체에 분배한다. 해제 시 남는 탄성에너지(`grasp_unresolved_release_energy_j`)는 감쇠열로 재분류하지 않는다.
- `contact_structure_response`는 직전 CPU 스텝의 정지 복셀 상자에 대한 **등가 정적 진단**이다. World 재고를 바꾸지 않으며 동적 변형으로 해석하지 않는다.

**변형체(FEM) ↔ 강체**
- `World.add_deformable`로 등록한 ID는 `Mechanics.bodies`, 복셀, 화학/파편 소유자와 겹칠 수 없다. 같은 `DynamicTetSolid` 인스턴스를 여러 ID에 등록할 수 없다.
- `World.apply_paired_deformable_impulse`는 **외부에서 공급한** 임펄스 J를 FEM에 +J, 강체에 −J(접촉점 토크 포함)로 한 거래에 적용한다. 운동에너지 변화는 진단값으로만 반환하고 열이나 파괴 에너지로 입금하지 않는다.
- 강체 형상 revision: `edit()` 뒤 `World.refresh_body_geometry`가 질량·관성·반경·`Body.geometry_revision`을 맞춘다. 맞추기 전에는 역학 스텝·카메라/음향(`cast_voxel_rays`)·관찰자 장면이 `stale geometry`로 거부한다(상태 변경 없음). 변형체 경계는 카메라·음향 차폐·관찰자 장면(`deformables`)이 같은 revision 삼각형을 쓴다.
- `expected_geometry_revision`과 `deformed_surface=True`로 오래된 표면 토큰을 거부한다. revision은 노드 위치가 바뀔 때만 증가한다(속도만 바뀌면 그대로).
- `DynamicTetSolid`의 `displacement_m`·`velocity_m_s`는 읽기 전용이다. 변경 경로는 `set_initial_state`(첫 동역학 전), `step`, `apply_surface_impulse`, World의 `_candidate`/`_commit`, `from_dict`뿐이다.
- `World.deformable_surface(id)`는 revision이 붙은 불변 경계 삼각형(월드 좌표)이다. 카메라(`Camera.render(surfaces=...)`, `BodyPort.observe`, 관찰자 `/api/camera`)는 이것을 렌더한다. 자동 강체–변형체 접촉은 아직 없다(K03 F2). `deformable_world_vertices`는 진단용 좌표다.
- 강체–변형체 자동 접촉 검출과 파괴는 아직 없다. 활성 변형체가 있으면 native 역학과 ballistic CCD 경로는 거부한다.

## 실행 순서

**CoupledSimulator 한 결합 스텝 `dt`:**
1. DC 회로 전력, 선택적으로 Joule 열을 열 노드로
2. 지표수 라우팅
3. 열 전달 반 스텝
4. 종별 제한 반응속도 적분과 반응열 전달
5. 열 전달 반 스텝
6. 부력, 하전 강체 간 쿨롱 힘
7. 접촉/관절 역학 서브스텝
8. 충격 사건에서 마모·음향 생성
9. World 시간 증가, 진단 커밋

표면 결합이 켜져 있으면 열전도/압력 투영 → 노출면 산소·반응·열/배출 → 기체 수송 → 감열 이류 → 부력·압력 투영 → 역학 순이다. 이동한 물체의 표면은 다음 스텝에 반영된다.

이 순서는 **명시적 operator splitting**이라 강결합 수렴을 보장하지 않는다. 일반 `step`은 입력을 사전 검사하지만, 중간 솔버 실패를 자동 롤백하지는 않는다. 롤백이 필요하면 `transactional_step`을 쓴다.

**활성 지역 런타임:** 청크 내부 반 스텝 → 경계 전 스텝 → 내부 반 스텝을 한 World 시간으로 커밋한다. 경계 CFL을 넘으면 물·열·기체·강체·시간을 원자적으로 세분화해 다시 실행한다. 모든 소분할이 성공해야 커밋한다.

**World.step_mechanics:** 스텝마다 적분기 하나만 쓴다(CPU 또는 native). CPU 서브스텝은 힘→속도 갱신, 예측 자세에서 접촉 검출·속도 임펄스, `x=x₀+dt·v` 위치 확정 순이다([NUMERICS](NUMERICS.md) 1절). 변형체가 있으면 FEM 후보를 먼저 적분한 뒤 강체 스텝을 실행하고, 실패하면 둘 다 원본을 유지한다.

## 공간

- 우수 좌표, Z-up, m. 논리 영역은 64×64 청크 × 128 m = 한 변 8,192 m.
- 청크는 방문할 때 시드로 결정론적으로 만든다. `weather(day)`는 좌표·시드·절대 날짜만으로 정해져 방문 순서에 의존하지 않는다.
- 청크 상주 상태: ACTIVE/BACKGROUND/DORMANT/UNLOADED(디스크). 강체가 있는 청크는 휴면·언로드를 막고, 경계를 넘으면 목적지 청크를 활성화한다.
- 강체의 청크 경계·월드 경계 통과는 서브스텝 시간 구간 사건으로 기록한다(끝점 직선 추정이며 실제 TOI는 아님).

향후 분산 청크 계산이 지켜야 할 계약(설계 목표, 아직 완전 구현 아님):

```
advance(region_id,t0,t1,BC)-> (state_delta,boundary_flux,events)
apply(state_delta,expected_revision)->commit_revision
geometry_changed(entity,old_rev,new_rev,physical_properties)
snapshot(region,solver_states,global_clock,events,rng_state)
restore(snapshot,target_time)->region_state
observe(sensor,sim_time)->rgb/audio/tactile   # C에는 정답 없음
```

## 시간

- `World.time`은 절대 가상 초, `DAY=86400`. 강체는 고정 짧은 `dt`(기본 1/120 s).
- 입력 사전 검사: 유한 양수 dt, 양의 정수 서브스텝, 시계 오버플로를 계산 전에 거부.
- 느린 생태·기후는 다음 방문 때 하루 단위로 따라잡는다. 활성 강체·변형체가 있으면 `fast_background`/`advance_calendar`로 건너뛰지 않는다.
- 배속은 실제로 계산 완료한 시간만 진행한다.

## 저장·재시작

- `World.to_dict/from_dict`(model version 3), `CoupledSimulator`(version 11). 이전 버전 읽기 경로를 유지한다. 활성 변형체는 선택적 `deformables` 필드로 저장한다(`DynamicTetSolid` 스냅샷 v2는 `geometry_revision` 포함, v1은 revision=스텝 수로 읽음).
- 활성 지역 런타임 스냅샷은 기체장이 있으면 version 2, 없으면 1. 디스크 저장소는 SHA-256 불변 블롭과 원자적 매니페스트를 쓴다.
- 파일 쓰기는 임시 파일 후 원자적 rename.

## 정확도·원장

- SI 단위: m, kg, s, K, mol, Pa, N, J, W, V, A.
- 재료 물성: `materials.CATALOG` 값은 상온·상압 공칭값이다. 순수 금속 7종의 5개 물성만 문헌값과 허용치 안에서 일치해 `reference`이고, 나머지는 출처가 없다(`unsourced`). 조건이 있는 조회는 `material_property`로 하고 적용 범위 밖이면 거부하거나 표시한다. 기존 모듈은 아직 `get_material`로 공칭값을 직접 쓴다.
- 반응 전후 원소 수·질량 보존을 검사한다. 파편은 별도 ID·중심·질량으로 만든다. 마모 질량은 `World.debris`로 보존한다(분진의 후속 운동·열은 없음).
- `ThermalNode.energy_j`와 물 엔탈피를 쓰지만, 강체·반응·변형·생태를 아우르는 단일 에너지 원장은 아직 없다.

## 생태

- 지역 단위 식생 생체량·미생물·병원체(SEIR 유사 집합 모델). 모든 개체의 3D 운동을 계산하지 않는다.
- 동물은 Utility 기반 규칙 제어(`ecology.py`의 `AnimalController`)와 힘 기반 3D 몸체 프록시(`animal_physics.py`). 학습 대상이 아니다.
- `biophysics.py`는 충격량·접촉면적·시간에 따른 축약 조직 손상 모델이며 실측 교정되지 않았다.

## 외부 엔진 통합 원칙

- 주 역학 엔진은 Chrono 10.x SMC(Hertz 접촉)로 정했다(K02에서 주 경로로 전환 중, [NUMERICS](NUMERICS.md) 1절). Newton 1.7+은 독립 실험용이다. 한 강체를 두 엔진이 동시에 적분하지 않는다. 지금은 Chrono 경로가 구·복셀 등록·접촉 관찰·거리 관절까지 연결되어 있고, 네이티브 접촉 반력은 관찰 전용이다(CPU 충격량과 단위가 다름).
- 분야별 후보: 파괴(MOOSE/XFEM, SOFA, Chrono Peridynamics), FEM/전기장(MFEM), 유체·열(OpenFOAM, Chrono FSI, 필요시 preCICE), 화학(Cantera, RMG-Py), 음향(Steam Audio), 수문(Landlab), 형상(OpenVDB/Trimesh/Manifold). 도입 전 [VALIDATION.md](VALIDATION.md) 5절 기준으로 비교한다.
- 반드시 피할 결함:
  1. **이중 적분:** 두 엔진이 같은 강체에 중력을 각각 적분
  2. **낡은 형상:** 파괴 후 렌더만 바뀌고 충돌 형상은 그대로
  3. **보존 손실:** 연소에서 질량이 사라지거나 반응열이 중복 가산
  4. **불안정한 분할:** 강하게 결합된 열→화학→열→재료를 단일 명시 스텝으로 발산
  5. **청크 인과 불일치:** 방문 순서가 결과를 바꾸거나 비활성 지역의 물·동물이 순간이동
  6. **오도하는 센서:** 정답은 숨겼지만 RGB와 실제 형상이 불일치
  7. **숨은 하드웨어 가정:** 실제 확인 전에 GPU·플랫폼 지원을 선언
