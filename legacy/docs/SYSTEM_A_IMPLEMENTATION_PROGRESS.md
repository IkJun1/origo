# System A 개발 체크리스트 (SA-1.0 파생)

> 개발 작업 목록이다. 게이트 원문은 [SYSTEM_A_FINAL_ACCEPTANCE.md](SYSTEM_A_FINAL_ACCEPTANCE.md), 정식 승인은 [SYSTEM_A_ACCEPTANCE_EVIDENCE.json](SYSTEM_A_ACCEPTANCE_EVIDENCE.json)에만 있다.
> **정식 승인: 0/48, 0/10** (EVIDENCE.json 기준). 아래 `[x]` 개수는 진척률이나 승인 수가 아니다.
> 과거 진행 기록: [history/PROGRESS_LOG_2026-11.md](history/PROGRESS_LOG_2026-11.md).

## 사용 규칙

1. **작업 선택:** 선행 게이트가 진척된 게이트에서 `[ ]` 하나를 고른다. 크면 같은 자리에서 더 작은 `[ ]` 여러 줄로 쪼갠다.
2. **시작 전:** 그 줄 끝에 `(완료 조건: 시험·기준·임계값)`을 적는다. 결과를 본 뒤 완화하지 않는다.
3. **완료:** 테스트가 통과하면 `[x]`로 바꾸고 `tests/...` 또는 `scripts/...` 경로를 붙인다. 남는 한계는 같은 줄 괄호에 적거나 새 `[ ]`로 만든다.
4. **승인과 구분:** 게이트의 모든 줄이 `[x]`여도 게이트 승인이 아니다. 승인은 증거 등록으로만 한다.
5. **형식:** 항목은 한 줄. 실행 로그·이력·날짜는 쓰지 않는다(git과 `verification_results/`가 보관).
6. **삭제:** `[ ]`는 완료하거나 SA-1.0 범위 안에서 더 작게 쪼갤 때만 바꾼다. 범위를 줄이려고 지우지 않는다.

---

## W · 세계·시공간

**W01** · 공통 3D 세계 좌표와 실제 지형 — 선행: 없음
- [x] 전역 3D 지형 청크 경계의 높이·법선 연속성과 충돌 — `tests/test_terrain_world.py`
- [ ] 서로 다른 해상도(LOD) 지형 사이 청크 경계 높이·법선 정합 — 지금 모든 소비자가 해석 지형을 점 표본으로 읽어 LOD 표현 자체가 없다. W02 저해상도 솔버·LOD 메시와 함께 이음매 봉합을 만든다
- [x] 지형 재료·경사를 충돌·RGB 센서·수문이 같은 상태에서 읽는지 교차 검사: 카메라가 해석 기울기·`sample_many` 재료 사용, 구 접촉은 지표 발 위치 수렴 — `tests/test_w01_terrain_consistency.py`
- [x] 증거 실험: 접촉·RGB·수문 정합, 시드·저장 재현성(NUMERICS 7절 W1-cross, 원시값 `output/terrain_consistency_validation.json`) — `scripts/validate_terrain_consistency.py`. 경계 높이/법선 연속성은 위 첫 줄 시험

**W02** · 활성·배경·휴면 세계와 다중 해상도 — 선행: W01
- [x] 지연 청크 로딩과 방문 순서 독립 지형 생성 — `tests/test_terrain_world.py`
- [x] ACTIVE/BACKGROUND/DORMANT/압축 4상태 전환·체크섬·월드 시점 검사·정확 재생 — `tests/test_region_residency.py`
- [x] 경계 구배가 정확히 0일 때만 계산 생략, 다음 틱 재판정 — `tests/test_region_residency.py`
- [x] 관찰자 위치 기반 청크 모드 정책·강체 위치 보호·이동 순서 독립 — `tests/test_region_residency.py`
- [x] UNLOADED 디스크 SHA-256 블롭·원자적 매니페스트·작성자 세대 충돌 방지·미참조 블롭 회수 — `tests/test_disk_region_store.py`
- [x] 전역 배열 복원 없는 단일 청크 조회와 파일 잠금 — `tests/test_disk_region_store.py`
- [x] 강체가 있는 청크의 휴면·언로드 차단, 경계 통과 시 목적지 청크 자동 활성화 — `tests/test_region_residency.py`
- [ ] BACKGROUND/DORMANT 전용 저해상도·다중률 솔버 (지금은 전체 해상도 계산 또는 0유량 생략뿐)
- [ ] LOD 전환 시 경계 유량과 객체(동물·변형체 포함) 소유권 이전
- [ ] 비활성 청크의 장기 진화(기후·생태)를 시간 정지 없이 근사
- [ ] 계산 중 out-of-core: 최대 메모리가 활성 영역에 비례함을 측정
- [ ] 증거 실험: 영역 왕복·순서 변경·LOD 수렴·메모리 추적

**W03** · 결정론적 가상 시계와 상태 재현 — 선행: W01
- [x] coupled 실행의 유한 시간·양의 정수 서브스텝·시계 오버플로·수문/반응 입력 사전 검사, 실패 시 원본 불변 — `tests/test_physics_input_validation.py`
- [x] 시간 입력 안전성과 조작 이력의 결정론적 재생 — `tests/test_prototype_timeline.py`
- [x] 등록 순서 독립 진단용 SHA-256 상태 해시 (미래 적분 순서 독립성은 주장 안 함) — `tests/test_state_digest.py`
- [x] 단일 World 시계에서 활성 지역 물·열·기체·강체 공동 전진·저장·재시작 — `tests/test_active_region_runtime.py`
- [x] 내부 반 스텝–경계 전 스텝–내부 반 스텝 분할과 World 시간 동시 커밋 — `tests/test_local_region_fields.py`
- [x] 경계 CFL 초과 시 물·열·기체·강체·World 시간을 원자적으로 세분화 재실행 — `tests/test_adaptive_region_integrator.py`
- [ ] 기상·생태 스텝과 관찰자 배속을 같은 절대 시계에 연결 (배속이 계산되지 않은 시간을 만들지 않음)
- [ ] RNG·솔버 내부 상태·행동 순서를 스냅샷에 포함, 저장→복원→계속 = 연속 실행 (결정론 허용오차 사전 고정)
- [ ] 네이티브 솔버 포함 장기 저장·복원 비교
- [ ] 증거 실험: 틱·일력·배속·스냅샷·해시 반복 실행, 실패 원본 불변

