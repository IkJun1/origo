# System A 기능별 구현/검증 현황 (2026-11-07)

이 문서는 기능 명세를 축소하지 않고, **실제 동작 범위와 합의한 최종 목표 사이의 차이**를 드러냅니다.

| 범주 | 현재 실행되는 구현 | 검증 | 여전히 필요한 구현 |
|---|---|---|---|
| 고전역학 | Z-up 강체 구/평면 접촉, 충격량·마찰·회전·거리 관절, sweep-and-prune | 자유낙하 수렴, 운동량, 정지 접촉, 관절 | 범용 메시 접촉, CCD, 무한한 형태 조작, 관절 모터·안정적 다중접촉, 전체 동역학 엔진 교체 |
| 고체·재료역학 | 3D 4절점 사면체 선형 FEM 응력/변위/에너지, 3D 복셀 물성별 에너지 제한 마모·평면 분리, 1mm 국소 표면 마모 | FEM 강성 대칭/체적/하중, 파편 질량 장부, 표면 깊이 저장 | 이방성 목재·탄소성·대변형, 자동 균열 전파/연결, 실제 충돌에서 정밀 FEM 응력 전달, 동적 재메시/마찰 접촉 |
| 유체역학 | 보존형 2D 중력 표면수 라우팅, 강체 구의 부력 계산 및 결합 | 폐쇄 격자 물 부피 보존, 양수성, 구형 부력 | 3D CFD, 점성/난류, 강체·유체 완전 연성, 수중 유동, 청크 경계 유량 처리 |
| 열역학/열전달 | 정확한 2-물체 집중 전도, 외기 대류·복사, 물 엔탈피 기반 얼음-물 상변화 | 전도 에너지 보존, 잠열 평탄부 | 3D 온도장/FEM, 이동 경계/상변화, 장-강체 열·유체 연성, 단위와 열 수지 엄격 평가 |
| 화학 | 원소 수 균형 검증된 유한 반응망, 반응속도·열량·몰수 갱신 | C/H/O 원소 보존과 질량 오차 | Cantera 고충실 반응 기구 실행, 기체 수송, 일반적인 광물·화학 반응, 반응 후 고체 형상 자동 갱신 |
| 광학 | 3D 구·지면 RGB 핀홀 레이캐스트, 램버트 조명, 굴절·Fresnel 함수 | 카메라 영상/차폐, Snell/Fresnel 기본 | 환경 전체 실제 물체 및 표면 패치까지 일치하는 센서, 고급 광선/파동광학, 광자/에너지 모델 |
| 음향학 | 시간 지연·거리 감쇠·구형 장애물 차폐, 충돌 소리 생성·청각 파형 | 전파 시간, 차폐 효과, 수음 | 파동방정식·회절·공명·지형 지연·성대/구강 음향 연성, 음향 재질 보정 |
| 전자기학 | 쿨롱 힘, 자기쌍극자 장, Faraday 유도, 저항 회로 노드 해석, Joule 열 결합 | 역제곱 힘, 중간 노드 전압과 전력 | 3D Maxwell/FEM 동적 장, 자기력-물체/회로 연성, 전선의 자유 제작과 회로 연결 추적 |
| 물질 시스템 | 45개 대표 재료, 물성·반응 종·조성, 보존형 마모/파편 장부, 점토 소결 상태 | 물성 유효성, 형태/조성 분배, 조성 보존 | 문헌/실험 기반 물성 보정, 임의 복합재/합금 혼합 예측, 전체 재료 영역 통합, 정확한 질량/부피/열역학 강결합 |
| 3D 공간 | 8192m×8192m 좌표, 128m×128m 4096 청크, 지역 생성, GLB 내보내기 | GLB 파일 생성 및 trimesh 읽기 | 실제 다중 해상도 지형/장애물, 월드 전체 충돌 지형, 3D 지표/기상 필드 통합 |
| 지연 세계 | 하루 단위 결정론적 기후/식생/개체군·사건 갱신, 비활성 지역 JSON 저장 복원 | 10년 재방문, 방문 순서, 사건, snapshot 재개 | 청크간 보존형 유량/열/동물 이동, 진행 중 충돌·산불/홍수 사건, 과거 사건의 순서 독립성 일반 증명 |
| 생태계 | 식생 kg, 초식·포식, 수분·영양분·분해자·병원체, 규칙 기반 동물 행동 | 30일/10년 변화·질병 비음수, 탑승 판단 | 식물 개체별 3D 성장·뿌리·연결, 종별 생리·번식/먹이/전염 상세, 개체 움직임과 강체 접촉 완전 연동 |
| 신체/인지 경계 | `BodyPort.apply_force`, `produce_sound`, `observe` (RGB·음압·촉각·온도) | 타입/출력 계약 테스트 | 실제 System B 근골격/감각기관과 C 학습 모델은 별도 프로젝트 구성 |
| 동물 행동 | Utility 기반 동물 선택·이동·길들이기 정도, 간단한 조직 손상 모델 | 사냥 압력·손상, 탑승, 도주 | 신체에 힘으로 전달하는 완전한 동물 보행 제어, 장기 행동의 생물학적 보정 |
| 저장/관찰 | World/Coupled JSON snapshots, OpenGL 불요 GLB export, 로컬 관찰자 웹 서버 | 복원·HTTP·PNG 테스트 | 압축형 대규모 저장/병렬 소유권, 개체별 이벤트 재생 및 결정론, 전체 고충실 센서와 동기화 |
| 외부 엔진 | Chrono/Newton 선택적 sphere 실험 어댑터 작성 | 설치 부재 감지·실행 스크립트 확인 | 실제 전문 엔진 설치·API 호출·안정성·동적 형상 재생성·본 시스템 엔진 교체 검증 |

