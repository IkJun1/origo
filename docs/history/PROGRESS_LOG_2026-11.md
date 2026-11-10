# 진행표에서 분리한 과거 진행 기록 (2026-11-08 ~ 11-10)

> 동결 자료. 새 내용을 추가하지 않는다. 현재 상태는 `docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md`를 본다.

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