**W04** · 청크 간 사건·물질 이동의 시간 인과성 — 선행: W02, W03
- [x] 청크 간 원자적 물량 거래와 수동 확산 계획 — `tests/test_region_transport.py`
- [x] 실제 토양수·지표수 저장소의 인접 청크 수송, 두 수문 도메인 원자적 커밋 — `tests/test_active_region_water.py`
- [x] 물·열 3종 소유자 동시 후보 실행·총량 감사·해석해 시간 수렴 — `tests/test_active_region_fields.py`
- [x] 3D 열장 공통 면 전도·에너지 보존·CFL·롤백 — `tests/test_heat_boundary_transport.py`
- [x] 3D 기체종 몰수의 인접 경계 확산과 원자적 보존 — `tests/test_gas_boundary_transport.py`
- [x] 비활성 청크도 경계 물·열·기체 계산을 누락하지 않는 지연 복원 — `tests/test_region_residency.py`
- [x] 강체의 128 m 경계 통과를 서브스텝 시간 구간·출발/도착·ID로 기록, 재시작 보존 — `tests/test_world_region_crossing_events.py`
- [x] 한 서브스텝 다중 청크 통과의 끝점 직선 추정 순차 기록 (실제 궤적/TOI 아님) — `tests/test_world_region_crossing_events.py`
- [x] 논리 월드 열린 경계 이탈·재진입 사건 (외부 물리 없음) — `tests/test_world_region_crossing_events.py`
- [x] 소분할 경계 이동량 감사, 전부 통과 시에만 World·디스크 커밋 — `tests/test_adaptive_region_integrator.py`
- [x] 지표수·토양수·열·O₂/CO₂ 방향별 경계 유량을 World 시간 구간 사건으로 기록·재시작·롤백 — `tests/test_region_flux_journal.py`
- [x] 외부 지정 경계 풍속에 따른 O₂/CO₂ 보존형 양방향 이류 — `tests/test_inter_region_wind.py`
- [ ] 동물 개체의 청크 경계 통과 사건과 소유권 이전
- [ ] 화재·병원체의 청크 경계 전파 사건
- [ ] 실제 궤적 기반 경계 통과 시각 (지금은 끝점 직선 추정)
- [ ] 방문 순서가 다른 두 관찰자·재시작 경로에서 사건·총량 동일
- [ ] 증거 실험: 2청크/4청크 경계 장기 실험, 실패 롤백, 총량 원장

## M · 물질·형상

**M01** · 물질 데이터 모델·단위·출처 — 선행: W01
- [x] 대표 재료 물성 레지스트리와 범위 검증 — `tests/test_materials.py`
- [ ] 기체·액체·광물·암석·금속·목재·토양·생체물질 대표 조성 확충
- [x] 물성 기록 스키마: 단위·상태(reference/approximate/unsourced)·출처·불확실도·온도/압력/수분/방향 적용 범위. 현재 카탈로그 값은 모두 unsourced — `tests/test_material_records.py`
- [x] 조건 지정 조회 `material_property`: 범위 밖은 거부(엄격) 또는 `in_range=False`와 이유로 표시, 수분·방향 근거 없는 값 거부, 단위 크기 검사 — `tests/test_material_records.py`
- [x] 순수 금속 7종(Ag·Cu·Au·Al·Fe·Sn·Pb) × 밀도·열전도·비열·전기전도·영률을 문헌값과 고정 허용치(1/5/3/10/10%)로 비교, 34개 reference 지정, 구리 영률 110→130 GPa 정정 — `tests/test_material_records.py`
- [ ] 나머지 재료(암석·목재·토양·생체물질 등)와 나머지 물성(강도·파괴인성·마찰·방사율·경도 등)의 출처 확보
- [ ] 기존 물리 코드(`get_material`로 공칭값을 직접 쓰는 모듈, 고온 열·화학 경로 포함)를 조건 지정 조회로 전환
- [ ] 증거 실험: 단위·경계·출처 스키마 시험, 문헌값 비교

**M02** · 동적 이종 3D 형상과 표면·체적 공유 — 선행: M01
- [x] 이종 재료 복셀의 질량·질량중심·관성·표면재료 공유 — `tests/test_composite_topology.py`
- [x] 임의 형상 생성(`VoxelSolid.from_shape`: 내부 판정 함수·메쉬 `contains`, 점별 재료)과 절단·마모 후 체적·표면 메쉬 갱신(닫힌 면, 메쉬 체적 = 복셀 체적) — `tests/test_m02_shape_resolution.py`
- [ ] 부착(두 물체 결합)과 메쉬 원형 보존형 표현(지금 임의 형상은 복셀화해서만 다룬다)
- [x] 렌더·충돌·관성·센서·노출면이 같은 revision을 참조하도록 강제(복셀 셀 읽기 전용 + `edit()` 단일 경로, 소비자는 낡은 revision 거부; 변형체 경계는 카메라·음향·관찰자 공유) — `tests/test_m02_shared_revision.py`
- [x] 체적 해상도 변경(`resampled`) 시 총질량 정확 보존·같은 국소 좌표, pitch 감소에 따른 체적·관성 수렴(표면적은 계단면이라 수렴하지 않음, NUMERICS M2-res) — `tests/test_m02_shape_resolution.py`
- [x] 증거 실험: 두 재료 물체 가공, 메쉬/복셀 정합, 해상도 수렴(NUMERICS 7절 M2-res·M2-mesh) — `tests/test_m02_shape_resolution.py`

**M03** · 파편·분진·접합과 보존형 토폴로지 변화 — 선행: M02, K01
- [x] 복셀 분리 파편·잔해의 질량과 선운동량 보존 — `tests/test_composite_topology.py`
- [ ] 파편으로 조성·열상태·관성·접촉 형상까지 이관
- [ ] 마모·분진·부스러기의 명시적 물질 소유자
- [ ] 병합·동적 접합과 기존 외부 참조 안전 갱신
- [ ] 증거 실험: 절단→낙하→재접촉→재저장, 종별 질량·운동량 원장

**M04** · 물질 상태 변화의 형상·물성 전파 — 선행: M03, T02, C03
- [x] 국소 반응에 의한 고체 질량·형상 갱신 — `tests/test_reactive_world.py`
- [ ] 건조·흡수·융해·소결·연소·침식·부식의 물성/체적/형상 갱신
- [ ] 상태 변화 물질이 고체·액체·기체·잔해 저장소 중 하나에만 소유됨
- [ ] 같은 변화가 충돌·열·화학·광학·음향에 동시 반영, 비가역 변화 이력 기록
- [ ] 증거 실험: 상전이·연소·침식 전후 물성/형상/원소/열 교차 감사

## K · 고전역학

**K01** · 강체 6자유도 운동·관성·접촉 — 선행: M02
- [x] 자유낙하·충격량·마찰·비등방 관성 회전 기준 — `tests/test_gyro_spin.py`
- [x] 재료쌍별 접촉 계수를 한 조회(`contact_coefficients`)로 통일: 지면·지형·복셀·구·CCD 6개 경로의 하드코딩(반발 0.12, 마찰 0.6, 마찰 기반 반발식) 제거, 문헌 마찰쌍은 출처 표시 — `tests/test_contact_coefficients.py`
- [x] 같은 암석끼리 마찰(granite·basalt·sandstone·limestone, 틸트 시험 문헌 범위)과 granite–granite 측정 반발계수 0.83±0.06, 쌍마다 출처 기록 — `tests/test_contact_coefficients.py`
- [ ] 나머지 쌍의 반발계수(지금 0.12 unsourced)와 속도 의존, 암석–토양·서로 다른 암석 쌍 마찰
- [x] 경사면(구름·미끄럼·정지)·두 물체 충돌(정면·비스듬·육면체)의 해석해 비교와 dt 수렴: 예측 자세 접촉 검출, 지면 다중 접점 순차 임펄스, 구–구 접촉 순간 되감기 — `tests/test_k01_rigid_benchmarks.py`
- [x] 침투·NaN·비물리 에너지 증가 자동 진단(`last_step_diagnostics`, 유한성 검사, 정지 접촉 가짜 열 제거) — `tests/test_k01_rigid_benchmarks.py`
- [x] 증거 실험: 자유낙하·경사면·회전체·두 물체 충돌 해석/수렴(NUMERICS 7절 K1-*, 원시값 `output/rigid_contact_validation.json`) — `scripts/validate_rigid_contact.py`
- [ ] 복셀 쌍·복셀–구의 다중 접점(지금은 쌍당 대표점 하나; 상자 위 상자 쌓기는 K03에서 검증)