## 10개 합의 검증 시나리오의 정확한 상태

- 석기 제작: 에너지 임계값을 만족하는 복셀 분할 및 FEM 인장 검증. **실제 힘에 따른 임의 균열 전파로 날카로운 석기가 생성되는 수준 아님.**
- 목재 가공: 물성과 접촉 에너지에 따른 복셀 마모. 섬유 방향에 따른 균열과 도끼 실제 절단은 미구현.
- 불과 재료 변화: 균형 잡힌 집계 연소 반응과 열 발생. 화염 3D 흐름과 실제 목재 분해·재형상 미구현.
- 구조물 건축: 강체 관절/하중의 기본 동역학. 완성된 자유형 접합 건축 시스템 아님.
- 점토 용기 제작: 온도·시간에 의한 건조 및 소결 진행 모델. 실제 회전 성형·유체 밀봉 테스트 미구현.
- 식물 재배: 토양수분·영양·온도에 따른 식생 생체량 변화. 개별 씨앗→식물 3D 형태 성장 미구현.
- 동물 사냥: 충격 전달에 따른 조직 응력/손상 축약 모델. 실제 동물 몸 조직 위치·혈류 물리 및 수렵 전 과정 미구현.
- 동물 탑승: 규칙 기반 탑승 허용과 인체-동물 거리 관절 하중. 말 4족 보행·균형·자율 이동 미구현.
- 생명체 간 소리: 소스→유한속도 음압 수음 구현. 실제 발성 기관과 학습된 의미 소통은 System B/C 범위.
- 문양 새기기: 1mm 격자 국소 표면마모·복셀 가공 및 영구 저장. 전부 3D 접촉/응력에 따른 자동 형상 갱신은 미구현.

## 3단계 상태 구분

1. **실제 검증:** `pytest`와 수치 검증을 현재 CPU 환경에서 성공한 코드.
2. **실제 구현, 직접 검증 제한:** 선택적 Chrono/Newton adapter (패키지 미설치, API 변화 위험).
3. **요구 유지, 아직 미구현:** 정밀 3D 다중물리 자유 가공 및 일관된 장기 세계의 모든 경우. 이것을 구현된 것으로 표시하지 않음.

따라서 현재 결과물은 **전체 목표를 향한 실행 가능 연구 기반**이지, 합의한 전체 목표를 달성한 완성품이 아닙니다.

---

## 2026-11-08 — v0.2 추가 구현과 정확한 지원 범위

