# System A 아키텍처: 코드·상태 소유권·시간 결합

## 코드 구조

```
src/systema/
  world.py       World / Region, 생성·이벤트·지연 진행·JSON 저장
  mechanics.py   강체 위치·속도·관절·접촉·회전 / 대표 구형 엔진
  fem.py         4절점 사면체 선형 3D 응력/변위/파괴 지표
  geometry.py    변경 가능한 복셀 체적 및 파편 분리
  surface.py     국소 mm 단위 2.5D 표면 마모장
  materials.py   45개 레퍼런스 재료 물성
  material_processes.py  점토 열처리 진행상태
  chemistry.py   균형 검사 반응망, 양론, 반응열
  fluids.py      2D 표면수 보존 이동, 부력
  thermal.py     집중 열교환·복사·대류·잠열
  electromagnetism.py DC, 정전기, 자기쌍극자, 유도
  optics.py      CPU RGB 관측 센서, Snell/Fresnel
  acoustics.py   시간 지연·차폐·음압 파형
  ecology.py     식생, 영양, 초식/포식, 미생물/질병, 동물 규칙
  biophysics.py  대표 생물 조직 충격, 대사
  coupling.py    실행 순서, 솔버 간 연결, 진단, 전체 스냅샷
  gas_transport.py  반응 생성물의 종별 3D 유한체적 이류/확산 및 몰수 장부
  interfaces.py  B/C용 action/sensor 포트 (내부 상태 숨김)
  engines.py     실험용 Chrono/Newton optional sphere adapter
  visualize.py  GLB export; `server.py` 로컬 관찰자 웹 UI
  experiments.py, scene.py, cli.py
```

## 진실의 소유자

- `World`: 시뮬레이션 시간, 객체 정체성, 물성, 생성/소멸, 지역 생태, 소리, region events, geometry와 chemical mixture registry.
- `Mechanics`: 각 물체의 위치·속도·방향/각속도 및 접촉/관절 정보.
- `VoxelSolid`·`SurfaceWearField`: 물리적 형상/마모 데이터와 revision.
- `CoupledSimulator`: 열 노드, 유체장, 전기회로와 물리 실행 분할. `to_dict` snapshot는 모든 소유 상태를 포함한다.
- **System B = Human Body**, **System C = Human Intelligence**: World와 분리. B는 골격·근육·생리·감각기관으로 A와 물리적으로 상호작용하고, C는 B의 감각·내부 신체 관측을 바탕으로 행동·학습을 수행한다. 현재의 `BodyPort`는 A–B 물리 입출력의 **제한된 호스트 측 경계 프록시**로, 신체에 힘을 가하고 발성하며 RGB/음압/접촉/온도를 읽는다. ID/재료 정답은 반환하지 않으며 C가 이를 직접 소유하거나 World 객체에 접근해서는 안 된다.
- 관찰자 서버는 디버깅에만 쓰이는 **privileged** 뷰이므로 C 입력으로 연결하면 안 된다.

## 실행 순서

성공한 CPU 스텝 뒤 `CoupledSimulator.contact_structure_response`로 정지한
복셀 상자에 대한 등가 평균 접촉 하중과 선형 FEM 응답을 조회할 수 있다.
Mechanics가 접촉의 전체 충격량·국소 접점·형상 revision·서브스텝 시간을
소유한다. 분석은 외부에서 제공한 참조 TetModel을 사용하며 실제 World의
변형/열/에너지 재고를 변경하지 않는다. 관측 창은 transient이고 냉재시작 후
다음 성공 스텝에서 재생성된다. 상세 계약은 PHYSICS_DEVELOPMENT_PLAN.md에 있다.

각 결합 시간 간격 `dt`에서:
1. DC 저항 회로 전력 계산, 선택적 재료 열 노드로 Joule 에너지 전달
2. 표면수 라우팅
3. 열 전달 반 간격
4. 종별 제한 반응속도 적분·반응열 전달
5. 열 전달 반 간격
6. 부분 침수에 따른 부력과 하전 강체 간 쿨롱 힘
7. 접촉/거리관절 동역학 서브스텝
8. 충격 이벤트에서 마모/음향 생성
9. 공통 세계 시간 증가, 진단값 커밋