**K02** · 실제 네이티브 역학 엔진의 단일 주 경로 — 선행: K01, M03
- [x] 네이티브 권위 적분기 등록/삭제·상태 동기화 계약 — `tests/test_native_runtime.py`
- [x] Chrono 평지 접촉 정밀도(유한 지면 조각·재구성)와 NSC 반력×dt = 충격량 실험 확인 — `tests/test_k02_chrono_ground.py`
- [x] Chrono SMC 전환: 재료 E·ν·자기 마찰/반발, Hertz 접촉 시간 기반 dt 자동 분할, sleeping 정지 마찰 대체와 충돌 시 깨어남 — `tests/test_k02_chrono_ground.py`
- [x] CPU 기준선과 같은 장면 비교(자유낙하·반발·미끄럼→구름·경사 미끄럼·정지, Chrono 쌓기 장시간)와 비용 기록, 알려진 한계 명시 — `scripts/validate_engine_baseline.py`
- [x] 재료쌍 교차 계수(목재–금속·알루미늄–강철·구리–유리)의 Chrono 반영: 교차 쌍이 있을 때만 접촉 콜백, 두 재료 물체는 닿은 층의 재료 — `tests/test_k02_chrono_pairs.py`
- [ ] Chrono SMC 접촉 강성을 NUMERICS 7 P·D 기준으로 낮춰 하위 스텝 줄이기(정지 관통 ≤ 1 mm, 순간 관통 ≤ 최소 치수 25%·20 ms, 뜬 틈 ≤ 1 mm; 소리·마모는 실제 재료 Hertz 접촉 시간 사용). 완료 조건: 관찰자 장면에서 돌이 구르는 동안 Chrono ≥ 실시간 1×(지금 0.35×), 깨지는 K2 시험은 P 등급으로 옮겨 이유 기록
- [ ] 반발 0.15 미만의 Chrono 반영(SMC 감쇠 한계, C++ 빌드 필요), 작은 파편 크기 하한(M03과 함께), 지역별 Chrono 분리(W02와 함께)
- [x] Chrono 경로 연결부: 빈 장면에서 시작(첫 물체가 생길 때 지면 생성), 오래된 형상 revision 거부(CPU와 같음) — `tests/test_k02_chrono_ground.py`, `tests/test_native_runtime.py`
- [x] Chrono 접촉 기록 계약: 접촉 쌍마다 충격량 벡터·법선 충격량·접근 속도·소산 에너지를 CPU `Contact`와 같은 의미로 내고, 중력 일·외력 일·소산 장부를 채운다(C++ 누적기, 비용 1.11배; 변형체 접촉은 관찰만) — `tests/test_k02_chrono_records.py`
- [x] Chrono 기록으로 접촉 소비 단계(소리·접촉 열·마모·구조 응답)를 코디네이터 기본 모드에서 실행 (완료 조건, 실제 Chrono: ① iron 구 granite 낙하 0.4 s 동안 호출마다 소리 원천 수 = `impulse>0.02 N·s`이고 `|접근 속도|>0.5 m/s`인 기록 수(CPU와 같은 모델) ② 공 열 분율 0.5에서 열 노드가 받은 열 = 0.5×Σ기록 소산, `contact_thermalized_j`와 같음(A, 1e-9 J) ③ 마모 질량 >0(실행 후 장면 수정: granite 상자 0.5 m 낙하는 CPU에서도 0이라 판별력이 없는 시험 배치 오류 → clay 0.02 m 상자(셀 2 mm)를 granite에 30 m/s, 호출 dt 1e-3 s) ④ 무중력, 정적 iron 복셀 보에 구가 부딪힌 0.01 s 창의 구조 응답 하중 합 = 구 운동량 변화/창 시간(A, 1e-9 상대), 힘·모멘트 잔차 <1e-8) — `tests/test_k02_chrono_consumers.py`
- [ ] 접촉 시간이 호출 dt보다 긴 충돌을 사건 하나로 묶기: 지금은 호출마다 기록이 나뉘어 소리가 중복되고(clay 상자 30 m/s, dt 1e-4 s에서 소리 2번) 기록별 `J²/2m` 마모가 사라진다(dt 1e-3 s에서는 CPU와 같은 1.36e-5 kg)
- [ ] Chrono 지형 충돌을 실제 지형면에 맞추기: 0.15 m 삼각형 메시로 바꿔 계단형 상자의 0.12 m 오차를 없앰(K2-terrain ①③④와 ② r=0.1 m 통과) — `tests/test_k02_chrono_terrain.py`. 남은 조건: ② r=1 m — 메시 간격보다 훨씬 큰 물체는 Bullet 내부 모서리 접촉으로 법선이 최대 0.13 기울고 평지에서도 굴러감(1 m 철구 2 s에 1.9 cm)
- [x] Chrono 잡기: CPU `GraspConstraint`(영 길이 스프링-감쇠기, 힘 상한, 끊김, 감쇠 열·해제 에너지 장부)를 `ChLinkTSDA`+힘 함수로 — `tests/test_k02_chrono_grasp.py`
- [x] Chrono 트랜잭션: `transactional_step`·`transactional_advance`·영역 적응 적분기가 기본 Chrono에서 돌고, 후보가 원본 Chrono 엔진을 이어받아 잠듦·접촉 이력이 끊기지 않음 (완료 조건, 실제 Chrono: ① granite 상자를 15° 기울인 중력에서 2 s — `transactional_step(1e-3)` 연쇄와 직접 `step` 연쇄의 위치 차 ≤1e-9 m, 둘 다 끝에 잠듦 ② 실패한 후보(실행 후 수정: NaN 외력은 후보가 생기기 전 스냅숏 검증에서 거부되는 시험 배치 오류 → 후보의 Chrono 스텝 안에서 엔진 실패 주입) 뒤 원본 `to_dict` 비트 동일, 원본이 이어서 스텝 가능 ③ 후보를 버리고 원본을 다시 스텝하면 엔진을 다시 만들어 직접 실행과 위치 차 ≤1 mm(K2-rereg ③ 기준)) — 통과(① 차 0.0, 둘 다 잠듦 ③ 0.17 mm) `tests/test_k02_chrono_transactions.py`
- [x] Chrono 식물 충돌체: 성장·질량 변화·소멸이 Chrono에서 돌고, 질량만 바뀌는 정적 몸체 편집은 엔진을 다시 만들지 않음 (완료 조건, 실제 Chrono, CPU 시험과 같은 지형 위 나무 장면: ① `sim.step(5.)` 10번 뒤 식물 몸체 질량 = 탄소/건조 탄소 비율(1e-12 상대), 전체 탄소 변화 ≤1e-11 kg ② 형상(셀 배열 크기)이 그대로인 스텝에서는 `rebuild_count`가 늘지 않음) — 통과(질량 오차 0, 탄소 3.6e-15 kg, 50 s 동안 revision 10회·재구성 0회) `tests/test_k02_chrono_plants.py`
- [x] Chrono 물리 동물: 힘으로 걷는 구 대리 몸·대사·충돌 피해가 Chrono에서 돈다 (완료 조건, 실제 Chrono, CPU 시험과 같은 지형 위 사슴: ① 5 m 앞 목표, `sim.step(0.02)` 500번 뒤 목표와 거리 ≤1 m(D: 제어기는 0.12 m에서 멈추고 관성으로 넘어간다; CPU 기준선 0.65 m), 동물 위치 = 몸체 위치, 견인 일 >0 ② 5 kg iron 구를 몸통에 30 m/s로 던지면 실제 접촉 기록으로 혈액 감소·health<1(1 kg·20 m/s는 CPU에서도 피해가 없어 판별력이 없다)) — 통과(목표와 0.41 m; 피해 CPU와 같은 혈액 감소 0.099 kg) `tests/test_k02_chrono_animals.py`
- [x] Chrono 토사·눈 지형: 높이가 바뀌는 지형을 Chrono 지면 메시가 따라감. 높이 변화가 1 mm를 넘을 때만 지면만 바꾸고(물체 엔진은 그대로) 물체를 깨움 (완료 조건, 실제 Chrono, 기본 지형 위 눈층 격자에 iron 구 r=0.1 m: ① 눈을 0.5 s 동안 고르게 5 cm 쌓으면 매 호출 `|z − (지형 높이 + r)|` ≤ 2 mm(메시) + 1 mm(갱신 문턱) + 그 호출 기록의 겹침 깊이 ② 눈이 그대로인 100 호출 동안 지면 교체 0회 ③ 눈이 쌓이는 동안 `rebuild_count` 불변) — 통과(① 겹침을 뺀 최대 차 0.98 mm, 지면 교체 48회 ③ 재구성 0회). 처음 실행에서 깨운 공이 곧바로 다시 잠들고(Chrono가 잠듦 시작 시각을 유지) 새 지면이 충돌 시스템에 묶이지 않아(`BindItem`) 고침 `tests/test_k02_chrono_dynamic_terrain.py`
- [x] World 기본 역학을 Chrono로 전환하고 CPU 솔버는 기준선으로 동결: `World(mechanics=None)`은 `SYSTEMA_MECHANICS`(기본 `chrono`), Chrono 없으면 오류, 스냅숏은 엔진을 기록. 기본 Chrono에서 전체 pytest 1177 통과(xfail 2: K2-terrain 큰 물체 내부 모서리)·`run_validation.py --profile full` 96 통과, CPU에서도 1177 통과. CPU 기준선 시험(정확 재현·하위 스텝 기록·CCD·CPU 변형체·1e-9 불변성)은 CPU를 명시했고 기준은 바꾸지 않음(그리퍼 시나리오만 20→30 스텝: 두 엔진 모두 0.2 s가 되튐이 0을 지나는 시점) — `tests/test_k02_default_engine.py`
- [x] 형상 절단·삭제·복원 시 Chrono 충돌 형상 재등록을 물리 결과로 확인(구멍으로 떨어짐, 지운 판 통과, 복원 이어 실행 3.7e-10 m) — `tests/test_k02_chrono_reregister.py`
- [x] 실제 엔진의 관절(거리 스프링 한 주기)·외력(미는 상자)·장시간(54개 쌓기 5 s) 안정성과 CPU 기준선 비교 — `scripts/validate_engine_baseline.py`
- [x] 증거 실험: 실제 Linux(로컬 x86_64 conda, pychrono 10.0.0) 네이티브 충돌·관절·재등록·재시작(NUMERICS K2-smc·K2-cpu·K2-rereg, 원시값 `output/engine_baseline_validation.json`) — `tests/test_k02_chrono_reregister.py`. Docker `chrono` 타깃 재실행은 아직