| 구성 | 추가한 실제 코드 경로 | 현 환경 검증 | 아직 구현/검증이 필요한 것 |
|---|---|---|---|
| 3D 열 | 보존형 유한체적 전도, 전도도 조화평균, 안정성 서브스텝, 물체 열교환 | 에너지 상대오차 <=1e-12 CPU 수치검증 | 상변화에 따른 이동계면, 전체 온도장-화학 및 유체 연성 |
| 3D 유체 | MAC 속도 격자, 이류/점성/압력 Poisson 투영, 제로 법선 경계 | 발산 <1e-9/s 검증 | 이동 경계, 자유수면, 3D CFD/FSI 전문 정확도, 유체 질량/운동량 일반 보존 |
| 정전기 | 가변 유전율 유한체적 Poisson, 고정 전극, 절연 경계 | 평행판 전위 해석해 오차 <1e-9V | 시간영역 Maxwell/전자기파/전류-물체 완전 연성 |
| 파괴 FEM | 응력 유도 비가역 요소 손상/강성 저하, 인접 요소/연결 성분 추출 | 손상 비가역성/질량 장부 단위검증 | 실제 균열 경로, 연속 균열면 생성·재메시, 동적 충돌 완전 결합 |
| 화학-기하 | 응집체/기체 종 상태 분할, 원소/질량 장부, 반응에 따라 고체 질량·복셀 근사 외형 갱신 | WOOD+O2 반응 질량·원소 보존, 결합 저장/재생 | 온도장 반응 전선, 고체-기체 수송, 열·반응 총 엔탈피 수지 |
| 장기 세계 사건 | 재현 가능한 광역 사건 도착 일자 계획, 청크 자원 이동 일괄 승인 | 방문 순서·저장복원·이동량 보존 | 기후-생태 피드백을 통한 전파율 자동 산출, 현실적 소방·홍수 PDE |
| 외부 솔버 | preCICE Participant 메쉬/필드/체크포인트 롤백, Cantera 밀폐 반응기 API wrapper | fake interface test | **실제 엔진 라이브러리 기반 통합 테스트 미실시**, 연결 스키마·실제 과도 결합 튜닝 |
| 외부 엔진 기하 | OBJ 메시 + 질량/COM/관성/위치/회전/속도/revision 내보내기 | OBJ/manifest 저장 및 정합 테스트 | Chrono/Newton에서 비볼록 변형/파편 메시 동적 재등록 및 접촉 정확도 |
| 파편 운동 상태 | 회전 행렬 기반 로컬 중심→월드 변환, 각속도 기반 파편 선속도, 전하 분배 | 파편 선운동량/자세/전하 회귀 테스트 | 완전한 관성텐서 기반 각운동량 보존, 접촉 회전 동역학 고정밀 |

현재 신규 코드는 3D 전문 솔버 완성 또는 현실 세계의 물성을 검증했다는 주장으로 읽으면 안 됩니다. 총 8개 물리 분야와 생태/동물/미생물 요구사항은 여전히 최종 시스템 범위에 포함되며, 위 표에서 부분 지원 기능은 실증 가능한 범위 내에서만 동작합니다.

## v0.3 (2026-11-08) implementation update

- Applied workstation Chrono collision-system and GLB quaternion patches; local tests pass.
- Implemented out-of-process System C JSON-lines sensory/action API and example agent; local 84/84 pytest checks pass.
- This is **API-level isolation, not a security sandbox**. Native engine fixes still require native revalidation; high-fidelity general fracture/FSI remain incomplete.
- See `docs/V03_IMPLEMENTATION.md` and the updated `request.md` for workstation checks.


## v0.6 기능 추가 (2026-11-08)

- 화학 반응으로 발생한 `CO2`, `H2O` 생성물을 반응 객체의 `gas.moles`에서 차감하여 3D `GasSpeciesField3D`에 보존형으로 이전할 수 있음.
- 3D MAC 격자 면속도에 대한 종별 유한체적 상류 이류 및 Fick 확산, 셀별 안정 시간 간격 세분화, 반응기 + 공간장 통합 원소/질량 장부와 스냅샷 v3 구현.
- 로컬 축약 모델 검증: 110개 pytest 통과 / 고급 수치 검증 9개 통과, 연소·공간 이동 demo 실행.
- **최종 요구 중 부분 진전만 해당:** 화학종 수송과 반응·열 결합, 3D 기체 이동, 다중물리 질량 장부. 기체의 실제 밀도·압력·열 피드백, 온도장과 공간적 연소 반응, 유체/구조 양방향 연동, 개방 경계, 전체 세계의 에너지 보존과 실제 물성 검증은 미구현.
- 세부 구현·검증·제약 `docs/V06_IMPLEMENTATION.md`. 기존 48개 최종 완료 항목을 완료로 변경한 것은 아님.