**중요 제한:** 위 순서는 명시적 operator splitting이며 강결합 문제의 수렴을 보장하지 않습니다. 실제 FSI/연소/열-응력 연성 등에는 암시적 반복, 실패 롤백, 안정 시간 간격 자동화가 필요합니다. 시간이 강하게 결합된 솔버는 Python 반복만으로 통합되지 않습니다.

## 공간

- 월드 좌표계: 우수 좌표(Right-handed), Z-up, m.
- 전체 논리적 범위 64×64 청크 × 128m = 한 변 8192m.
- 청크를 아예 만들지 않다가 방문 시 `Region(x,y)`를 seed로 결정론적 초기화.
- `weather(day)`는 좌표·시드·날짜에 의존해 절대 시각 기준으로 생성됨. 따라서 먼저 방문한 사람에게만 다른 비가 오지 않도록 설계.
- `last_day` 기준 `Ecology.day`를 시간 경과량만큼 적용; 중간에 fire/rain 이벤트는 해당 날짜에 삽입.
- 정적·동적 객체를 월드 내부에서 구분. 이 버전의 청크는 **저장/생태 단위**이며 실제 dynamic physics island/청크 경계 연속역학은 아직 없음.

### 미래 확장 시 보존해야 할 계약

```
advance(region_id,t0,t1,BC)-> (state_delta,boundary_flux,events)
apply(state_delta,expected_revision)->commit_revision
geometry_changed(entity,old_rev,new_rev,physical_properties)
snapshot(region,solver_states,global_clock,events,rng_state)
restore(snapshot,target_time)->region_state
observe(sensor,sim_time)->rgb/audio/tactile   # C에는 ground-truth 없음
```

경계를 통한 부피 유량/질량/에너지/운동량은 양쪽 청크에 부호가 반대인 transaction으로 적용하고, 사건의 전파·가시성과 방문 순서를 분리해야 합니다. 이 계약은 설계 목표이고, **현재 완성된 분산 트랜잭션 구현은 없습니다.**

## 시간

- CoupledSimulator.step은 유한 양수 dt·양의 정수 mechanics_substeps 및
  World 시계 오버플로를 어떤 장 계산/진단 변경보다 먼저 검사한다.
  advance는 유한 비음수 기간과 양수 dt를 받는다. 입력 거부 후 원본은
  유지하지만 일반 step의 중간 솔버 실패에는 transactional 경로가 필요하다.

- `World.time`: 절대 가상 초(s). `DAY=86400`.
- 동적 강체는 짧은 고정 `dt`(기본 1/120s)로 갱신.
- `CoupledSimulator.advance`는 물리/화학/열의 공통 간격과 서브스텝 사용.
- 느린 생태/기후는 다음 방문 시 하루 단위로 따라잡음. 장기 진행 중 활성 강체의 정밀 적분을 몰래 생략하지 않도록 explicit opt-in 없이 고속 진행을 거부.
- 진정한 관찰 순서 독립성은 테스트한 국소 생태 경로에 한정. 유동/불/동물의 청크 경계 상호작용은 향후 해결 필요.

## 정확도·원장

- SI: m, kg, s, K, mol, Pa, N, J, W, V, A.
- 화학반응 생성 전후 원소수/화학 질량 보존을 검사.
- 고체 파괴 시 파편을 별도 ID와 중심/질량에 따라 생성.
- 마모 제거 질량은 `World.debris` 집계로 보존; 분진의 후속 운동/열 전달은 아직 미구현.
- `temperature` 단독이 아닌 `ThermalNode.energy_j`/물의 enthalpy를 활용하지만 강체·반응·변형·생태 전체를 아우르는 통합 열역학 원장은 아직 미완성.
- `output/numeric_validation.json`의 수렴/보존 검사는 축약 모델에 한정.

## 동물·식물·병원체

- 대표 식생 생체량/개체수 및 미생물 biomass를 지역에 저장. 모든 개별 동물·미생물의 3D 운동을 계산하지 않음.
- `AnimalController`: 행동 Utility+행동 실행; 동물의 지능을 학습 모델로 연구하지 않음.
- `biophysics.py`는 사냥에서 단순 HP가 아닌 충격량/접촉면적/시간에 따른 조직 응력 및 축약 손상모델 사용. 실제 조직 실험값과 보정하지 않음.
- 병원체는 지역 aggregate SEIR 근사, 상세 감염기구와 소독/예방은 장기 확장 대상.