**K03** · 고속·다점 접촉 및 조립 안정성 — 선행: K02
- [x] 제한된 구형 연속충돌 탐지 — `tests/test_ballistic_ccd.py`
- [ ] 임의 볼록/비볼록 형상 CCD와 다중 접점
- [x] 강체–FEM 변형체 자동 접촉(F2, Chrono FEA): 비관통·변형·에너지 비증가, CPU 경로와 같은 진동, 재시작 1.5e-9 m — `tests/test_k03_chrono_fea.py`
- [ ] 강체–FEA 접촉의 마찰·반발·회전 결산 검증(반발이 0.377로 쌍 값과 다름, 보정 필요)
- [ ] 쌓기·쐐기 장시간 안정성, 관통 깊이·계산비용 계측
- [ ] 증거 실험: 낙하·적층·쐐기·고속 충돌·수렴/관통 깊이 벤치마크

**K04** · 관절·구속·액추에이터 일과 충격 에너지 — 선행: K03, I01
- [x] 두 강체 스프링 그리퍼·외력 일·감쇠 에너지 계측 — `tests/test_grasp_energy.py`
- [ ] 범용 힌지/거리/고정 구속과 힘/토크 모터
- [ ] 액추에이터 공급 에너지·힘 한도
- [ ] 구속 해제·실패 시 잔여 에너지 정산 (`grasp_unresolved_release_energy_j` 포함)
- [ ] 증거 실험: 구속 에너지·선/각운동량·모터 일·해제 직후 상태

## S · 재료역학

**S01** · 3D 변형·응력·구성 모델 — 선행: M01, K01
- [x] 소변형 선형 사면체 FEM 응력·변형 — `tests/test_fem.py`
- [x] 정적 FEM·손상 강성의 고정점 반력, 편심 하중 합력·모멘트 평형, 비유한 하중 거부 — `tests/test_fem_reactions.py`
- [x] 3D 순수 굽힘·축방향 패치 해석해 비교 (0.05 m 17.65% 실패 보존, 0.025 m 5.17%) — `scripts/validate_structural.py`, `tests/test_fem.py`
- [x] CPU 접촉 충격량의 FEM 표면 보존 분배, 등가 정적 응력·지지 반력, stale revision 거부 — `tests/test_contact_structure.py`, `tests/test_fem_surface_loads.py`, `tests/test_contact_impulse_vectors.py`
- [x] 동적 Tet FEM: 노드 질량·속도·탄성에너지, 고유모드 시간수렴, 스냅샷 — `tests/test_dynamic_fem.py`, `scripts/validate_dynamic_fem.py`
- [x] F1a: World 배타 변형체 소유·시계·저장/복원, native 거부, 강체 실패 시 복구 — `tests/test_world_deformable_owners.py`, `scripts/validate_world_deformable.py`
- [x] F1b: 외부 공급 강체–FEM 짝 임펄스의 선·각운동량 보존과 원자적 거부 — `tests/test_world_deformable_owners.py`
- [x] F3(일부): 변형 표면 barycentric 임펄스와 geometry revision 토큰 — `tests/test_f3_deformed_surface_revision.py`
- [x] F3 잔여: 노드 변위·속도 읽기 전용(변경은 `set_initial_state`·`step`·임펄스·World 후보 확정·스냅샷만), 위치가 바뀔 때만 증가하는 revision(스냅샷 v2), revision별 불변 표면 캐시를 짝 임펄스 접촉점·카메라·신체 센서가 공유, 롤백 시 유지 — `tests/test_f3_deformed_surface_revision.py`
- [ ] 취성·탄소성·직교이방성·수분 의존 구성 법칙
- [ ] 대변형 대응 (지금은 변형률 ≤ 0.08 선형)
- [ ] 문헌/실측 곡선 대조와 격자·시간 수렴 보고
- [ ] 증거 실험: 인장·굽힘·압축·전단·이방성, 단위·에너지 검사

