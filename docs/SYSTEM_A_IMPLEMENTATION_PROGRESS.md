# System A — 실제 구현·검증 진행 체크리스트 (SA-1.0 파생)

> **정확한 의미:** 아래의 `[x]`는 **해당 행에 적힌 좁은 하위 기능이 구현되고 저장소 회귀 테스트로 검증된 것**만을 뜻한다. **최종 게이트 승인 `[x]`와 무관**하다. 기존 `SYSTEM_A_FINAL_ACCEPTANCE.md`의 48개 게이트/10개 실험은 승인 증거가 없으면 그대로 `[ ]`이다.
>
> 근거: `main` commit `b5e5b85c0ae212bd9478078f2875df075e191d89`, [기본 CI](https://github.com/IkJun1/world-simulator/actions/runs/42481520338)와 [네이티브 CI](https://github.com/IkJun1/world-simulator/actions/runs/42481520364) 성공. 각 테스트 파일은 해당 **부분 모델의 회귀검증 존재**를 보여주며, 실측 정확도/전체 게이트 승인 증거는 아니다.
> 기준일: 2026-11-08. 진행 상태는 계속 갱신 가능하지만 **최종 명세의 요구/ID는 수정하지 않는다**.

## 기록 규칙

- 이 파일은 **완료된 하위 작업**과 **게이트 합격까지 남은 작업**을 한 화면에서 관리하는 개발 진행표다.
- `[x]`는 행에 적힌 범위로만 해석한다. 테스트 파일/CI 실패, 해당 범위 회귀 시 체크를 되돌린다.
- `[ ]`는 해당 게이트의 **미충족 최종 조건 요약**이다. 실제 게이트 승인은 명세와 `SYSTEM_A_ACCEPTANCE_EVIDENCE.json`에 증거가 등록된 후에만 한다.
- 신규 하위 기능이나 상세 TODO는 **여기에 추가**할 수 있다. 최종 목표를 축소하지 않는다.
- 기존 10개 실험도 개별 요소의 데모 실행과 전체 실험 통과를 구분한다.

## 분야별 완료된 하위 기능과 남은 최종 조건


### W · 세계·시공간

**W01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 전역 3D 지형 경계 높이·법선의 연속성 및 충돌 테스트 — `tests/test_terrain_world.py`
- [ ] **최종 게이트 미충족:** 지형 LOD·전체 지표/센서 오차·장기 경계 정합 승인

**W02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 지연 청크 로딩 및 방문 순서 독립인 지형 생성 — `tests/test_terrain_world.py`
- [x] **부분 구현·검증:** 4상태 활성/배경/휴면/압축 청크 소유권 전환·체크섬·월드 시점 검사·정확 재생 — `tests/test_region_residency.py`
- [x] **부분 구현·검증:** 경계 수면/포화도/열/기체 구배가 정확히 0일 때 한정된 계산 생략, 다음 틱 재판정 — `tests/test_region_residency.py`
- [x] **부분 구현·검증:** 3D 관찰자 위치 기반 청크 모드 정책·강체 위치 보호·이동 순서 독립 — `tests/test_region_residency.py`
- [x] **부분 구현·검증:** UNLOADED 실제 디스크 SHA-256 불변 블롭·원자적 매니페스트·동시 작성자 세대 충돌 방지·안전한 미참조 블롭 회수 — `tests/test_disk_region_store.py`
- [x] **부분 구현·검증:** 개별 청크를 전역 NumPy 배열 전체 복원 없이 읽는 일관된 단일 청크 조회와 파일 잠금 — `tests/test_disk_region_store.py`
- [x] **부분 구현·검증:** 실제 CPU 강체가 있는 청크의 휴면·언로드 차단 및 경계 통과 후 목적지 청크 자동 활성화 — `tests/test_region_residency.py`
- [ ] **최종 게이트 미충족:** 물리적으로 교정된 진짜 다중률 LOD·비활성 지역 장기 진화·전체 스텝의 out-of-core 계산 및 최대 메모리/시간 상한

**W03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** coupled 실행의 유한 시간·양의 정수 서브스텝·시계 오버플로, 수문/반응 시간·온도 사전 검사 및 실패 원본 불변 — `tests/test_physics_input_validation.py`
- [x] **부분 구현·검증:** 시간 입력 안전성·조작 이력의 결정론적 재생 — `tests/test_prototype_timeline.py`
- [x] **부분 구현·검증:** 강체/지역 등록 순서와 독립적으로 동일한 직렬화 물리 상태를 비교하는 진단용 SHA-256 해시 — `tests/test_state_digest.py` (엄격 replay hash는 그대로 유지; 미래 적분 순서 독립성을 주장하지 않음)
- [x] **부분 구현·검증:** CPU World 단일 시계에서 활성 지역 물·열·선택적 기체 상태/강체를 공동 전진·저장·재시작 — `tests/test_active_region_runtime.py`
- [x] **부분 구현·검증:** 지역 내부 반 스텝–경계 전 스텝–내부 반 스텝 연산자 분할과 World 시간 동시 커밋 — `tests/test_local_region_fields.py`
- [x] **부분 구현·검증:** 경계 수송의 CFL 초과 시 물·열·기체·CPU 강체/World 시간을 원자적으로 더 작은 시간 간격으로 나누어 안정성 재검증 및 재시작 — `tests/test_adaptive_region_integrator.py`
- [ ] **최종 게이트 미충족:** 복합 네이티브 솔버의 장기 저장·복원 비교

**W04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 청크 간 원자적 물량 거래 및 수동 확산 계획 — `tests/test_region_transport.py`
- [x] **부분 구현·검증:** 실제 토양수·지표수 저장소를 사용한 인접 활성 청크 수송 및 두 수문 도메인 원자적 커밋 — `tests/test_active_region_water.py`
- [x] **부분 구현·검증:** 물·열 3종 소유자 동시 후보 실행/총량 감사 및 해석해 시간 수렴 검사 — `tests/test_active_region_fields.py`
- [x] **부분 구현·검증:** 실제 World 절대 시계와 결합한 활성 지역 물·열·수동 기체/강체 계산, 재시작 및 전역 후보 폐기 — `tests/test_active_region_runtime.py`
- [x] **부분 구현·검증:** 3D 열장 간 공통 면 전도, 에너지 보존, CFL 및 롤백 — `tests/test_heat_boundary_transport.py`
- [x] **부분 구현·검증:** 독립 기체종 `GasSpeciesField3D` 사이 실제 몰수의 인접 3D 경계 확산 및 원자적 보존 — `tests/test_gas_boundary_transport.py`
- [x] **부분 구현·검증:** 비활성 청크에도 경계 물·열·기체 계산과 보존량을 누락하지 않는 지연 복원 — `tests/test_region_residency.py`
- [x] **부분 구현·검증:** CPU 강체가 128m 청크 경계를 통과하면 서브스텝 시간 구간·출발/도착 지역·영속 ID를 기록하고 재시작에서 보존 — `tests/test_world_region_crossing_events.py`
- [x] **부분 구현·검증:** 한 서브스텝에서 다중 지역을 통과한 강체의 양 끝점 직선 경계 추정을 순서대로 기록; 코너·역방향·스냅샷 검증 — `tests/test_world_region_crossing_events.py` (실제 궤적/TOI 검증 아님)
- [x] **부분 구현·검증:** 강체가 논리 월드의 열린 경계를 이탈하거나 재진입할 때 출발/도착을 null로 명시해 영속 사건으로 기록; 실제 충돌 경계 및 외부 월드 물리는 미구현 — `tests/test_world_region_crossing_events.py`
- [x] **부분 구현·검증:** 원본 기반 소분할 경계 물·열·기체 이동량 감사, 모든 소분할 통과 시에만 실제 World와 디스크 아카이브 커밋 — `tests/test_adaptive_region_integrator.py`
- [x] **부분 구현·검증:** 실제 지표수·토양수·3D 열·3D O₂/CO₂ 솔버의 출발/도착 청크별 방향 유량을 단일 World 시간 구간 사건으로 기록하고 저장/재시작·롤백 검증 — `tests/test_region_flux_journal.py`
- [x] **부분 구현·검증:** 별도 지정한 청크 경계 정상체적 균형 풍속에 따라 O₂/CO₂ 실제 셀 재고를 보존적으로 양방향 이동·기록·저장/재시작 — `tests/test_inter_region_wind.py`
- [ ] **최종 게이트 미충족:** 지표수·열·기체·동물의 인과적 실제 경계 수송


### M · 물질·형상

**M01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 대표 재료 물성 레지스트리와 범위 검증 코드 — `tests/test_materials.py`
- [ ] **최종 게이트 미충족:** 온도·습도·방향별 교정 물성 및 출처·불확실도 검증

**M02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 이종 재료 복셀의 질량·질량중심·관성·표면재료 공유 — `tests/test_composite_topology.py`
- [ ] **최종 게이트 미충족:** 임의 형상과 연속적인 다중해상도 형상 변경

**M03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 복셀 분리 파편·잔해의 질량과 선운동량 보존 — `tests/test_composite_topology.py`
- [ ] **최종 게이트 미충족:** 화학·열·분진 전량 이전과 일반 병합·동적 접합

**M04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 국소 반응에 의한 고체 질량·형상 갱신 참조 — `tests/test_reactive_world.py`
- [ ] **최종 게이트 미충족:** 보편적인 상변화·반응과 모든 물성·센서 전파


### K · 고전역학

**K01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 자유낙하·충격량·마찰 및 비등방 관성 회전 참조 — `tests/test_gyro_spin.py`
- [ ] **최종 게이트 미충족:** 전 형상 장시간 정밀도 및 연속 접촉 안정성

**K02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 네이티브 권위 적분기 등록/삭제·상태 동기화 계약 — `tests/test_native_runtime.py`
- [ ] **최종 게이트 미충족:** 실제 엔진 임의 형상·관절·동적 재메시 장기 통합

**K03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 제한된 구형 연속충돌 탐지 시나리오 — `tests/test_ballistic_ccd.py`
- [ ] **최종 게이트 미충족:** 임의 볼록/비볼록 CCD와 안정적 다점 접촉

**K04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 두 강체 스프링 그리퍼·외력 일·감쇠 에너지 계측 — `tests/test_grasp_energy.py`
- [ ] **최종 게이트 미충족:** 범용 힌지/모터·에너지 공급량·해제 후 총장부


### S · 재료역학

**S01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** CPU 접촉의 전체 충격량을 활성 FEM 표면에 보존적으로 분배하고 고정 복셀 상자의 등가 정적 응력·변위·지지 반력을 관측, 회전/청크 좌표·stale revision·재시작 검증 — `tests/test_contact_structure.py`, `tests/test_fem_surface_loads.py`, `tests/test_contact_impulse_vectors.py`
- [x] **부분 구현·검증:** 정적 FEM·손상 강성의 고정점 반력, 편심 하중 합력·모멘트 평형 및 비유한 하중 거부 — `tests/test_fem_reactions.py`
- [x] **부분 구현·검증:** 합성 nu=0 재료의 3D 순수 굽힘·축방향 패치 해석해 비교; 0.05 m 굽힘 변위 오차 17.65% 실패를 보존하고 0.025 m에서 5.17%로 세분화 수렴 — `scripts/validate_structural.py`, `tests/test_fem.py`
- [x] **부분 구현·검증:** 소변형 선형 사면체 FEM 응력·변형 계산 — `tests/test_fem.py`
- [x] **부분 구현·검증:** 독립 동적 Tet 구조물의 노드 질량·속도·변위·탄성에너지, 작은 변형 적분·지지 충격량·스냅샷 및 일반화 고유모드 시간수렴 — `tests/test_dynamic_fem.py`, `scripts/validate_dynamic_fem.py` (월드 접촉·충돌 형상·파괴·전체 에너지에 미결합)
- [ ] **최종 게이트 미충족:** 탄소성·이방성·대변형 및 문헌/실측 대조

**S02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** FEM 요소 손상의 비가역성·질량 감소 시험 — `tests/test_fracture_fem_advanced.py`
- [ ] **최종 게이트 미충족:** 접촉 응력으로 균열 시작·전파·파편 생성

**S03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 복셀 절단 후 연결 성분 분리·기계 상태 갱신 — `tests/test_composite_topology.py`
- [ ] **최종 게이트 미충족:** 변형 파괴 후 연속 재메시·동적 전문 엔진 재등록

**S04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 재료 복셀 마모와 도구 가공 시연 — `tests/test_tool_work_prototype.py`
- [ ] **최종 게이트 미충족:** 자유 도구의 인과적 절단·접합·실제 건축 전 과정


### F · 유체·수문

**F01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 폐쇄 3D MAC 유동·압력투영·수치검증 — `tests/test_advanced_fields.py`
- [ ] **최종 게이트 미충족:** 이동 경계·자유수면·유입/유출·운동량 정확도

**F02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 국소 고체 침수 부력과 유체 상태 참조 계산 — `tests/test_fluid_em.py`
- [ ] **최종 게이트 미충족:** 양방향 강체-유체 힘 교환/움직이는 경계 FSI

**F03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 한정 대기·표면·토양수 보존형 순환과 확산 — `tests/test_water_cycle.py`
- [x] **부분 구현·검증:** 실제 토양수 격자 포화도 경계 이동과 지표수 수면/지형에 의한 중력 경계 이동 — `tests/test_soil_boundary_transport.py` 및 `tests/test_surface_boundary_transport.py`
- [x] **부분 구현·검증:** 지표수 경계 수면 CFL 및 중력 위치에너지 비증가 검사 — `tests/test_surface_boundary_transport.py`
- [x] **부분 구현·검증:** 표면·토양 경계 수송의 통합 보존량과 원자적 실패 복원 — `tests/test_active_region_water.py`
- [x] **부분 구현·검증:** 실제 수면 내부 유량·공극 제한 침투·토양 수평 확산과 경계 수송의 원자적 분할 — `tests/test_local_region_fields.py`
- [x] **부분 구현·검증:** 토양수 경계의 명시적 안정성 한계 자동 시간세분화와 2셀 해석해/물 수지 수렴 검사 — `scripts/validate_adaptive_boundary.py`
- [ ] **최종 게이트 미충족:** 지하수 수두 기반 유동·청크 물리 경계·현실 교정

**F04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 기체종 유한체적 이류/확산과 반응 생성물 방출 — `tests/test_gas_transport.py`
- [x] **부분 구현·검증:** 활성 청크 사이 3D O₂·CO₂ 등 종별/원소별 보존 경계 확산, 수치 CFL·시간 수렴 — `tests/test_gas_boundary_transport.py`
- [x] **부분 구현·검증:** 개별 청크 3D 기체 수동 확산의 종별 몰수·시간 세분화 수렴 검사 — `tests/test_local_region_fields.py`
- [x] **부분 구현·검증:** 동일 3D MAC 유속을 사용하는 기체 이류·감열 이류의 부분 결합과 종별 몰수·감열 에너지 보존 — `tests/test_local_gas_heat_advection.py`
- [x] **부분 구현·검증:** Boussinesq 유효 온도 범위의 실제 온도장→3D MAC 부력/압력 투영→기체 이류 및 고유 유속장 영속화 — `tests/test_thermal_buoyancy_world.py`
- [x] **부분 구현·검증:** 청크 간 외부 지정 바람 경계의 O₂·CO₂ 양방향 순이동·종별/원소별 보존·CFL 안정성 및 해석해 시간 수렴 — `tests/test_inter_region_wind.py`
- [x] **부분 구현·검증:** 청크 경계 지정 바람의 온도차 감열 혼합을 동일 실제 3D 열 소유자에 적용, 균일온도 불변·에너지 보존·CFL/롤백·디스크 재시작/시간 수렴 검증 — `tests/test_wind_heat_exchange.py`
- [ ] **최종 게이트 미충족:** 토사·용질·기체/열의 실제 강결합과 경계 거래


### T · 열역학

**T01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 유한 체적 3D 열전도/물체 열교환 참조 — `tests/test_advanced_fields.py`
- [x] **부분 구현·검증:** 인접 활성 지역의 3D HeatField 실제 셀 사이 전도, 열용량·전도도 이종 물질·에너지 보존 — `tests/test_heat_boundary_transport.py`
- [x] **부분 구현·검증:** 청크 내부 3D 감열 전도·해석해/시간 간격 수렴, 경계와의 분할 결합 — `tests/test_local_region_fields.py`
- [x] **부분 구현·검증:** 실제 3D 열장 표면 패치 연결의 Stefan–Boltzmann 복사열 쌍방 거래, 총열량/셀별 감사·안정성 CFL 및 원자적 롤백·디스크 재시작 — `tests/test_radiative_heat.py` (표면 대응·시야계수는 수동 입력)
- [x] **부분 구현·검증:** 실제 3D MAC 기체 유속에 따른 균일 열용량 기체 감열 이류·대칭 분할 전도·시간 수렴, 휴면/디스크 재시작 동등성 — `tests/test_local_gas_heat_advection.py`
- [ ] **최종 게이트 미충족:** 다양한 재료·이동 경계와 복사/대류 강결합

**T02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 물 엔탈피·빙설 융해 잠열 저장소 — `tests/test_snow_thermal.py`
- [x] **부분 구현·검증:** 실제 지표수↔3D H₂O 기체의 몰수/액체부피 거래와 감열↔잠열의 합산 보존; 제한 포화 수증기 압력/시간 수렴, 언로드·디스크 재시작 — `tests/test_surface_vapor_phase.py`
- [ ] **최종 게이트 미충족:** 증발·응축·임의 재료의 이동 상경계

**T03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 충돌 소산·그리퍼 감쇠·외부 모터 일 측정 — `tests/test_contact_energy.py`
- [x] **부분 구현·검증:** 실제 CPU 충돌별 양의 운동에너지 손실을 사용자 지정 분율로 실제 물체 ThermalNode에 전환, 잔여 손실은 미해결 소유자로 유지, 공유 충돌 이중 지출·원자적 롤백·재시작 검증 — `tests/test_contact_heat_transfer.py` (지반·변형·소리 에너지의 실제 열 소유권은 미구현)
- [x] **부분 구현·검증:** 실제 CPU 충돌 접점의 3D 월드좌표를 등록된 열장 축정렬 셀 범위에 정합하여 해당 HeatField3D 셀에만 에너지 이전, 강체와 셀의 공유 에너지 예산·원거리 충돌 오배정 방지 — `tests/test_contact_heat_grid.py`
- [x] **부분 구현·검증:** 실제 그리퍼 감쇠력×시간에 의한 열 소산을 연결 강체의 실제 ThermalNode에 분율별 이전하고, 미해결 에너지와 스프링 탄성/해제 에너지를 분리해 감사·저장·재생 — `tests/test_grasp_damping_heat.py`
- [x] **부분 구현·검증:** 수문 경계 이동 중 손실된 중력 위치에너지를 미해결 소산으로 진단 — `tests/test_surface_boundary_transport.py`
- [ ] **최종 게이트 미충족:** 실제 소산열/변형에너지로의 닫힌 거래

**T04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 제한된 열·화학 저장소의 에너지 보존 검증 — `tests/test_thermochemical_energy.py`
- [x] **부분 구현·검증:** 증발·응축에서 실제 2D 지표수·3D H₂O 기체·3D 열 소유자의 액상수+기상수/감열+잠열 동시 폐쇄 예산 — `tests/test_surface_vapor_phase.py`
- [ ] **최종 게이트 미충족:** 전체 세계 기계·반응·상변화 총엔탈피 장부


### C · 화학

**C01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 원소 균형 반응과 제한된 반응속도 계산 — `tests/test_thermal_chem.py`
- [ ] **최종 게이트 미충족:** 문헌 반응기구·평형/동역학 적용 범위 입증

**C02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 3D 셀의 산소에 제한된 국소 연소 반응 — `tests/test_reactive_spatial_coupling.py`
- [ ] **최종 게이트 미충족:** 연료 열분해·확산 화염·표면 반응 전선

**C03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 산소 소비·생성물·열 교환의 제한된 연동 — `tests/test_reactive_spatial_coupling.py`
- [ ] **최종 게이트 미충족:** 압력일·형성엔탈피·전량 화학종/상태 통합

**C04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 반응 소멸 시 물질/가스 소유권 분리 일부 — `tests/test_retired_gas_release.py`
- [ ] **최종 게이트 미충족:** 다른 반응·침식·부식 후 형상/물성의 자동 전파


### O · 광학

**O01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 지형·점유 복셀의 실제 광선 시야 판정 — `tests/test_voxel_dda.py`
- [ ] **최종 게이트 미충족:** 모든 물리 재료·다중 반사 및 기하 정밀도

**O02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 복셀 재료색·가시성·식물 그림자 참고 모델 — `tests/test_plant_shadow.py`
- [ ] **최종 게이트 미충족:** 반사율·굴절율·투과·산란의 검증된 모델

**O03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 태양광-그림자-식물 흡광의 국소 연결 — `tests/test_plant_shadow.py`
- [ ] **최종 게이트 미충족:** 계절·대기 복사·야간까지 일관된 광 에너지

**O04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 에이전트 시야의 특권 정보 차단과 RGB 관측 — `tests/test_agent_boundary.py`
- [ ] **최종 게이트 미충족:** 일반 거리 센서·실제 신체 카메라 보정


### A · 음향

**A01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 충격 등 물리 사건 기반 음원 생성 — `tests/test_acoustic_sources.py`
- [ ] **최종 게이트 미충족:** 물체 진동·유체·발성 소스 스펙트럼 모델

**A02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 유한 전파 지연과 지형·물체 차폐 참조 — `tests/test_voxel_acoustics.py`
- [ ] **최종 게이트 미충족:** 재질별 반사·흡음/투과와 환경 교정

**A03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 소형 3D 반사 벽면 음향 파동 실험 — `tests/test_acoustic_wave.py`
- [ ] **최종 게이트 미충족:** 회절/공명·대형 공간 가변 물성 해석

**A04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** System C 외부 프로세스 사운드·청각 계약 — `tests/test_agent_boundary.py`
- [ ] **최종 게이트 미충족:** 실제 발성기/귀 물리·수신 신호 생리


### E · 전자기

**E01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 3D 정전기 Poisson 및 기본 쿨롱 힘 — `tests/test_advanced_fields.py`
- [ ] **최종 게이트 미충족:** 다재질 경계와 전하 재배치/정밀 해 검증

**E02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 집중 정저항 회로·줄열 참고 계산 — `tests/test_fluid_em.py`
- [ ] **최종 게이트 미충족:** 동적 도체 접촉·배선/회로 재구성

**E03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 주기 경계 진공 Maxwell 3D 참조 — `tests/test_maxwell.py`
- [ ] **최종 게이트 미충족:** 도체·유전체·흡수 경계·시간 유도 완성

**E04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 회로 전력→열 노드 기본 연계 — `tests/test_fluid_em.py`
- [ ] **최종 게이트 미충족:** 전류·자기력·물질 및 역학 양방향 결합


### G · 기후·생태

**G01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 강수·증발·식생 증산의 유한 수분 장부 — `tests/test_water_cycle.py`
- [ ] **최종 게이트 미충족:** 실제 3D 기후 역학·극한 사건/청크 간 전파

**G02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 개별 식물 탄소 소유량과 물리 충돌 복셀 연동 — `tests/test_plant_colliders.py`
- [ ] **최종 게이트 미충족:** 씨앗부터 성장하는 3D 뿌리·줄기·잎·영양/생리

**G03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 동물의 힘 기반 이동·상해·스냅샷 실험 — `tests/test_animal_physics.py`
- [ ] **최종 게이트 미충족:** 관절·근육·균형 보행·대사/번식 검증

**G04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 규칙 기반 섭식/먹이 상호작용 참고 — `tests/test_grazing_chain.py`
- [ ] **최종 게이트 미충족:** 다종 먹이망·미생물·감염·번식의 장기 실측 교정


### I · 통합·검증

**I01** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 다중솔버 CPU 후보 실행·부분 보존량 확인·실패 원본 유지 — `tests/test_transaction_batch.py`
- [x] **부분 구현·검증:** 지표수·토양수 청크 경계의 단일 후보 상태 검증 후 동시 커밋 — `tests/test_active_region_water.py`
- [x] **부분 구현·검증:** 지표수·토양수·열장 세 도메인 및 선택적 기체종의 전체 원자적 커밋/롤백 — `tests/test_active_region_fields.py`
- [x] **부분 구현·검증:** CPU World.time·강체·활성 물·열 필드를 동일 스냅샷/원자적 실행으로 재현 — `tests/test_active_region_runtime.py`
- [x] **부분 구현·검증:** 내부 로컬/경계 수송·CPU 강체·휴면 청크 아카이브의 재생/실패 후 전체 원본 유지 — `tests/test_local_region_fields.py` 및 `tests/test_region_residency.py`
- [ ] **최종 게이트 미충족:** 모든 네이티브 포함 전역 상태·질량/열/화학 거래

**I02** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 별도 AI 프로세스 감각/행동 JSON 계약 및 월드 정답 격리 — `tests/test_agent_boundary.py`
- [ ] **최종 게이트 미충족:** 다종 물리 감각·신체 구동과 완전한 재현/격리

**I03** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** 로컬 WebGL 관찰자·물리형상/시간조작/스냅샷 — `tests/test_observer_scene3d.py`
- [x] **부분 구현·검증:** 116m 3D 관찰 지형·시각 프록시 산/강/숲/동굴, 물리적으로 등록된 탐험 캐릭터·F 카메라 전환·WASD 물리 입력/E 근거리 힘 상호작용/Space 점프 — `tests/test_explorer_observer.py`
- [x] **부분 구현·검증:** 재생 중 힘 적용으로 인한 UI 강제 일시정지 제거, 60Hz 카메라 렌더·정적 메시 캐시·경량 동적 상태 요청 및 키보드 장시간 replay 이력 컴팩션 — `scripts/smoke_observer_interaction.js` 및 `tests/test_explorer_observer.py`
- [x] **부분 구현·검증:** 터치 캐릭터 이동 가상 스틱·상호작용·점프와 브라우저 입력 이벤트 모의 실행, 넓은 지형 동적 패킷 크기 비교 — `scripts/smoke_observer_interaction.js` 및 `scripts/validate_observer_interface.py`
- [x] **부분 구현·검증:** 창 포커스 상실·탭 숨김·시점 전환 시 키보드/터치 이동과 예약 점프를 해제하여 의도하지 않은 캐릭터 가속을 방지 — `scripts/smoke_observer_interaction.js` (Node 가상 DOM; 실제 브라우저 E2E는 별도 필요)
- [ ] **최종 게이트 미충족:** 대규모 E2E·실험 제어/고성능 관찰·완전 재생

**I04** · [원본 완료 기준](SYSTEM_A_FINAL_ACCEPTANCE.md)
- [x] **부분 구현·검증:** pytest·수치·검증 ZIP·고정된 SA-1.0 구조 검사 — `tests/test_final_acceptance_contract.py`
- [ ] **최종 게이트 미충족:** 48개 정량 승인 기록·10개 통합실험·실측/성능 평가

## 진행 기록 — 2026-11-08 W04/F03/T01/I01 경계 개선

- 인접 활성 청크 간 물·열 이동: `src/systema/soil_boundary_transport.py`, `surface_boundary_transport.py`, `heat_boundary_transport.py`.
- 지표수·토양수의 동일 후보 검증/원자적 확정: `src/systema/active_region_water.py`.
- 검증: `tests/test_soil_boundary_transport.py`, `tests/test_surface_boundary_transport.py`, `tests/test_active_region_water.py`, `tests/test_heat_boundary_transport.py`.
- 추가: `active_region_fields.py`에서 세 도메인 공통 트랜잭션; `scripts/validate_region_boundaries.py`로 해석해/시간 수렴/물·열 보존 및 지표수 중력 위치에너지 확인.
- 신규: `active_region_runtime.py`의 CPU World 단일 시계·지역 필드 전체 후보/저장/복원. `scripts/smoke_active_region_runtime.py`에서 실제 3D 지형·낙하 강체와 2개 활성 지역의 통합 실행.
- 한계: 독립적으로 생성된 ACTIVE 타일 입력을 수용하며, World 전역의 자동 휴면/재활성화·장기 청크 사건/수두·3D 자유수면/화학 열 강결합까지 완료한 것은 아님. **최종 48개 승인은 계속 미완료.**

## 진행 기록 — 2026-11-08 W04/F04 기체종 경계

- `gas_boundary_transport.py`: 인접 청크의 3D GasSpeciesField3D 셀 사이 실제 O₂·CO₂ 등의 몰수 이동, 종별/원소별 총량 검사, 해상도/CFL 검사.
- `tests/test_gas_boundary_transport.py`: 종별 물량/원소 보존, 3D 공유면 주소, 120 스텝 및 동일 상태 재시작.
- `scripts/validate_region_boundaries.py`: 수동 확산의 2-저장소 해석해 비교 및 시간 간격 세분화 검증.
- **주요 제한:** 기존 물·열·화학 반응 공간장과 기체 엔탈피·압력/유동이 완전히 강결합되지 않았다. 최종 W04/F04 승인은 여전히 미완료.

## 진행 기록 — 2026-11-08 v0.77 선택적 기체종의 World 통합

- `active_region_fields.py`: surface/soil/heat에 수동 3D 기체종 소유자까지 포함한 원자적 후보 검증과 단일 커밋.
- `active_region_runtime.py`: 단일 CPU World 시계와 네 영역 소유자 상태 저장/복원(v2), 이전 v1 스냅샷 호환.
- `smoke_active_region_runtime.py`: 실제 지형·낙하 강체와 공유 경계 물·열·O₂ 기체를 동시 검증.
- 보호: World에 저장 불가능한 외부 열·화학·형상 보호 콜백이 존재하면 복제 실행을 명시적으로 거부.
- 한계: 가스 엔탈피, 반응/대류, 전역 대기, 네이티브 내부 상태 롤백 등은 아직 최종 기준에 미달.

## 진행 기록 — 2026-11-08 v0.78~v0.79 지역 상주/로컬 다중솔버

- W02: `region_residency.py`의 네 가지 청크 상주 상태, 압축 스냅샷과 시간/무결성 검사, 관찰자/강체 기반 정책, 엄격한 0유량 스텝 생략. `tests/test_region_residency.py`.
- W03/F03/T01/F04/I01: `local_region_fields.py`의 지표수 내부 이동·침투·토양 확산·3D 열전도·기체 확산 및 `active_region_runtime.py`의 로컬 반 스텝/지역 경계/로컬 반 스텝을 단일 World 시계 후보로 실행. `tests/test_local_region_fields.py`.
- 정량 실험: `scripts/validate_region_residency.py`(12개 청크, 정확한 전체 계산 동일성/저온 상태 배열 저장 감소), `scripts/validate_local_region_fields.py`(열·토양·기체의 해석해 시간 수렴), `scripts/smoke_local_region_runtime.py`(실제 3D 지형 2청크+강체).
- 문서: `docs/V78_REGION_RESIDENCY.md`, `docs/V79_LOCAL_OPERATORS.md`.
- **중요 제한:** BACKGROUND 별도 저해상도 솔버, DORMANT 장기 기후/생태 진화와 외부 파일 저장, 네이티브 원자적 실행, 실측 다중물리 교정은 아직 없다. 내부 로컬 수송 중에는 0유량 청크 계산 생략을 허용하지 않는다. 최종 SA-1.0 게이트 승인 숫자는 변경하지 않는다.

## 진행 기록 — 2026-11-09 W02 실제 디스크 저장·안전한 다중 프로세스 접근

- `disk_region_store.py`: UNLOADED 상태의 불변 SHA-256 파일 블롭, 매니페스트 원자적 교체, 읽기/쓰기 POSIX 잠금, 오래된 세대 쓰기 거부, 안전한 미참조 블롭 정리, 1개 지역 독립 조회.
- `tests/test_disk_region_store.py`: 디스크 기록·실제 물리 스냅샷 동일성, 재시작, 손상/시계/CFL 실패, 중복 작성자, 공유 읽기 잠금, 매니페스트 교체 장애주입 및 회수 검증.
- `scripts/validate_disk_region_store.py`: 6청크 물·열·O₂/CO₂ 실험에서 전체 메모리 월드와 단계별 상태 비교, stale writer 거부, 블롭 회수량 및 단일 지역 조회 기록.
- `docs/V80_DISK_REGION_STORAGE.md`: 파일시스템 보장과 제한사항 기록.
- **제약:** 파일 상태의 cold paging은 개선됐으나 연산 중 모든 청크를 필요한 물리 스텝에 다시 읽으므로, 계산 최대 메모리·진정한 multirate LOD의 완료 증거는 아니다. 최종 W02/I01/I04 게이트 승인은 계속 보류.

## 진행 기록 — 2026-11-09 v0.81 이동하는 강체의 청크 책임

- `region_residency.py`: World CPU 강체가 차지하는 청크를 현재/다음 물리 시간에 확인하여 수동 언로드를 거부하고, 이동이 일어난 목적지 청크를 원자적 후보에서 ACTIVE로 승격한다.
- `tests/test_region_residency.py`: 강체가 실제 128m 경계를 넘어 압축 타일에 도착하는 재현 실험, 레거시 압축 상태에서의 강체 복구, 계산 생략 건수 정확성 및 전체 메모리 월드 동일성.
- `scripts/validate_disk_region_store.py`: 디스크 상태의 물·열·기체와 강체 이동을 하나의 월드 시계 아래 비교하고 목적지 청크가 ACTIVE가 되는지 확인.
- **한계:** System A의 독립 동물 및 네이티브 엔진의 비직렬화 객체까지 포함한 범용 객체 소유권 이전과 물리적 LOD는 여전히 미완성이다.

## 진행 기록 — 2026-11-09 v0.82 World 강체의 청크 이동 사건

- `World.advance`: 매 CPU 물리 서브스텝 전후에서 강체의 지역 변화가 있는 경우에만 `body_region_transition`을 생성해 이동한 실제 서브스텝 시간 구간을 기록.
- `tests/test_world_region_crossing_events.py`: 이동·대각선·비이동·등록 순서·체크포인트 이어 실행·시간 오류에 대한 결정론 검증.
- `scripts/validate_disk_region_store.py`: 청크를 넘어온 강체가 압축된 목적지 청크를 실제 활성화하고, 사건 로그가 디스크와 전역 월드 상태에 함께 저장되는지 확인.
- `docs/V82_REGION_CROSSING_JOURNAL.md`: 연속시간 TOI 미지원, 경로 중간 다중 청크·동물/화재/전염 이동까지 자동 해결한 것은 아니라는 한계를 기록.
- **최종 상태:** W04의 나머지 물질·동물·기후 사건 인과성 및 이종 청크 롤백은 미완료이며 본 신규 부분 구현으로 게이트를 승인하지 않는다.

## 진행 기록 — 2026-11-09 v0.83 탐험 인터페이스·시각 프록시

- 기본 `nature` 관찰 화면: 116m 넓이의 실제 높이장과 산·강·숲·동굴 입구의 재현 가능한 **비물리 시각 장식**. `observer_scene.py`에서 실제 물·재료·몸체 데이터와 프록시 표시를 분리한다.
- 탐험 캐릭터: `explorer.py`의 실제 70kg 구형 CPU 강체 `explorer_avatar`, 속도 제한 힘 제어·지면 근처 점프·거리 검증 양방향 힘 상호작용. UI의 사람형 외관/팔·다리 애니메이션은 물리 신체가 아닌 시각 근사다.
- 인터페이스: `observer_page.py`의 관찰자/1인칭 F 전환, WASD 이동, E 주변 동적 물체 밀기, Space 점프, 브라우저 pointer-lock 시선 제어. 재생 중 `action()`이 `stop()`을 호출하던 문제를 제거.
- 렌더: 3D 카메라를 `requestAnimationFrame`에서 갱신, 정적 3D 지형/장식용 WebGL VBO 캐시, `/api/scene3d?dynamic=1`로 동적 본체만 갱신.
- 테스트: `tests/test_explorer_observer.py`(실제 CPU 보존/재시작·서버 HTTP·프록시 무결성·자바스크립트 문법 및 경량 상태), `scripts/smoke_observer_interaction.js`(재생 유지·F/WASD/E 이벤트/서버 요청).
- **미완성:** 실제 강·산·동굴/숲 배경의 충돌·수문·생태 물리, 사람 근골격/보행·촉각 시스템 C, 모바일 제스처 실제기기 검증, 실제 브라우저 GPU 픽셀/FPS·모바일 실기기 E2E. I03/W01/G02/F03의 최종 승인 미충족.

## 진행 기록 — 2026-11-09 v0.84 CFL 적응형 경계 계산

- `active_region_runtime.py`: 기존 실제 물·열·기체·강체/시간 공동 실행에서 CFL/Courant 초과 시 후보 상태를 폐기하고 절반·4분의 1·... 시간 분할로 재실행. 한 틱이 아니라 **전체 분할이 성공한 경우에만 커밋**, 모든 실제 서브스텝 경계 전송량을 집계.
- `region_residency.py`, `disk_region_store.py`: 압축/디스크 청크 복원과 재저장을 포함한 동일 시간 적응 경로, 0유량 추측 최적화와의 불안전한 조합 거부.
- `tests/test_adaptive_region_integrator.py`: 인위적으로 CFL이 초과되는 실제 지형 수면, 2D 토양수·3D 열·3D O₂/CO₂, 강체 스텝, 수동 적분과 정확 비교, 실패 롤백, 순서 독립, 저장 재시작, 로그 일치.
- `scripts/validate_adaptive_boundary.py`: 두 셀의 exp(-2Dt/dx²) 해석해에서 2/4/8 스텝 시간 수렴, 열·토양수·산소의 폐쇄계 에너지/물량/몰수 수지.
- `docs/V84_ADAPTIVE_REGION_INTEGRATOR.md`: 적용범위 및 한계 명시. 공간적 LOD·Darcy–Richards 압력장·고충실 유체·네이티브 상태 보관은 완료되지 않았으므로 SA-1.0 게이트 미승인.

## 진행 기록 — 2026-11-09 v0.85 청크 경계 실제 유량/시간 사건

- `surface_boundary_transport.py`·`soil_boundary_transport.py`·`heat_boundary_transport.py`·`gas_boundary_transport.py`의 실제 도너 제한/열 전도/기체 확산 이후 승인된 방향별 청크 페어 유량을 선택적으로 집계.
- `active_region_fields.py`: 실제 솔버 전송 합계와 방향별 이벤트 합계를 독립적으로 비교해 일치하지 않으면 후보 단계 롤백.
- `active_region_runtime.py` 및 paging/disk World: `trace_face_ledger=True`에서 실제 청크 사이 표면수[m³]·토양수[m³]·열[J]·기체종[mol] 이동 기록을 관측된 월드 소분할 시간 구간에 등록. 다중 시간 간격 적응 실패 시에만 남는 가짜 사건을 원본에 적재하지 않음.
- `tests/test_region_flux_journal.py`: 4지역 양방향 실제 유량과 폐쇄계 수지·시간 구간·순서 독립·메모리/디스크 영속성·실패 시 완전 롤백.
- `scripts/validate_region_flux_journal.py`·`docs/V85_FACE_FLUX_PROVENANCE.md`: 4청크 정량 감사와 한계 기록.
- **제약:** 병원체/동물/화재의 전체 물리적 이동 사건, 진정한 대규모 out-of-core 시공간 소유권, 실측 교정 등 W04 최종 승인 조건은 여전히 미완료.

## 진행 기록 — v0.88 T01/F04 유속에 의한 실제 감열 이류

- `local_region_fields.py`: 기존 GasSpeciesField3D의 MAC 유속장을 이용한 HeatField3D 감열 에너지의 유한체적 수송과 3D 열전도를 대칭 시간 분할로 결합. density·heat capacity·속도장 안정성 검증 실패 시 전체 World 후보 롤백.
- `active_region_runtime.py`, `region_residency.py`, `disk_region_store.py`: opt-in `gas_heat_advection=True`를 월드/청크/디스크 계산에 전달. 경계 유량·물질/열/기체 보존·World 시간·사건 로그를 동일 체크포인트에 저장.
- `scripts/validate_gas_heat_advection.py`: 4셀 닫힌 MAC 와류의 expm(Q t) 독립 해석해와 2/4/8/16 시간 세분화 수렴, 양수 온도·감열 J·O₂/CO₂ mol 보존.
- `docs/V88_GAS_HEAT_ADVECTION.md`: 고정 가스 유속/균일 열용량만 허용하는 일방향 제한 모델이며 완전한 기후·압축성 CFD·청크 간 바람 이류와는 다르다는 유효 범위 기록. **T01/F04/I01 최종 게이트는 미승인.**

## 진행 기록 — v0.89 열→기체 MAC 부력 압력 투영

- `local_region_fields.py`: 3D 온도장에서 Boussinesq 부력을 계산해 기존 MAC 압력 투영에 전달, 저장된 MAC 유속으로 O₂/CO₂와 감열 에너지 상태를 함께 이동. 작은 온도 상대편차(10% 이내)·균일 열용량·동일 밀도에만 opt-in 적용.
- `active_region_runtime.py`·`region_residency.py`·`disk_region_store.py`: 변화한 기체 유속장을 World 시간과 원자적으로 저장·재시작; 열·기체 보존 검사 실패 시 후보 롤백.
- `scripts/validate_thermal_buoyancy.py`: 2×2×2 온도 교란에서 수직 유속 발생/발산 억제/시간 세분화 수렴, O₂/CO₂ 몰수·감열 J 및 미해결 MAC 운동에너지 진단.
- **한계:** 부력에 의한 중력 위치에너지→유동 운동에너지 이전의 완전한 에너지 장부가 없다. 따라서 T04/G01/F01, 최종 T01/F04/ I01 게이트는 **미완성**이다.

## 진행 기록 — v0.90 청크 경계 보존형 지정 풍속 기체 이동

- `inter_region_wind.py`: 인접 두 3D 청크의 +X/+Y 공동면에 대해 지정 풍속(m/s)을 영속화하고, 청크별·높이층별 체적 출입 균형, 도너 셀 유출 CFL, 농도 비음수, 종별 전역 몰수 및 방향별 청크 재고 거래를 모두 검증한 뒤 실제 3D 기체 셀에 보존형 이류를 적용.
- `active_region_runtime.py` 및 paging/disk: 기존 분자 확산과 구분된 `wind_gas` 기체 이동·출발지/목적지·시각 이벤트, 적응형 CFL 재시도, 스냅샷/언로드/재활성화/디스크 영속화. 레거시 무풍 스냅샷은 완전히 동일한 구조 유지.
- `scripts/validate_inter_region_wind.py`: 양방향 대류 두 흐름의 해석해 `c(t)=c(0)exp(-v*t/dx)`와 1/2/4/8/16 스텝 수렴, 화학종별 몰수/열/물 예산, 사건 수 검증.
- **정확도 한계:** 바람은 독립적으로 지정한 지역 경계조건이지 지역 압력/내부 MAC 계산에서 유도한 바람이 아니다. 내부 셀마다 공기 질량 연속성은 미해결이며 공기 압력·운동량·엔탈피 전달도 완성되지 않았다. W04/F04/T01/I01 최종 게이트 미승인.

## 진행 기록 — v0.91 청크 경계 바람에 의한 보존형 감열 혼합

- `inter_region_wind_heat.py`: 기존 `RegionalWindFace`의 풍속 크기에 비례한 온도 차 교환. 임의로 지정한 기준 온도에 대한 온도 편차 차이를 사용해 온도가 균일한 경우 새 열을 생성하지 않으며, 3D 열 셀의 감열[J]을 실제 출발/도착 청크에서 쌍으로 갱신. 균일한 부피 열용량·허용 온도 범위, 셀별 안정성 CFL, 전역/청크 에너지 재고 감사·음수온도 방지 후 원자적 커밋.
- `active_region_runtime.py`, `region_residency.py`, `disk_region_store.py`: opt-in `wind_heat_exchange=True`의 World/타일/디스크 전달, 시간/방향별 실제 열 사건 기록, adaptive boundary rollback 및 기존 wind gas·전도와 함께 작동.
- `scripts/validate_wind_heat_exchange.py`: 닫힌 두 셀 감열 혼합의 해석해 `ΔT(t)=ΔT(0)exp(-2|v|t/dx)`와 1/2/4/8/16시간 수렴·열/종별 몰수 보존·일관된 리플레이.
- **유효 범위:** 해석 가능한 대칭 열 혼합이며 압력/내부 MAC 운동량으로부터 계산된 **실제 공기 질량 이동에 따른 엔탈피 이류는 아니다**. 열·기체 물리 소유자는 실제이나 전체 F04/T01/W04/I01 최종 게이트는 미완성.

## 진행 기록 — v0.92 실제 지표수·H₂O 기체·감열/잠열의 상변화

- `surface_vapor_phase.py`: 실제 SurfaceWater.depth (m), GasSpeciesField3D.H2O (mol/m³), HeatField3D.temperature/capacity (J/K)의 세 소유자에 대해 273–323K Magnus 포화 증기압의 제한 완화율 모델에서 증발·응축; H₂O의 액체↔기체 몰수, 증발 잠열 소비·응축 잠열 방출. 외부/가짜 물질 저장소 없음.
- `local_region_fields.py`: 기존 내부 물/열/기체 계산과 동일 World 스텝에서 opt-in `water_vapor_phase=True`. 개별 물/열/H₂O 재고 변화 대신 **총물량(액체 수등가+기체 H₂O)** 및 **감열+기체 H₂O 잠열**에 대한 폐쇄 감사; 실패한 후보 전체 롤백. 기존 비활성 경로는 유지.
- `region_residency.py`, `disk_region_store.py`: ACTIVE·UNLOADED 및 디스크 재시작의 물·잠열 통합 소유권 감사와 오랜 이력 간 일관성; 월드 시간과 상변화 위치별 사건 기록.
- `scripts/validate_phase_change.py`: 128-스텝 독립 참조에 대한 4/8/16/32/64스텝 시간 수렴과 물/잠열 합산 보존, H₂O 증가·지표수 감소·온도 하강을 확인.
- **제한:** 포화 방정식과 고정 잠열을 이용한 감소차원 모델이다. 대기압/습구·복사·구름·강수·수증기 확산 연계/중력 위치에너지까지 열-기계 전체 에너지로 닫힌 모델이 아니므로 T02/T04/F03/F04/I01 최종 게이트는 미완료.

## 10개 통합 실험의 상태

| 실험 | 현재 근거/진척 | 최종 판정 |
|---|---|---|
| EXP01 | 복셀 파편 분리·단순 파괴 참고 시나리오 | ☐ 실제 하중에서 날카로운 석기 생성·재사용 미입증 |
| EXP02 | 복셀 목재 가공 및 질량/마모 장부 | ☐ 결 방향 따라 절단되는 실체·재사용 미입증 |
| EXP03 | 유한 산소 기반 반응/열/생성물 모델 | ☐ 실제 발화·화염·재료 열분해·연기 전체 미입증 |
| EXP04 | 강체 관절·그리퍼·접촉 기본 기능 | ☐ 절단재 조립과 하중에 따른 구조물 파손 미입증 |
| EXP05 | 점토 건조·소결 상태 참고 모델 | ☐ 가공된 용기의 누수/수압/소결 전체 미입증 |
| EXP06 | 물·탄소·식물의 일부 연결 | ☐ 씨앗→성체 3D 성장·수확·부패 전체 미입증 |
| EXP07 | 동물 물리 이동·충격 손상 참고 | ☐ 수렵→사체/조직/자원 거래 전체 미입증 |
| EXP08 | 규칙 기반 탑승 허용·물리 하중 참고 | ☐ 실제 다관절 보행·균형·수송·대사 결합 미입증 |
| EXP09 | 신체 청각/발성 계약·유한 지연 음향 | ☐ 실제 발성기/매질 음향 종합 벤치마크 미입증 |
| EXP10 | 1mm급 국소 표면 마모와 복셀 가공 | ☐ 모든 충돌/시야에서 영구 3D 문양 일관성 미입증 |

**요약:** 위 체크된 항목들은 각각 한정된 **기존 구현의 확인 표시**다. 48개 최종 게이트 및 10개 EXP 승인 수는 계속 **0/48, 0/10**이다. 이 두 숫자를 부분 구현 수와 혼용하지 않는다.


## 진행 기록 — v0.93 W04 복수 청크 경유 추정 사건 (2026-11-09)

- `region_path.py`: 물리 서브스텝 양 끝점의 2D 직선에 대해 128m 경계 교차를 순서대로 기록한다. 수평/수직/역방향/꼭짓점 동시 교차와 최대 126회 논리 월드 그리드 경유를 처리한다.
- `world.py`: 실제 강체 시작/종료 상태 및 실제 World 서브스텝 시간 구간에 따라 추정 중간 청크 사건을 누락하지 않고 저장한다.
- `tests/test_world_region_crossing_events.py`: 고속 3청크 이동, 경계 끝점, 역방향, 대각선, 멀티 바디 순서, 재시작 테스트.
- **한계:** 양 끝점 직선은 실제 충돌/곡선 중간 궤적의 관측이 아니며 TOI/충돌/다른 물리 도메인의 경유는 증명하지 않는다. W04 및 전체 SA-1.0 최종 게이트 미승인.


## 진행 기록 — v0.94 W04 열린 월드 경계 이탈·재진입 사건

- `world.py`: 현재 강체가 논리 64×64 청크 영역 밖으로 나가거나 다시 들어올 때 `body_world_boundary_transition` 사건과 `boundary_kind=exit/entry`를 기록한다. 불명인 외부 지역은 JSON null이며 실제 시간 서브스텝 구간을 가진다.
- `tests/test_world_region_crossing_events.py`: 이탈, 재진입, 처음부터 외부에 있던 강체의 진입, 스냅샷 재생, 정상 내부 통과에서 유령 경계 사건이 없는지 확인한다.
- **한계:** 공간적 경계는 열린 정책이며 충돌벽/반사/중력 에너지 정산이나 외부 지역의 물리적 소유권은 구현하지 않는다. 끝점 둘 다 외부인 경우 중간의 내부 경유는 알 수 없다. W01/W04 최종 게이트 미승인.


## 진행 기록 — v0.95 W03 상태 동일성 진단용 정규화 해시

- `state_digest.py`: `World.to_dict()` 물리 스냅샷에서 본체 ID와 지역 좌표의 등록 순서만 정규화한 SHA-256 제공. 사건·관절·그리퍼 순서는 물리적으로 의미가 있을 수 있으므로 유지한다. 중복/누락 ID는 검사한다.
- `world.py`: `canonical_state_digest()` 진단 메서드 제공. 기존 `PrototypeTimeline.fingerprint`의 tamper-evident exact checkpoint 해시는 **변경하지 않는다**.
- `tests/test_state_digest.py`: 독립 강체 및 지역 생성 순서 변경에도 같은 실제 상태 비교, 개별 물리값 변화 탐지, 시간 순서 사건 해시 차이, 스냅샷 불변·재시작 검증.
- **한계:** 이후 접촉/제약의 적분 순서가 달라도 미래 상태가 같다는 보증이 아니다. 독립 실험의 진단용이며 W03 최종 수치 재현성 게이트 미승인.


## 진행 기록 — v0.96 T01 실제 3D 셀 복사열 패치 쌍방 전달 (2026-11-09)

- `radiative_heat.py`: 두 실제 HeatField3D 셀을 외부에서 정의한 동면적 확산-회색 패치로 연결하고 Stefan–Boltzmann 4제곱 온도차에 따라 J 단위 복사열 교환. 방출율·상호 시야율·패치 면적 지정, 사전 셀별 CFL 검사/전역 에너지 및 셀별 방향 거래를 감사한 뒤 원자적으로 커밋.
- `active_region_runtime.py`: opt-in `radiative_heat_exchange=True`, World 시간·사건 장부·적응 소스, 영속 스냅샷/리플레이; `region_residency.py` 및 `disk_region_store.py`의 언로드 청크 복구·디스크 재시작 경로와 동등성.
- `scripts/validate_radiative_heat.py`: 두 표면 패치 참조 ODE에 대한 시간 간격 정량 수렴/양쪽 셀 에너지 총합 보존.
- **범위 한계:** 패치의 노출 여부/가림/방향/시야율을 메시·복셀에서 자동 계산하지 않는다. 외부 우주 공간으로의 복사, 재방출, 재료 방출율의 파장 의존성, 유체-열-광의 완전 상호작용은 미구현. T01 및 48개 최종 승인 게이트는 계속 미완료.


## 진행 기록 — v0.97 T03 실제 CPU 접촉 운동에너지 손실의 고체 열전환 (2026-11-09)

- `mechanics.py`: 매 접촉 CPU 충격량 연산의 전후 회전+병진 운동에너지 중 양의 감소량을 실제 접촉 이벤트에 귀속한다. 음의 감소량은 기존 수치적 이득 장부에 남겨 열원으로 사용하지 않는다.
- `coupling.py`: 각 강체의 `ThermalNode`에 양의 접촉 손실을 명시적 분율만큼 실제 J로 이전하고 `contact_thermalized_j`와 `unresolved_contact_dissipation_j` 차이를 관리한다. 양쪽 강체의 각 분율 합은 1 이하로 제한한다. 접촉의 재처리는 거부하며 월드 사건과 저장·재시작이 일치한다.
- `scripts/validate_contact_heat.py`: 고립 충돌에서 `K_before + H_before ≈ K_after + H_after + unallocated_loss` 단위 J의 제한된 에너지 수지를 독립 계산한다.
- **한계:** 실제 미시 마찰, 재료 소성변형/파괴/음향 에너지, 지반 열 저장소, 위치에너지, 네이티브 엔진 및 CCD 접촉별 소산 계측은 포함하지 않는다. T03·T04 최종 승인 게이트 미완료.


## 진행 기록 — v0.98 T03 실세계 접촉 좌표→3D 열 셀 전달 (2026-11-09)

- `coupling.py`: 등록된 `HeatField3D`와 축정렬 `origin_xyz`를 물리 월드 미터좌표에 연결한 후, 실제 접촉 좌표가 부피 내부에 있을 때 유일한 해당 셀에만 충돌 소산 J를 전달. 영역 밖 충돌은 열을 허공으로 이동시키지 않고 미해결 손실로 남긴다.
- 실제 물체 `ThermalNode`와 3D 열 셀 링크가 동일 충돌의 소산 에너지를 공유하며 한 소스의 지출 총합이 1을 넘지 않도록 한다. 모든 대상의 열용량·합계·온도 유효성을 검사한 후에만 온도·기록·누적 장부 원자 반영.
- `tests/test_contact_heat_grid.py`, `scripts/validate_contact_heat_grid.py`: 충돌 셀의 유일한 변화, 타 위치 오배정 거부, 실제 분배 에너지 보존, 완전 트랜잭션 롤백, 냉재시작 재현 및 잘못된 링크를 검증.
- **제약:** 축정렬 균일 3D 열장만 지원하며 동적으로 움직이는 토양·망/복셀 인터페이스와 자동 결합하는 일반 국소 접촉열 솔버는 아니다. 실제 형상 점-열장 위치 매핑은 등록자가 제공한다. T03/T04 최종 합격 미승인.


## 진행 기록 — v0.99 T03 실제 스프링-그리퍼 감쇠 열전환 (2026-11-09)

- `mechanics.py`: 그리퍼별 감쇠 파워의 수치 적분값을 해당 CPU 물리 스텝 단위 J로 기록한다. 기존 `grasp_damping_heat_j`는 총 실제 감쇠원으로 유지하고, `grasp_thermalized_j`는 실제 ThermalNode로 이미 지급한 양으로 구분한다. 차이는 `unresolved_grasp_damping_j`.
- `coupling.py`: `register_grasp_heat`는 연결된 두 강체의 열 공유 비율 합이 1 이하가 되게 검증하고, 이미 계측된 실제 감쇠 에너지만 열로 한 번 지급한다. 링크 해제 이후에는 남아 있는 감쇠량이 있으면 처리한 뒤 링크를 정리한다. 완전 후보 트랜잭션과 실제 월드 시간 사건 기록 유지.
- `scripts/validate_grasp_damping_heat.py`: 두 강체의 실제 그리퍼 충돌 없는 폐쇄 환경에서 스프링 에너지+운동에너지+감쇠+실제 열·잔액의 제한된 결산을 확인한다.
- **제약:** 스프링 파괴/해제 시 미해결 탄성 에너지 `grasp_unresolved_release_energy_j`는 감쇠 열원으로 재분류하지 않는다. 실제 생체 근육/모터 전원, 네이티브 그리퍼, 공간별 열분포를 대표하지 않는다. T03/T04 최종 승인 미완료.


## 진행 기록 — 동적 FEM F1a World 배타적 소유/시계·재시작 연결 (2026-11-09)

- `World.add_deformable`: 별도 변형체만이 자신의 질량·운동·탄성 에너지를 소유하고 같은 ID의 강체·복셀·화학/파편과 중복 등록/우회 소유를 거부한다.
- `World.step_mechanics`와 `World.advance`: 독립 변형체의 수치 안전 간격에 따라 실제 노드 변형을 적분하고 시계를 전진. 배경 fast-forward로 변형체를 조용히 정지시키는 경로를 거부한다.
- `World.to_dict/from_dict`: 기존 빈 월드 출력 호환을 유지하면서 선택적으로 변형체의 국소 기준·변위·속도/장부/원점을 저장·복원한다.
- 회귀 추가: `tests/test_world_deformable_owners.py`. 상세 실험 범위·다음 인터페이스 설계는 `docs/DYNAMIC_FEM_HANDOFF.md`.
- **한계:** 동적 접촉·변형된 충돌 표면/시각 센서 및 에너지-열 양방향 장부 미구현. F1a는 S01/S02/K03/I01/EXP04 최종 통과가 아니다. 전 저장소/CI 검증 결과를 확보하기 전까지 이 하위 기능의 실증 범위도 잠정 상태다.


### 2026-11-10 F1a 안전성 보완 (최종 게이트 승인 아님)

- [x] 활성 변형체 상태에서 native mechanics 초기화를 사전 거부하여 미지원 결합을 막음.
- [x] 강체 solver가 부분 상태 변경 후 실패할 때 기존 Body 참조와 역학 상태/원장을 복구하고 변형체 후보를 미커밋 상태로 유지함.
- 관련 단위/회귀 20 passed (Linux Python 3.13, `PYTHONPATH=src uv run --no-project --python /opt/pyvenv/bin/python python -m pytest -q tests/test_world_deformable_owners.py tests/test_dynamic_fem.py`). 독립 World 변형체 수치 검증 passed (최대 꼭짓점 위치 오차 1.4210854715202004e-14 m, 운동량 오차 9.936877048100784e-19 N·s, 저장/재생 exact). 실행 환경의 `PYTHONPATH` 누락으로 최초 수집 실패 후 수정·재실행함.
- 미검증: 전체 pytest, Docker/Chrono/Newton/Cantera 네이티브, 실제 양방향 강체-변형체 충돌, F3/F4. SA-1.0 48 게이트와 10 EXP는 이번 변경으로 신규 승인하지 않음.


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