## 보안

`server.py`는 127.0.0.1에만 바인드하고 인증이 없습니다. 물리/내부 상태 조회와 행동 명령을 제공하므로 외부 공개 배포 금지. C 입력으로 관찰자 `/api/state`를 사용하지 않을 것.


## v0.6 반응→3D 기체 수송 상태 소유권

- `ReactiveObject.gas`: 아직 배출되지 않은, 화학 반응기가 소유하는 기체 몰수.
- `GasSpeciesField3D`: 배출 완료 후 각 3D 셀이 소유하는 기체 몰농도 `mol/m³`.
- `CoupledSimulator._release_gas`: `ReactiveObject.gas`에서 뺀 몰수만 공간장에 같은 종으로 더함. 차감과 입금의 원소/질량 장부를 `tracked_reactive_mass_kg`, `tracked_reactive_elements`로 검증.
- `CoupledSimulator._gas_transport_step`: `fluid_fields`의 MAC 면속도를 이용해 각 종에 대해 닫힌 영역 보존형 이류/확산 실행.
- 스냅샷 `CoupledSimulator.version=3`: `gas_fields`, `gas_source_links` 보존. 기존 v1/v2 로드 가능.

**주의:** 이는 수동 종 수송 인터페이스로, 유동이 농도에 의해 변하거나 공간장 산소를 반응기에 공급하는 연성, 기체의 엔탈피 및 에너지 장부까지 완료한 것은 아닙니다. 세부 계약과 제한은 `docs/V06_IMPLEMENTATION.md` 참고.


## v0.7 geometry-to-mechanics 동기화 계약

- `World.geometry[id]`는 원본 점유 복셀, `Mechanics.voxel_shapes[id]`는 해당 객체에 대한 **동일 객체 참조**이다. 스냅샷은 Geometry를 한 번만 저장하며 역직렬화 시 매핑 복구.
- `World.refresh_body_geometry(id)`가 기하 기반 COM, 질량, 관성 텐서, 충돌 범위/리비전을 갱신하는 **단일 통합 지점**. 형상 변경 후 직접 `body.mass/radius`만 바꾸는 패턴을 금지한다.
- `voxel_contacts.py`가 방향 인식 OBB-voxel 접촉을 제공한다. 충돌 후보 cKDTree와 한 쌍당 대표 접점 임펄스는 참고 구현이며 네이티브 솔버 대체가 아니다.
- 자세한 수치 한계/검증: `docs/V07_IMPLEMENTATION.md`.


### v0.8 reactive exchange contract

- A linked `GasSpeciesField3D` owns spatial O₂, while a `ReactiveObject` owns O₂ only while reaction integration is occurring. No duplicated amount should be owned by both. Unused O₂ is transferred back before gas transport.
- `CoupledSimulator.oxygen_links` and `reaction_heat_links` specify the respective fixed 3D cell and bounded uptake rate / reaction heat split. They are optional and do not expose privileged world state to System C.
- Reaction heat goes either into the `ThermalNode` or the selected `HeatField3D` cell in the specified fractions; this does not transport gas enthalpy through advection.
- Snapshot `CoupledSimulator.version=4` persists both new link collections and new diagnostic fields; v1–v3 load paths remain supported.


## v0.9 국소 고체 표면 → 유체·화학·열 연결

- `surface_coupling.py`는 구조물의 점유 복셀 노출면/움직이는 좌표계와 유한 MAC 격자 셀 간 공간 매핑 책임. 모든 표면 플럭스는 세계 좌표의 원점·셀 피치가 명시되어야 한다.
- `CoupledSimulator.link_surface_exchange`는 산소 수급, 반응 생성물의 유한 영역 배출 및 공간 열원을 선택적 단일 구조물 링크로 결합한다. 기존 고정 셀 링크와 중복 등록은 거부한다.
- `link_gas_heat_advection`은 정렬된 일정 체적열용량장만 보존형 이류, `link_thermal_buoyancy`는 수동적 온도장으로 유체장을 가속 후 발산 0으로 투영. 완전한 밀도/압축성 보존식과는 다르다.
- 결합 시간 순서는 (기존 열전도/유체 압력 투영) → (현재 물체 노출면 산소·반응·열/배출) → (기체 수송) → (감열 이류) → (부력·압력 투영) → (역학/접촉)이다. 이동한 물체의 표면은 다음 결합 단계에 반영된다.