## 2026-11-08 — v0.7 점유 복셀 접촉/물질 상태 동기화

- CPU `Mechanics`가 점유 복셀 표면 기준 지면·구·복셀 쌍 narrowphase를 지원. 상위 broadphase는 구형 bound 유지; 실제 충돌은 복셀 큐브 검사로 판정.
- `World.refresh_body_geometry`가 COM 중심 위치, 방향별 관성텐서, 속도장, 질량, 충돌 revision을 갱신. 파괴·마모·반응·저장/복원 경로에 연결. 2.5D 마모는 3D 형상 미반영이므로 근사 관성만 업데이트.
- 점유 부피에 따른 부력 및 회전 중 가공 부스러기 선운동량 장부 개선. 127개 로컬 단위 테스트·15개 고급 수치 검증 통과. `shape-demo` 실행 추가.
- **고충실 최종 기능 완료 아님:** 점유 복셀 해상도 한계, 충돌쌍당 단일 접점, CCD/범용 메시/구조 응력·파괴 결합 부재. 상세: `docs/V07_IMPLEMENTATION.md`.


## v0.8 (2026-11-08): spatial oxygen and reaction-heat coupling — partial advancement

- New opt-in **finite 3D cell O₂ -> chemical parcel -> CO₂/H₂O** transfer, including return of unconsumed intake.
- The chemical source's reaction heat can be divided between a body thermal node and a designated 3D heat-field cell.
- Tracked mass/element checks and local heat-source partition tested, snapshot v4 compatible with prior versions.
- **Still missing:** geometry-derived reaction fronts, flow density/pressure feedback, heat advection, global thermo-chemical energy balance and open-boundary mixing. The 48 strict final completion checkboxes remain unfulfilled. See `docs/V08_IMPLEMENTATION.md`.


## v0.9 (2026-11-08) — 움직이는 표면 교환 및 열유동 피드백 (부분 진전)

- 실제 점유 복셀의 노출면을 매 단계 월드 좌표의 MAC 격자 셀에 재연결. 산소와 생성물, 국소 반응열이 노출 면적에 비례해 이동하며 산소/생성물 물질량 소유권을 유지.
- 닫힌 비압축성 영역의 일정 체적열용량 감열 수송 및 Boussinesq 근사의 온도→부력→유동 피드백 추가.
- v5 스냅샷 호환 로딩, 150개 단위 테스트·27개 고급 수치 검증·9개 종합 검증 명령 로컬 통과.
- **미구현/미검증:** 정밀 움직이는 경계, 외부 유동 유입·유출, 기체별 엔탈피·밀도/EOS 변화, 전역 물질/에너지 장부 및 실제 연소 CFD. 48개 최종 기준을 완료 처리하지 않음. `docs/V09_IMPLEMENTATION.md` 참고.


## v0.10 기능 추가 (2026-11-08)

- macOS v0.9 ZIP: 150/150 pytest, 27/27 고급 수치, 9/9 실행 명령 통과; 네이티브 엔진 3종 미설치.
- `GasSpeciesField3D` 종별 몰 농도에 **상수 몰 열용량**을 부여하여, 닫힌 3D MAC 격자의 화학종과 감열에너지를 함께 보존형 이류·확산하고 각 셀의 유효 열용량을 갱신할 수 있음.
- 물질의 외부 유입·유출에 동반된 감열량은 명시적으로 진단하지만 해당 에너지를 반응 물체에서 자동 차감하는 범용 에너지 거래는 아직 미구현.
- 전체 세계 밀도/압력/유동 양방향 결합이나 현실적 화염의 전체 에너지 보존을 의미하지 않음. 최종 48개 완료 기준에서는 **부분 진전**에 해당.
- 상세: `docs/V10_IMPLEMENTATION.md`.


## v0.11 (2026-11-08): 선택적 반응-공간 감열 소유권 결합