**S02** · 하중에서 시작되는 인과적 손상·균열 — 선행: S01, K03
- [x] FEM 요소 손상의 비가역성·질량 감소 — `tests/test_fracture_fem_advanced.py`
- [ ] F4: 접촉/구속 하중 → 응력장 → 강도·파괴인성 기반 손상 누적
- [ ] 하중 미달·임계·초과 시나리오에서 균열 시작·진전·분리가 계산된 하중에 의존
- [ ] 해상도 의존 파괴에너지 검사
- [ ] 증거 실험: 노치·충격 시편 하중 민감도·파괴에너지

**S03** · 동적 절단·균열 후 재메시와 상태 이전 — 선행: S02, M03, K02
- [x] 복셀 절단 후 연결 성분 분리·기계 상태 갱신 — `tests/test_composite_topology.py`
- [ ] 균열 결과의 체적/표면/충돌 형상 재구성(재메시)
- [ ] 파편별 응력·속도·조성·열·표면 상태의 무중복 분배와 원자적 생성/삭제
- [ ] 파편의 네이티브 엔진 재등록
- [ ] 증거 실험: 절단·분리·회전 파편 연속 운동, 솔버 상태 감사

**S04** · 자유 물체 가공·접합·건축의 물리적 결과 — 선행: S03, K04
- [x] 재료 복셀 마모와 도구 가공 시연 — `tests/test_tool_work_prototype.py`
- [ ] 도구의 힘·접촉/마찰·재료 구조가 가공 결과를 결정
- [ ] 접합·쌓기·형상 맞춤을 특정 물체 종류에 한정하지 않고 지원
- [ ] 작업 에너지와 물질·열·운동량 변화 저장
- [ ] 증거 실험: EXP01/02/04/10 시나리오, 구조 지지/파손 수렴

## F · 유체·수문

**F01** · 유한 체적 3D 유동·자유수면·경계 — 선행: W02
- [x] 폐쇄 3D MAC 유동·압력 투영 — `tests/test_advanced_fields.py`
- [ ] 자유수면 또는 다상 인터페이스
- [ ] 이동 경계·유입/유출 경계를 질량·운동량 원장에 포함
- [ ] 격자·시간 세분화 수렴
- [ ] 국소 3D 수역 ↔ 광역 수문 근사의 유량 연결
- [ ] 증거 실험: 정수압·댐 붕괴·채널·탱크 유동, 수량/수렴

**F02** · 양방향 유체–강체/지형 상호작용 — 선행: F01, K02
- [x] 국소 고체 침수 부력과 유체 상태 참조 — `tests/test_fluid_em.py`
- [ ] 같은 타임스텝에서 수압·저항·부력 ↔ 물체 이동에 의한 유체 변위
- [ ] 유체–물체 운동량·에너지 교환 추적
- [ ] 변형 지형·침수 객체·이동 물체 경계 갱신 (부피 중복·유실 없음)
- [ ] 증거 실험: 부유체·낙하체·이동 장애물, 유량/힘 상호 검증

**F03** · 지표수·침투·토양수·지하수 보존 순환 — 선행: F01, T02, W04
- [x] 대기·지표·토양수 보존형 순환과 확산 — `tests/test_water_cycle.py`
- [x] 토양수 포화도 경계 이동, 지표수 수면/지형 중력 경계 이동 — `tests/test_soil_boundary_transport.py`, `tests/test_surface_boundary_transport.py`
- [x] 지표수 경계 CFL과 중력 위치에너지 비증가 검사 — `tests/test_surface_boundary_transport.py`
- [x] 표면·토양 경계 수송의 통합 보존과 원자적 실패 복원 — `tests/test_active_region_water.py`
- [x] 수면 내부 유량·공극 제한 침투·토양 수평 확산과 경계 수송 분할 — `tests/test_local_region_fields.py`
- [x] 토양수 경계 안정성 한계 자동 세분화와 2셀 해석해·물 수지 수렴 — `scripts/validate_adaptive_boundary.py`
- [ ] 지하수 수두 기반(Darcy–Richards) 유동
- [ ] 동결·융해를 토양수 저장에 연결
- [ ] 토양층·지형 고도 변화 시 유량·소유권 재계산
- [ ] 투수계수 등 문헌 교정
- [ ] 증거 실험: 강우–침투–증발·침식·수두 차이 폐쇄 물 수지

**F04** · 기체·용질·토사와 3D 수송 연동 — 선행: F01, C01, W04
- [x] 기체종 유한체적 이류/확산과 반응 생성물 방출 — `tests/test_gas_transport.py`
- [x] 청크 사이 3D 기체 종별/원소별 보존 경계 확산, CFL·시간 수렴 — `tests/test_gas_boundary_transport.py`
- [x] 청크 내부 3D 기체 확산의 시간 세분화 수렴 — `tests/test_local_region_fields.py`
- [x] 같은 3D MAC 유속의 기체·감열 이류 부분 결합 — `tests/test_local_gas_heat_advection.py`
- [x] Boussinesq 범위 온도장 → MAC 부력/압력 투영 → 기체 이류, 유속장 영속화 — `tests/test_thermal_buoyancy_world.py`
- [x] 청크 경계 지정 바람의 O₂·CO₂ 순이동·CFL·해석해 수렴 — `tests/test_inter_region_wind.py`
- [x] 청크 경계 지정 바람의 감열 혼합, 에너지 보존·롤백·재시작 — `tests/test_wind_heat_exchange.py`
- [ ] 용질·부유토사의 이류·확산·침강·퇴적
- [ ] 반응·열 소스와 이동 경계·청크 경계 입출량 동기화
- [ ] 밀도·점성·압력 쌍방 효과의 적용 범위·오차 명시
- [ ] 증거 실험: 염료·CO₂·부유토사 수송/퇴적, 양수성·경계 보존

## T · 열역학