### v0.10 종별 감열 에너지 결합

`mixture_thermal.py`는 `GasSpeciesField3D`의 종별 몰 농도와 `HeatField3D`의 온도/용량, MAC 속도장을 합쳐 **선택적으로** 작동한다. `CoupledSimulator`는 기존 단순 기체 이류 및 일정 용량 열 이류 대신 통합 이류/확산을 **한 번만** 수행한다. `heat.cp`는 혼합 기체 농도에 따라 갱신된다. 외부 질량 유입/유출에 의한 감열 변동은 `species_exchange_sensible_enthalpy_j`로 명시적으로 드러내며, 전체 원장의 에너지 거래로 아직 연결되지 않는다. 스냅샷은 v6이며 이전 버전을 읽는다.


## v0.11 optional thermal ownership contract

`reactive_sensible.py` adds paired source/sink transfers between `ReactiveObject` (single-temperature condensed+gas parcel) and the registered `GasSpeciesField3D`/`HeatField3D`. Caller MUST link the same MAC flow via `link_surface_exchange`, `link_mixture_thermal_transport`, then opt in via `link_reactive_sensible_energy`. Gas/heat capacity synchronization is a precondition for all transactions; out-of-band gas mutation without matching heat transaction is rejected before reaction. The distinct chemical formation/latent-energy account and strong energy/momentum feedback remain future architecture requirements.


### v0.13: 반응 고체 소멸과 상태 소유권

`ReactiveObject`는 강체·열노드가 사라진 이후에도 화학 재고를 유지한다. `CoupledSimulator.retired_reactive_energy`는 해당 불활성 화학 객체의 감열 에너지, 사용했던 기체장/열장 ID, 분리된 물의 잠열 저장소 ID를 기록한다. 에너지/원소 집계 시 활성 소유자와 퇴역 소유자를 합산하되 공유되는 공간장·융해 저장소를 한 번만 세어야 한다. 퇴역 상태는 자동 공간 이류·재반응을 의미하지 않는다. 전체 계약은 `docs/V13_IMPLEMENTATION.md` 참조.


## v0.15: 이종 재료와 동적 강체 위상 관리

`VoxelSolid`가 점유 셀과 재료 팔레트를 함께 소유하는 물질/형상 기준 상태입니다. `World.refresh_body_geometry`는 동일 상태에서 질량·COM·관성텐서·충돌 revision을 갱신합니다. `World.split_disconnected`는 다중 연결 성분의 형상, 세계 위치, 강체 속도장, 질량·선운동량을 분배합니다. 열/화학 소유자가 기존 몸체 ID를 참조하면 사전에 분할을 거부합니다. `GeometrySync`는 별도의 외부 엔진용 위상 변경 의도와 ACK 수명주기를 제공하지만 네이티브 백엔드 본체를 대체하지 않습니다. 계약 및 제약은 `docs/V15_IMPLEMENTATION.md`를 참조합니다.


## 배타적 변형체 상태 소유자 — F1a (실험적)

`World.deformables`는 `DynamicTetSolid`의 질량·속도·국소 변형·탄성에너지와 기준 월드 원점을 소유한다. 동일 ID는 `Mechanics.bodies`/복셀·물질 소유자와 상호 배타적이다. 별도 고체와 기존 CPU 강체는 한 World clock으로 진전시킬 수 있지만, 서로의 접촉·충격·열/운동량을 교환하지 않는다. `World.deformable_world_vertices`는 진단 좌표이며 충돌체나 RGB 센서가 아니다. Native/CCD 변형 결합은 미지원이며 명시 거부한다. 자세한 인터페이스/향후 실제 접촉 계획은 `docs/DYNAMIC_FEM_HANDOFF.md`에 기록한다.