기존 v0.10은 반응 기체의 유입/배출 열량을 공간 열장에 반영하더라도 외부 소유자에게서 동일한 에너지 차감을 수행하지 않았다. v0.11은 표면 반응과 혼합물 열수송 링크를 함께 활성화한 경우, 산소/생성물 경계 거래의 감열을 반응 물체와 기체 열장 사이에 쌍으로 반영하고, 내부 반응열을 별도 원천으로 다룬다. 보존 체크는 **축약 감열 하위계**에 제한되며, 압력일·형성 엔탈피·잠열·전역 열손실·임의 반응체는 여전히 미완성이다. `docs/V11_IMPLEMENTATION.md` 참고.


## v0.12 — 기준 화학에너지와 융해 잠열 (2026-11-08)

- 화학 반응열의 *축약된 화학 기준에너지 감소*와 감열 증가를 비교하는 opt-in 장부 추가. 실험적 생성 엔탈피 도입이나 전역 보존 달성을 뜻하지 않는다.
- 별도 `PhaseWater` 저장소의 얼음↔물 융해/응고 잠열을 열 물체와 보존형으로 교환. 응축상/기체 합산 열용량을 반응 물체에서 사용.
- 메모리 내 `ReactiveObject` 스냅샷의 화학종 딕셔너리 공유 문제 수정, 스냅샷 v8 및 이전 호환.
- 닫힌 작은 하위계의 합산 에너지 불변량을 검증했으나 실제 증발·물성 데이터·압축성 유동·다상 화학/열/역학 결합은 여전히 미충족. **48개 완성 항목은 변경하지 않음.**
- `docs/V12_IMPLEMENTATION.md`에 상세 한계와 검증 범위 수록.


## 2026-11-08 — v0.13 기능 추가

- **새로 구현:** 반응 고체 소멸 후 남은 기체의 감열/기준 화학에너지 및 연결된 순수 물 융해 엔탈피의 소유권 유지, 고체가 더 이상 존재하지 않는 잠열 연결 정리, 소모 후 퇴역 소유자 에너지 명세/스냅샷 v9. 전량 배출 후 열용량이 0인 경우 남은 열의 지역 3D 열장 이전.
- **검증 범위:** CPU pytest 187/187, 기본 수치 11/11, 고급 수치 42/42, retirement-demo. 사용자 마지막 ZIP은 v0.11 기준이므로 최신 macOS 시험과 구분.
- **미구현 유지:** 퇴역 화학 기체의 일반 공간 재분배/반응 재개, 자유 임의 물체의 자동 상태 전환, 반응물별 온도 의존 비열/상변화, 일반 월드 에너지 보존, 실제 형성 엔탈피 및 네이티브 고충실 물리. 48개 최종 완료 기준의 완료 판정은 변경 없음.

## 2026-11-08 — v0.14 retired gas transfer (partial completion)

- PC v0.13 zip at `42dab5c`: **187 pytest**, 11 basic numeric, 42 advanced numeric, 13 executed jobs passed; 3 optional backends skipped.
- A retired body's finite gas inventory can now explicitly transfer into its registered 3D gas/heat grid at a caller-selected cell, conserving species, atoms and paired sensible/chemical-reference energy ownership. The source temperature is retained; legacy snapshot v9 can be loaded but requires an explicit source temperature for a new transfer.
- Local CPU: **201/201 pytest**, **46/46 advanced numeric**, **14/14 executed runner jobs** pass. See `docs/V14_IMPLEMENTATION.md` for actual limits.
- **Not yet complete:** generic condensed material phase ownership changes, arbitrary post-retirement chemistry, real reacting CFD, moving/outflow boundaries, world-scale global mass/energy ledger or calibrated experimental accuracy. Strict final checklist items remain unmet.


## v0.15 — 범용 물질·형상·역학 통합 1차 (2026-11-08)

- 여러 재료의 점유 셀을 한 복셀 물체 안에 배치하고, 재료별 밀도·마모저항·질량·COM·관성·국소 마찰을 물체의 실제 공간 구조에서 계산.
- 형상 가공 후 연결이 끊어진 부분을 각 독립 강체로 생성하는 **선택적** `split_disconnected=True` 경로 구현. 기존 열/화학 소유자와 충돌하는 삭제는 사전 거부해 보존 장부 분실 방지.
- 원천/파편/부스러기의 재료별 질량 및 선운동량 장부, 저장·복원(v3 월드 스키마), 엔진 출력의 면별 재료 메타데이터 및 변경 이벤트 트랜잭션.
- CPU 자체 검증: 216/216 단위 테스트, 50/50 고급 수치, 15/15 원클릭 실행 성공. 전문 네이티브 엔진의 동적 메시 충돌은 실행·검증되지 않음.
- 여전히 미완성: 범용 메시/CCD·다점 접촉·재료 실험 보정·응력 기반 자동 파괴·FEM/FSI 강결합·파편의 열/화학 소유권 분배. 기존 48개 엄격 기준을 완료 처리하지 않음.