**T01** · 3D 열전도·대류·복사 — 선행: M01, W02
- [x] 유한 체적 3D 열전도와 물체 열교환 — `tests/test_advanced_fields.py`
- [x] 인접 지역 3D 열장 셀 간 이종 물질 전도·에너지 보존 — `tests/test_heat_boundary_transport.py`
- [x] 청크 내부 3D 전도의 해석해·시간 수렴 — `tests/test_local_region_fields.py`
- [x] 3D 열장 표면 패치 간 Stefan–Boltzmann 복사 쌍방 거래 (시야계수 수동 입력) — `tests/test_radiative_heat.py`
- [x] MAC 기체 유속 감열 이류·분할 전도, 휴면/디스크 재시작 동등성 — `tests/test_local_gas_heat_advection.py`
- [ ] 다양한 재료 열물성(출처 포함)
- [ ] 복사 시야계수·가림 자동 계산
- [ ] 이동 경계·다른 해상도 사이 열유속 유일 적용
- [ ] 증거 실험: 1D/3D 전도 해석해·복사 평형·열 유량 수렴

**T02** · 엔탈피 기반 상변화와 수분·열 상태 — 선행: T01, M02
- [x] 물 엔탈피·빙설 융해 잠열 저장소 — `tests/test_snow_thermal.py`
- [x] 지표수 ↔ 3D H₂O 기체 증발·응축의 몰수·감열/잠열 합산 보존 — `tests/test_surface_vapor_phase.py`
- [ ] 얼음↔물↔수증기를 하나의 엔탈피 상태로 통합
- [ ] 점토·목재 수분 등 대표 재료의 상·수분 전이
- [ ] 상변화 체적·밀도 변화를 형상 소유자로 전달
- [ ] 증거 실험: 상변화 평탄부·열량 곡선·완전/부분 상전이 폐쇄

**T03** · 기계적 소산·일과 열의 물리적 연결 — 선행: K04, T01
- [x] 충돌 소산·그리퍼 감쇠·외부 모터 일 측정 — `tests/test_contact_energy.py`
- [x] CPU 충돌 운동에너지 손실의 분율별 ThermalNode 전환, 잔여는 미해결로 유지 — `tests/test_contact_heat_transfer.py`
- [x] 충돌 접점 좌표를 3D 열장 셀에 정합해 해당 셀에만 열 이전 — `tests/test_contact_heat_grid.py`
- [x] 그리퍼 감쇠열의 ThermalNode 이전, 탄성/해제 에너지 분리 — `tests/test_grasp_damping_heat.py`
- [x] 수문 경계 이동의 위치에너지 손실을 미해결 소산으로 진단 — `tests/test_surface_boundary_transport.py`
- [ ] FEM 변형·소성·파괴·소리로의 에너지 이전
- [ ] 지반 열 저장소와 마찰 발열 모델
- [ ] 증거 실험: 낙하+마찰+가열, 작용력 일–탄성–열 예산

**T04** · 전체 폐쇄계 총에너지·열 경계 감사 — 선행: T03, C03, I01
- [x] 제한된 열·화학 저장소 에너지 보존 — `tests/test_thermochemical_energy.py`
- [x] 증발·응축의 지표수·기체·열 소유자 동시 폐쇄 예산 — `tests/test_surface_vapor_phase.py`
- [ ] 운동·위치·탄성·감열·잠열·화학·전기·유체 에너지 단일 장부
- [ ] 경계·청크·객체 생성·소멸 거래 기록과 중복 집계 방지
- [ ] 증거 실험: 다중물리 전후 에너지·질량 원장, 잔차·해상도 수렴 보고서

## C · 화학

**C01** · 원소·종별 반응 및 속도 계산 — 선행: M01
- [x] 원소 균형 반응과 제한된 반응속도 — `tests/test_thermal_chem.py`
- [ ] 문헌 반응기구·속도 상수와 출처
- [ ] 압력·농도 의존성
- [ ] Cantera 등 독립 기준과 비교
- [ ] 증거 실험: 혼합·밀폐 반응기·속도/원소 원장 해석 비교

**C02** · 연소·열분해·산화의 공간 표면 반응 — 선행: C01, T01, F04
- [x] 3D 셀 산소에 제한된 국소 연소 — `tests/test_reactive_spatial_coupling.py`
- [ ] 노출면 기준 연료/산소/수분/온도 표면 반응
- [ ] 열분해와 반응 전선 전파
- [ ] 불꽃·연기 시각 효과와 실제 반응 분리, 무한 연소 거부
- [ ] 증거 실험: 목재 산화·산소 고갈·점화/소화·연기 이동

**C03** · 반응열·기체수송·물질 소유권 통합 — 선행: C02, T02, F04
- [x] 산소 소비·생성물·열 교환의 제한된 연동 — `tests/test_reactive_spatial_coupling.py`
- [ ] 형성 엔탈피 기준과 감열/잠열 무중복 계산
- [ ] 압력일·기체 밀도/압력 효과 범위 명시
- [ ] 물체 소멸·상변화·분진 생성 후 원소·엔탈피 누락 없음
- [ ] 증거 실험: 닫힌 열화학/이류/방출/연소 누적 장부

**C04** · 화학 결과의 형상·재료·환경 자동 전파 — 선행: C03, M04
- [x] 반응 소멸 시 물질/기체 소유권 분리 일부 — `tests/test_retired_gas_release.py`
- [ ] 소결·산화·용해·탄화·침식 후 조성·물성·형상·충돌을 한 트랜잭션으로 갱신
- [ ] 변화된 재료의 재반응·재가공·재접촉
- [ ] RGB·음향·강도·열전달 연결과 스냅샷 보존
- [ ] 증거 실험: 소결·숯 생성·용해/부식·재가공 연쇄

## O · 광학

**O01** · 실제 물리 형상에서 광선과 가시성 계산 — 선행: M02, W01
- [x] 지형·점유 복셀의 광선 시야 판정 — `tests/test_voxel_dda.py`
- [ ] 움직이는 객체·변형체의 최신 표면과 같은 스텝에서 교차
- [ ] 삼각망 교차·투영 기하 정확도
- [ ] 증거 실험: 레이/삼각망·투영·가시성·동기화 기준 영상, 정답 정보 비삽입

**O02** · 재료별 반사·투과·그림자 — 선행: O01, M01
- [x] 복셀 재료색·가시성·식물 그림자 — `tests/test_plant_shadow.py`
- [ ] 반사·굴절·투과·흡수/거칠기 모델
- [ ] 온도·수분·탄화·형상 변화를 외관에 반영
- [ ] 증거 실험: Fresnel/굴절·그림자·재질 변화 기준 렌더

**O03** · 태양·자연광의 시공간 일관성 — 선행: W03, O02, G01
- [x] 태양광–그림자–식물 흡광 국소 연결 — `tests/test_plant_shadow.py`
- [ ] 위치·계절·대기 감쇠 기반 태양 방향/세기
- [ ] 야간과 하늘광
- [ ] 증거 실험: 일중/계절 일조량, 식물 차광·시각 동기화, 재시작 동일 조도