상세: `docs/V15_IMPLEMENTATION.md`, `docs/MASTER_MILESTONES.md`.

## v0.16 (2026-11-08) — 전문 역학 주경로의 부분 구현

- v0.15 PC 검증 ZIP: pytest 216/216, 수치 검증 11/11 + 50/50, 실행 작업 15/15 통과. Native Chrono/Newton/Cantera 미설치.
- `World.advance`에서 선택적 Chrono sphere 주 적분기로 전환 가능, 외력·토크·회전 상태·추가·삭제 시 재생성 계약 구현. 상태 검증과 fail-closed 지원 범위 검사.
- **완료 아님:** 실제 Chrono 실행 미검증, 임의 복셀/복합재/관절/접촉 이벤트와 `CoupledSimulator` 네이티브 결합 미지원, 임의 메시/가공 후 collider 동적 재등록 미구현. 상세 `docs/V16_IMPLEMENTATION.md`.

## v0.17 (2026-11-08) — native compound voxel collision (부분 구현)

- `World`의 선택적 Chrono 실행 경로가 구형 물체뿐 아니라 재료별 점유 복셀을 **정확한 합집합인 박스 충돌체**로 등록할 수 있음. 질량/관성텐서/마찰/형상 변경 후 재등록 경로 추가.
- 로컬 mock 계약/CPU 테스트 235개, 고급 수치 50개 통과. 사용자가 제공한 v0.16 Mac ZIP에서는 229 pytest 및 15개 실행 통과; 실제 PyChrono는 미설치로 미검증.
- **최종 완료 판정 변경 없음:** 실제 PyChrono 접촉 성공, 수치적 정확성, 네이티브 접촉 이벤트·관절, 범용 삼각 메시와 고성능 대규모 파괴는 아직 미구현 또는 미검증. `docs/V17_IMPLEMENTATION.md` 참조.



## v0.18 — 네이티브 접촉 관찰·관절 연결·선택적 결합

World/Chrono 네이티브 접촉 보고(물체 ID·지점·법선·국소 반력·서브스텝)와 `ChLinkTSDA` 준강성 거리 관절, `CoupledSimulator`의 명시적 `observe_only` 실행 경로 추가. 접촉 반력을 CPU 충격량으로 가정하지 않아 마모/소리 생성은 차단. native 실제 API 2개 스모크는 사용자 Apple Silicon에서 별도 검증 필요. 엄격한 48개 완료 기준은 미변경.

## 2026-11-08 — v0.22 동작 범위 추가 (48개 최종 판정 변경 없음)

| 분야 | 새로 실제 구현된 경로 | 중요한 미완성 |
|---|---|---|
| 지형·충돌 | 연속 시드 기반 높이장, CPU 지면 구·복셀 접촉, 법선/재질 | Chrono 비평면 terrain, CCD/정교한 manifold, 토양 응력 |
| 지표수·토양 | 같은 지형 침투, 유한 공극 토양수와 표면수·대기수 물량 원장 | 침식/지하수 유동/강우 자동 질량 입력·실측 검증 |
| 개별 식물 | 위치·세포·탄소 저장소, 기체 탄소 공급·대사/증산 | 유기물 전체 원소 보존, 영양/근계, 식물 3D 신체 |
| 물질 분리 | 독립 열 소유자의 조각별 재배치·에너지 검증 | 연결된 전체 화학/열/유체의 범용 소유권 이전 |
| 진단 | 커플링 단계별 수치 관찰·오류/재현 캡처 | 전역 트랜잭션 롤백, 물리 실측 및 대규모 부하 검증 |

참고: `docs/V19_IMPLEMENTATION.md` – `docs/V22_IMPLEMENTATION.md`.