**O04** · 신체 탑재 RGB/거리 시각 센서 계약 — 선행: O03, I02
- [x] 에이전트 시야의 특권 정보 차단과 RGB 관측 — `tests/test_agent_boundary.py`
- [ ] 센서 위치·자세·화각·노출·해상도를 신체 포트에 연결
- [ ] 거리(Depth) 센서
- [ ] 저장·시간 정렬·가려짐 재현과 비정상 입력 거부
- [ ] 증거 실험: 자세 변화·차폐·RGB/Depth 일치·권한 누출

## A · 음향

**A01** · 물체·충돌·생명체의 물리 음원 — 선행: K01, W03
- [x] 충격 등 물리 사건 기반 음원 — `tests/test_acoustic_sources.py`
- [ ] 마찰·물/바람·발성 포트 음원
- [ ] 물체 진동 기반 주파수 스펙트럼
- [ ] 외력→음향 에너지 분배의 모델 범위 공개
- [ ] 증거 실험: 충돌/마찰/발성 음원 강도·타임스탬프

**A02** · 매질 속 전파 지연·감쇠·차폐 — 선행: A01, M02
- [x] 유한 전파 지연과 지형·물체 차폐 — `tests/test_voxel_acoustics.py`
- [ ] 온도·매질 의존 음속
- [ ] 재질별 흡수·투과
- [ ] 이동 장애물·지형·수면을 같은 기하로 반영
- [ ] 증거 실험: 음속·도달시간·음압·장애물 위치 비교

**A03** · 필요 영역의 파동·반사·회절·공명 — 선행: A02
- [x] 소형 3D 반사 벽면 음향 파동 — `tests/test_acoustic_wave.py`
- [ ] 회절·공명과 대형 공간 근사 모델, 고/저충실 전환 일관성
- [ ] 유효 주파수 범위·오차·계산비용 명시
- [ ] 증거 실험: 상자 공명·장애물 회절·거리/주파수별 응답

**A04** · 청각 센서와 발성 물리 인터페이스 — 선행: A03, I02
- [x] 외부 프로세스 사운드·청각 계약 — `tests/test_agent_boundary.py`
- [ ] 귀/마이크 위치·방향·대역폭·시간창 정의
- [ ] System B 발성 출력을 경계조건으로 받아 전파
- [ ] 저장·복원·시계 변경 동기화, 음원 정답 비누출
- [ ] 증거 실험: 두 개체 발성·차폐·거리 이동·센서 권한

## E · 전자기

**E01** · 전하·정전기장·유전물질 — 선행: M01
- [x] 3D 정전기 Poisson과 기본 쿨롱 힘 — `tests/test_advanced_fields.py`
- [ ] 다재질 유전체 경계
- [ ] 전하 재배치와 힘·에너지
- [ ] 증거 실험: 쿨롱·Poisson·평행판·경계 전위 해석해, 격자 수렴

**E02** · 도체·접촉 회로의 연결과 해제 — 선행: E01, M02
- [x] 집중 정저항 회로·줄열 — `tests/test_fluid_em.py`
- [ ] 물체 접촉·도체 재질로 회로 그래프 자동 구성
- [ ] 분리·절단·습윤·접촉 변화 시 회로·전력 장부 갱신
- [ ] 증거 실험: 전선 만들기·절단·접촉 스위칭, KCL/KVL·비음수 손실

**E03** · 자기장·유도·시간 의존 전자기 — 선행: E01, E02
- [x] 주기 경계 진공 Maxwell 3D — `tests/test_maxwell.py`
- [ ] 도체·유전체·흡수 경계
- [ ] 정자기와 유도(Faraday)
- [ ] 증거 실험: 자석·코일 이동 유도, 파동·에너지 기준

**E04** · 전자기–역학·열·물질의 결합 — 선행: E03, T04, K04
- [x] 회로 전력 → 열 노드 기본 연계 — `tests/test_fluid_em.py`
- [ ] 전기력·자기력을 물체 운동에 반영
- [ ] 도체 이동·절단 시 회로·열·힘 동시 갱신
- [ ] 증거 실험: 모터/저항열·전하 이동·전선 절단, 전기/열/기계 에너지 예산

## G · 기후·생태

**G01** · 지역 기후·물순환과 자연 사건 — 선행: W04, F03, T01
- [x] 강수·증발·증산의 유한 수분 장부 — `tests/test_water_cycle.py`
- [ ] 태양/계절 기반 온도·습도·바람 (3D 또는 범위를 문서화한 근사)
- [ ] 눈·홍수·산불 사건을 물질/에너지 장부에 연결
- [ ] 청크 간 기상 유입·전파
- [ ] 기준 기후 자료 비교와 장기 안정성
- [ ] 증거 실험: 계절/강수/눈/홍수/산불, 청크 수지 재현

**G02** · 개체별 3D 식물 구조·성장·대사 — 선행: G01, O03, M02
- [x] 개별 식물 탄소 소유량과 충돌 복셀 연동 — `tests/test_plant_colliders.py`
- [ ] 씨앗 → 뿌리·줄기·잎 3D 성장
- [ ] 광합성·호흡·수분흡수·사망·부패를 실제 자원 재고에 연결
- [ ] 자란 부분의 질량·충돌·차광 일치
- [ ] 증거 실험: 씨앗→성체/가뭄/그늘/사망, 탄소·물·양분 수지

**G03** · 동물의 물리적 신체·이동·생리·규칙행동 — 선행: K04, G02
- [x] 동물의 힘 기반 이동·상해·스냅샷 — `tests/test_animal_physics.py`
- [ ] 다관절 몸체·보행·균형
- [ ] 유한 에너지·먹이·상해·피로 생리
- [ ] Utility/Behavior Tree 행동을 물리·생리 상태에 연결
- [ ] 섭식·배설·사망·분해의 재고 연결
- [ ] 증거 실험: 걷기·먹이 경쟁·상해·회복·대사

**G04** · 먹이망·미생물·질병·개체군 장기 순환 — 선행: G03, W04
- [x] 규칙 기반 섭식/먹이 상호작용 — `tests/test_grazing_chain.py`
- [ ] 생산자·초식·포식·분해자·병원체 먹이망
- [ ] 병원체의 숙주/환경 소유권
- [ ] 청크 이동·번식/사망·계절 반응
- [ ] 증거 실험: 10년 이상 재생, 기근·전염·포식·토양 영양 순환

## I · 통합·검증

**I01** · 단일 월드 상태·다중솔버 원자적 결합 — 선행: W03, M01
- [x] 다중솔버 CPU 후보 실행·부분 보존량 확인·실패 원본 유지 — `tests/test_transaction_batch.py`
- [x] 지표수·토양수 경계의 단일 후보 검증 후 동시 커밋 — `tests/test_active_region_water.py`
- [x] 지표수·토양수·열장·기체종 전체 원자적 커밋/롤백 — `tests/test_active_region_fields.py`
- [x] World.time·강체·활성 물·열 필드의 동일 스냅샷 원자적 실행 — `tests/test_active_region_runtime.py`
- [x] 내부/경계 수송·강체·휴면 아카이브의 실패 후 원본 유지 — `tests/test_local_region_fields.py`, `tests/test_region_residency.py`
- [ ] 일반 `World.step`의 임의 솔버 실패 자동 롤백 (지금은 transactional 경로만)
- [ ] 네이티브 솔버 포함 전역 원자적 커밋/롤백
- [ ] 서로 다른 시간스텝 사이 커플링 수렴·오차 측정
- [ ] 증거 실험: 다중솔버 강결합/롤백·중복 소유 거부·해상도/시간 수렴

**I02** · System B 인간 신체 / System C 인간 지능 경계 — 선행: W03
- [x] 별도 프로세스 감각/행동 JSON 계약과 월드 정답 격리 — `tests/test_agent_boundary.py`
- [ ] 힘·온도·소리 등 다종 감각·동작 계약의 버전 관리
- [ ] 비정상·악성 입력 격리 (OS/컨테이너 샌드박스 경로 포함)
- [ ] 시간 동기화
- [ ] 증거 실험: 별도 프로세스 감각/행동·권한·시간 동기화

**I03** · 관찰자 UI·실험 조작·저장·리플레이 — 선행: W03, I02
- [x] 로컬 WebGL 관찰자·물리 형상·시간 조작·스냅샷 — `tests/test_observer_scene3d.py`
- [x] 3D 관찰 지형·시각 프록시 산/강/숲/동굴, 물리 탐험 캐릭터·시점 전환·WASD/E/Space 입력 — `tests/test_explorer_observer.py`
- [x] 재생 중 힘 적용 시 강제 일시정지 제거, 60 Hz 렌더·정적 메시 캐시·replay 컴팩션 — `scripts/smoke_observer_interaction.js`, `tests/test_explorer_observer.py`
- [x] 터치 이동·상호작용 모의 실행, 넓은 지형 동적 패킷 크기 비교 — `scripts/smoke_observer_interaction.js`, `scripts/validate_observer_interface.py`
- [x] 포커스 상실·탭 숨김·시점 전환 시 이동 입력 해제 (Node 가상 DOM) — `scripts/smoke_observer_interaction.js`
- [ ] 실제 브라우저 E2E (지금은 Node 가상 DOM)
- [ ] 환경 조건·객체 배치·실험 로그의 UI 제어
- [ ] 실험 조건·시드·버전·액션 저장 후 다시 열어 반복·비교
- [ ] 시각 프록시(산/강/숲/동굴)를 실제 물리로 대체하거나 프록시 표시 유지
- [ ] 증거 실험: 브라우저 E2E, 저장/복원/리플레이, 프록시/관찰자 격리

**I04** · 과학적 검증·완료 판정·성능/재현성 — 선행: I01, I03
- [x] pytest·수치 검증·검증 ZIP·SA-1.0 구조 무결성 검사 — `tests/test_final_acceptance_contract.py`
- [ ] 게이트별 벤치마크·허용오차를 사전 고정하는 기준 문서
- [ ] CPU/네이티브 성능·메모리 게이트
- [ ] 실측/문헌 기준 데이터와 엔진 실제 실행 구분 기록
- [ ] 증거: 48개 승인 증빙과 EXP01~EXP10 통과

---

## 통합 실험 (EXP01~EXP10)

각 실험은 해당 게이트들이 진척된 뒤 한 세계에서 원인 → 물리 변화 → 재료·센서·보존량·재현성까지 연결되어야 한다.

**EXP01** · 석기 제작 — 연관: K03 S02 S03 S04 M03 T03
- [ ] 돌에 실제 하중·접촉 → 균열·파편·날카로운 새 표면 (지금은 복셀 파편 분리만)
- [ ] 새 표면을 다시 물리 접촉에 사용해 절단 성능 측정
- [ ] 파편 질량·충격량·작업에너지 원장, 동일 입력 재생, 반례·오차·한계 보고

**EXP02** · 목재 가공 — 연관: M01 S01 S03 S04
- [ ] 방향성 목재에 도구 힘 → 결 방향에 따른 절단·단면·마찰 차이 (지금은 복셀 마모 장부만)
- [ ] 생성된 목재 부품의 재사용
- [ ] 재료 방향·파편/분진 질량·가공 일, 재생, 반례·오차·한계 보고

**EXP03** · 불 피우기와 재료 변화 — 연관: T01 T02 C02 C03 C04 F04
- [ ] 물리적 열원·연료·산소·수분으로 발화·전파·소화 (지금은 유한 산소 반응 모델만)
- [ ] 연기·열·잔재·목재 상태 변화가 세계에 남음
- [ ] 원소·총열·열전달·산소/연료 재고, 재생, 반례·오차·한계 보고

**EXP04** · 건축·조립 — 연관: K02 K03 S04 M03
- [ ] 잘라낸 물체를 지지·접합·쌓기 (지금은 관절·그리퍼 기본 기능만)
- [ ] 외력에 따른 하중·변형·붕괴
- [ ] 구속/접촉 안정성·하중–변위·파손, 재생, 반례·오차·한계 보고

**EXP05** · 점토 그릇·물 담기 — 연관: M04 S04 T02 C04 F02
- [ ] 점토 가공·성형·건조·소결 (지금은 건조·소결 참고 모델만)
- [ ] 물 담기와 누수가 재료·형상에서 결정
- [ ] 건조/소결 열수지·형상/체적·누출량, 재생, 반례·오차·한계 보고

**EXP06** · 재배·농업 — 연관: G01 G02 G04 F03 O03
- [ ] 씨앗 심기·물 공급·빛/영양 흡수·성장 (지금은 물·탄소·식물 일부 연결)
- [ ] 수확·부패를 유한 자원으로
- [ ] 씨앗→성체 탄소·물·영양 장부·수확량, 재생, 반례·오차·한계 보고

**EXP07** · 수렵·도축과 자원 소비 — 연관: G03 S01 K03 G04
- [ ] System B 또는 표준 물리 액추에이터로 동물에 실제 접촉/하중 (지금은 이동·충격 손상 참고)
- [ ] 생체 손상·사체/조직 자원 소유권 갱신
- [ ] 접촉 원인·손상·물질/에너지 이전, 재생, 반례·오차·한계 보고

**EXP08** · 동물 탑승·운반 — 연관: G03 K04 K03
- [ ] 동물 등에 액추에이터 하중 (지금은 규칙 기반 탑승 허용만)
- [ ] 보행·균형·관절/접촉/피로가 수송 결과를 결정
- [ ] 운반 하중/속도·미끄럼·대사 에너지, 재생, 반례·오차·한계 보고

**EXP09** · 생명체 사이의 소리 — 연관: A01 A02 A04 I02
- [ ] 두 신체 포트의 실제 발성·수음 (지금은 계약과 유한 지연만)
- [ ] 거리·장애물·매질에 따른 음압·지연 변화
- [ ] 전파시간/음압·차폐·센서 권한, 재생, 반례·오차·한계 보고

**EXP10** · 문양 조각과 영구 형상 — 연관: M02 M03 S04 O01
- [ ] 돌/목재 접촉·마모로 깊이 있는 문양 (지금은 1 mm급 국소 마모만)
- [ ] 3D 형상·질량/재료·시야·충돌에 영구 반영
- [ ] 체적 제거·형상/시야·저장복원, 재생, 반례·오차·한계 보고
