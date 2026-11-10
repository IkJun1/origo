# 인간시뮬레이션 — System A 구현 기술 조사 및 아키텍처 초안 v0.1

- 기준일: 2026-11-07
- 상태: 문서·공식 소스 기반 조사 완료, 실제 통합·벤치마크 미실시. 기술 선정 **후보**이며 확정 빌드 조합이 아님.
- 범위: 강체·재료/파괴·유체·열·화학·광학·음향·전자기학, 지형·기후·식물·동물·미생물, 지속형 지역 계산, System B/C 연계.
- 최우선: 범용적 물리 인과관계. 렌더링 품질은 낮아도 됨. 모든 세부 원자/분자 직접 시뮬레이션은 제외.

## 1. 결론 및 의사결정 상태

1. 단일 엔진만으로 8개 물리 분야·형상 가공·장기 생태계를 지원할 수 있다는 근거는 없다. 기본 동역학 엔진을 하나 정하고, 유체·화학·재료·전자기 등 전문 솔버를 기능에 따라 결합하는 방식 권장.
2. **기본 동역학 후보: Project Chrono 10.x / Newton Physics 안정 릴리스.** 동일 실험을 양쪽에서 수행한 뒤 하나를 선택한다. 서로 다른 엔진 두 개가 같은 강체를 동시에 적분하게 하지 않는다.
3. **재료 파괴 후보: Chrono Peridynamics, SOFA dynamic topology, MOOSE XFEM/phase-field/peridynamics, 맞춤 FEM/MPM.** 형상 변경(OpenVDB)과 파괴역학은 별개다.
4. **전문 물리 후보: Chrono::FSI / OpenFOAM, MOOSE, Cantera, RMG-Py, MFEM / ngspice, Steam Audio.** 종합 라이브러리의 사용 여부는 외부 프로세스 결합 비용과 실제 지원 조건 검증 후 결정한다.
5. **지형·생태: Landlab은 지형·침식·수문 모델 참조 또는 선택적 구성요소.** 전 세계 상태 관리, 규칙 기반 동물 행동, 개체 성장 및 병원체 모형은 자체 개발 필요.
6. 정확한 비활성 청크의 전체 역사 복원은 계산 없이 불가능하다. 마지막 상태, 시간 경과, 전역 기후 이력, 주변에서 들어온 이벤트, 결정론적 절차 생성, 저빈도 상태 갱신으로 근사한다.

## 2. 후보 비교

| 후보 | 장점 | 위험/직접 구현 필요 | 용도 | 주요 라이선스 |
|---|---|---|---|---|
| Project Chrono | 강체·관절·강체-연체·접촉·FEA·FSI·센서·preCICE | 임의 절단과 재구성/화학/생태 미완결 | 세계 주역학 후보 | BSD-3 |
| Newton Physics | Warp 기반 GPU·관절·변형체·여러 솔버·센서·로봇 학습 | 동적 객체 생성/볼륨 분리·세계 스트리밍 등 직접 검증 | 주역학 대안 | Apache-2.0 |
| SOFA | FEM·동적 토폴로지·Carving 플러그인 | 파괴 조건/실시간 재메시/타 엔진 인터페이스 | 가공 실험 후보 | LGPL-2.1-or-later, 일부 앱 GPL |
| MOOSE | XFEM·Phase-field·Peridynamics·열·유체·전자기 | 범용 실시간 엔진 아님, 계산량·적응형 XFEM 제한 | 고정밀 참조/선택적 전문 솔버 | LGPL-2.1 |
| OpenFOAM | 전문 CFD·열·반응 유동 | 전체 월드 매 프레임 사용 부적합; GPL 결합 문제 | 국소 정밀 CFD·레퍼런스 | GPL |
| NVIDIA Warp | GPU 커널, 유연한 사용자 계산 | 기본 물리/화학/재료 구현을 대신하지 못함 | 커스텀 병렬 솔버 | Apache-2.0 |
| OpenVDB | 희소 3D 볼륨·level set·CSG·메시 변환 | 파괴역학·보존 법칙 없음 | 변경 가능한 기하형상 | Apache-2.0 |
| preCICE | 이종 솔버 메시 매핑/명시적·암시적 반복 결합 | 프로세스 간 비용·수렴·롤백 관리 | 독립 전문 솔버 연결 | LGPL-3.0 |
| Cantera | 열역학·반응속도·반응기, C++·Python | 반응 메커니즘 필요, 고체 가공/도자기 미포괄 | 반응/열화학 | BSD류 3조항 |
| RMG-Py | 반응 메커니즘 생성 지원, 특히 연소·열분해 | 완전한 원소 조합/고체화학 발견 모델 아님 | 오프라인 반응기구 생성 | MIT/X11 |
| Steam Audio | C API·전파/차폐/반사/물질별 투과 | 성대나 구조진동 물리를 풀지는 못함 | 환경 소리 전달 | Apache-2.0 |
| MFEM | 유한요소 전자기장/고급 FEA | 장시간 월드 실시간 전역 장 계산은 비효율 | 전자기/고체 참조 | BSD-3 |
| ngspice | 전기 회로 DC/AC/과도해석 | 공간 전자기장과의 연동 직접 개발 | 저주파 회로 | 대체로 BSD, 예외 점검 |
| Landlab | 침식·유출·식생·토양 수분·지형 변화 | Python 기반 컴포넌트별 유효 범위/성능 확인 | 거시 지표면 변화 | MIT |

## 3. 8개 분야별 런타임 모델과 소유 인터페이스

**고전역학** — 강체 위치/회전, 속도, 질량/관성, 제약, 접촉 법선력/마찰/반발. 주역학 엔진 단일화. 충돌용 형상은 파괴 후 반드시 갱신. 연속 충돌 감지/서브스텝이 필요한 빠른 물체 별도 처리.

**고체·재료역학** — 재료별 구성 방정식 분리. 암석/유리: 취성 균열; 금속: 탄소성; 목재: 직교이방성 및 섬유 방향; 점토: 수분 의존 소성; 모래/토양: 입자 또는 구성 모델. 재료 점(또는 요소)의 응력·손상과 표면 형상을 구분. 재메시 시 응력/온도/성분 투영, 파편 질량·관성 재계산 필수.

**유체역학** — 평상시 지표 수문/얕은 수면/대기 바람 필드, 실제 물체 근처에서는 SPH·CFD로 국소 확장. 유입·유출 경계와 표면수의 질량수지 관리. 범용 물-물체 연성은 Chrono::FSI 후보.

**열/열역학** — 내부에너지 기반 상태(온도만 저장하면 상변화·반응 에너지 불충분), 열용량/전도율/방사율, 전도·대류·복사·잠열·상변화. 가열·발화·증발·용융은 관련 솔버 동기화.

**화학** — 종별 몰수/질량, 화학 반응식(원소수 보존), 속도식 및 활성 조건, 반응 엔탈피. RMG 메커니즘 생성은 오프라인; Cantera는 지원되는 반응의 계산용. 불특정 조합의 정확한 반응 자동 예측은 범위 밖임을 명시.

**광학** — CPU/GPU 레이 또는 경량 raster, 빛/차폐/표면 반사·재질·그림자·투과. 센서 RGB를 System C로 전달하되 라벨·객체 ID 등 세계의 정답은 직접 전달하지 않음. 특수 광학 실험은 별도 솔버.

**음향** — 발성·충격 진동 등의 소스 이벤트/파형은 신체·물체로부터 생성; 전파 지연, 거리 감쇠, 장애물 차폐, 재질별 투과·반사, 필요시 공명. 시뮬레이션 음파와 사용자 청취용 효과를 구분. System C의 청각 입력은 수신 파형 또는 생체 청각 모델 결과.

**전자기** — 공간 정전기·정자기·유도 현상은 국소 장 해석(MFEM), 회로 연결은 ngspice/집중정수 모델. 세계 상태에 도체 연결 그래프·전하·전류·열손실 및 재료 전도도 저장.

## 4. 공통 모델 설계

- **World Registry:** Entity ID, 생성·소멸, 부모-자식(분리된 파편), 청크, ownership.
- **Physical State:** transform (m, RH Z-up), 질량(kg), 선·각속도, 힘·토크, 관성행렬, 제약.
- **Geometry:** 표면 삼각망, 체적 요소/FEM, SDF/볼륨 또는 입자, 렌더/접촉/물리 필드 간 매핑, geometry_revision.
- **Material:** 성분·질량/몰수, 밀도(온도함수), 탄성계수·포아송비, 항복·파괴 인성, 마찰, 열용량·열전도율·방사율, 흡수/광학, 음향 계수, 전기전도율, 수분·다공성, 구성모델 및 출처.
- **Environment:** 지형 고도, 표면수/지하수/토양 수분, 온도·강수·바람·일조량, 식생·영양분·분해자/병원체 농도.
- **History:** 마지막 갱신 시간, 활성화 상태, 외부 flux ledger, 도착/출발 이벤트, RNG 키, 물성/반응 스키마 버전.

모듈별 진실의 소유자가 단일하게 정해져야 한다. 솔버는 계산용 캐시를 가지되 정해진 commit 시점에 상태를 일관되게 공개. 예: 열 전달 결과가 화학 반응을 바꾸면 반응열·질량 변화가 동일 물체 상태에 반영되어야 한다.

### 필요한 공통 ABI 초안

```
advance(region, t0, t1, boundary_conditions) -> state_delta, boundary_flux, events
apply_state(delta, version_check) -> committed_revision
on_geometry_changed(entity_id, old_rev, new_rev, new_mass_properties)
query_contact(entity_a, entity_b) -> points, normals, impulses/forces
query_observation(sensor_id, time) -> raw sensory data
serialize(region, solver_state, rng_state, model_versions)
restore(snapshot, events, target_time) -> region_state
```

- 단위 고정: m, kg, s, K, mol, Pa, N, J, W, A, C. 각 모듈의 단위 변환 필요.
- 타임스탬프는 simulation time; 벽시계와 구분. 선형·각운동량 및 열/화학 에너지의 장부를 영역/객체 경계에 둔다.
- 물리 솔버는 결과 전송 시 커플링 변수(force/displacement, heat flux/temperature, species flux/concentration 등)의 **물리적 의미와 단위**를 함께 명시한다.

## 5. 동적 절단·파괴 end-to-end

1. 주역학 엔진의 접촉점·상대속도·접촉력 획득.
2. 재료 구성 모델에서 응력·변형률·손상·에너지 계산.
3. 재료별 균열/파괴 기준 평가(FEM/XFEM/Phase-field/Peridynamics/MPM 후보).
4. 내부 구조·형상 위상 변경, 절단/마모 부피 결정.
5. SDF/체적·표면/충돌 메시 생성. 물체가 여러 연결 성분으로 나뉘면 파편별 새 ID 부여.
6. 파편별 질량/무게중심/관성텐서·속도·온도/조성·손상장 및 분진 장부 재계산.
7. 주역학 솔버의 기존 충돌 형상 제거/교체, broad-phase/BVH/접촉 캐시 무효화 및 재생성.
8. 새 표면을 광학·음향·열·유체·화학 시스템으로 전파.
9. 분리·마모 이력 저장; 언젠가 다시 접합·가열·마모 가능하도록 유지.

**원칙:** OpenVDB/Manifold의 boolean/cut은 순전히 기하 연산. 어느 부분이 언제 깎이는지는 역학적 손상 계산이 결정. “임의 도구 제작”의 가능 범위는 모델링한 물성·형상 해상도·반응 네트워크에 제한된다.

## 6. 지형·시간·비활성 청크

- 임시 규모: 64×64 = 4,096 청크 × 128 m = 8,192 m 한 변 (약 67.1 km²). 이전 ‘정확히 8km’와 구분.
- 128m은 **로딩 단위**, 물리 계산 단위가 아니다. 활동·접촉 부근은 8~16m 이상의 서브타일/동역학 island로 나눠 활성화한다.
- 배경 고도는 초기에 2~4m 간격, 활성 지면 2~10cm, 일반 접촉 수 mm~cm, 실제 표면 가공 국소 0.5~2mm를 *후보*로 둔다. 이 간격은 오차 보장이 아니다.
- 2m 격자 전체 지형은 4,096² = 16,777,216 셀이므로 float32 필드 하나가 약 64 MiB. 물성/토양/수문 등 다수 필드는 각각 추가 메모리가 필요. 128m 청크 하나를 5cm 간격으로 채우면 6,553,600 셀 ≈ 25 MiB/단일 float32 필드. 그러므로 청크 전체를 mm 해상도로 계산해서는 안 됨.
- 상태: ACTIVE(세부 역학), BACKGROUND(저해상도 환경 변화), DORMANT(요약/이벤트와 마지막 갱신), UNLOADED(영속 저장).
- 전역 거시 시계에서 계절·기후 등 외부 forcing을 일관된 시드로 생성/저장하고, 청크별 마지막 갱신 시점에서 target_time까지 장기 모델을 적분. 전파 사건(화재·홍수·이동·질병)은 전달 원장(시간, 경로, 질량/에너지/개체수 변화)을 기록.
- 재방문 시 선행 이벤트를 시간 순서로 재생한 후 상세 상태 복원. 관찰자의 방문 자체는 세계의 물리적 과거를 바꾸지 않는다. 확률적 이벤트의 결과는 같은 시드·세계 시간에 대해 재현하도록 노력하되 완전한 비활성 정밀 역사 복원은 불가능.
- 활성 세계의 물체/동물이 경계를 넘어 이동할 때 청크를 끊지 않고 인접 island를 병합 또는 상태/flux를 넘겨야 한다. 질량·열·전하를 양쪽 청크에서 중복 계산하지 않는다.

## 7. 물성·반응 데이터 확보

- 대표 재료 30~50개는 초기 **재료 클래스** 목표일 뿐, 화학 종이나 반응의 한계가 아님.
- 초기 분류: 대기 기체, 물/얼음/수증기, 광물·암석, 점토/토양/모래, 목재·섬유·목탄, 지방·근육·골격·가죽, 금속·광석·합금, 유리·도자기.
- 재료 각각의 물성 함수와 적용 온도·응력 범위·출처·불확실도 표시.
- NIST Chemistry WebBook: 열화학·상변화 등 참조. Materials Project: 무기 고체/결정 물성(데이터와 실제 다공성 재료의 차이 주의). CoolProp: 물·수증기 등 유체 열물성. RMG: 자동 화학반응 메커니즘 생성(부분적). Cantera: 런타임 반응기/평형/반응속도 계산.
- 병렬 재료 변환 시 원소별 몰수/질량, 전체 에너지, 열/물질 flux를 계정. 반응식이 없으면 무작위로 새 물질을 만들지 않는다.

## 8. 생태계/질병

- 식물 12~20 대표 유형, 동물 8~12 대표 유형, 미생물 4~6 기능군, 병원체 2~3 대표 모델은 초기 후보이지 물리적 충분성 근거 없음.
- 식물은 물·영양분·탄소·광합성·생체량·성장·번식·고사. 생성된 물질의 질량을 세계 상태로 추적.
- 동물 행동은 규칙 기반 utility+behavior tree. 신체·접촉·생리는 물리·신체 모듈 연계. 초식·포식·번식·탑승·음성 발화 등을 지원.
- 개별 미생물 원자 모델이 아닌 토양·물·숙주의 농도/생체량 필드. 분해·발효·병원체 노출/감염·회복은 거시 모델.
- 질병은 병원체 이동(A), 숙주 내부 진행(B), 행동 반응(Animal Controller 또는 C)의 책임 분리. 임의 병원체 창발까지 주장은 금지.

## 9. B/C/관찰자 인터페이스

- System B가 전달할 것: 근육/관절의 구동력, 신체 충돌 형상, 발성 진동·소리 소스, 생체 열, 배출되는 화학 물질/병원체.
- System A가 반환할 것: 접촉력/반력, 외부 온도와 열량, 주변 가스·액체 압력·성분, 실제 전달된 음파, 광선 기반 sensor image.
- System C는 센서를 통해서만 관측. 개발자 디버깅의 객체ID/분할 영상/정답 속성은 C로 우회 전달하지 않는다.
- Observer 카메라는 렌더·디버그 권한만 있고 자연법칙/청크 과거를 직접 수정하지 않는다.

## 10. 구현 단계별 필수 POC (정식 완료 평가가 아니라 기술 가능성 확인)

| POC | 목표 | 반드시 확인할 것 |
|---|---|---|
| P0 | Chrono·Newton 각각 단순 강체/관절/접촉 실험 | 설치, 헤드리스, 빌드 고정, step API, CPU/GPU 사용량 |
| P1 | 동일 충돌·쌓기·파지 장면 비교 | 힘·침투·안정성·동적 물체 생성·개별 step 비용 |
| P2 | 돌/목재의 국소 절단·분리 | 물성 기반 발생, 새 메시/충돌 재등록, 질량/관성 |
| P3 | 표면 마모 및 문양 새기기 | 반복 접촉과 압력에 따른 국소 기하 변형과 영속성 |
| P4 | 가열→열분해/연소→물성 변화→파손 | 열/반응/역학 상태 일관성, 물질·에너지 수지 |
| P5 | 물·불·음향과 이동체 접촉 | 국소 CFD/음향/형상 변경 경계 연결 |
| P6 | 1년 후 비활성 지역 재방문 | 계절, 성장, 자원/질병/이벤트/재현성, 방문 순서 의존성 |
| P7 | B/C와 정보 차단 확인 | 감각만 제공, 질량/물성 정답 누출 없음 |

## 11. 설치·운영/라이선스 위험

- **릴리스 고정**: Chrono 10.x 릴리스와 development 문서를 혼용하지 않는다. Newton·Warp·OpenVDB·Cantera도 설치 시 정확한 버전·컴파일러·드라이버·CUDA·OptiX·OS를 lock manifest에 저장.
- Chrono 개발 문서상 FSI-SPH와 DEM은 CUDA/HIP, Sensor ray-tracing은 NVIDIA CUDA+OptiX 의존. 일부 최신 문서에서 CUDA 12.8+, 드라이버 R580+ 요구를 확인했으나 해당 값은 모듈·릴리스별 차이를 다시 확인해야 함.
- Newton/Warp는 2026년 빌드에 따라 CUDA 13 계열과 R580 드라이버를 요구할 수 있음; CUDA 12 호환 패키지/빌드를 검토. macOS에서 GPU 실행을 가정하면 안 됨.
- MOOSE LGPL-2.1, SOFA 코어 LGPL-2.1·앱 GPL, OpenFOAM GPL, preCICE LGPL-3.0, OpenVDB Apache-2.0, Chrono BSD-3 등 각 모듈과 transitive dependency 라이선스를 확인. GPL 프로그램을 프로젝트에 링크/재배포할 경우 별도 검토 필수. 단순 로컬 연구 사용과 소프트웨어 배포를 구분.
- **계산량**: 전체 세계/활성 강체 수/활성 변형체 자유도/유체 입자/화학 반응 수/유지 이벤트 수를 독립적으로 계측. 특정 하드웨어의 성능 수치는 아직 실행 근거가 없음.
- **저장**: 체크포인트에는 객체 상태뿐 아니라 솔버 내부 상태(응력·손상·접촉 warm-start, RNG, 시간 스케줄, 조성/경계 flux, 지연 이벤트)도 포함. 복원 시 동적 메시 재구성 테스트.
- **재현**: GPU·병렬 부동소수점 실행은 완전한 bitwise determinism이 쉽지 않으므로 고정된 시드만으로 완전 재현을 주장하지 않음. 고정 하드웨어/라이브러리 버전과 허용 오차 기반 테스트.
- **경계 처리**: 소리·빛·물·동물·불·병원체가 청크 경계에서 누락되지 않도록 우선순위 이벤트와 flux ledger를 설계.
- **물성**: 각 재료의 비선형성/온도/수분/방향성에 관한 파라미터는 참고 데이터가 없는 경우 불확실도 및 근사 한계를 기록.

## 12. 착수 구현 순서 제안

1. CMake 기반 C++ 코어 + Python 실험 런처. 라이브러리/릴리스 잠금, SI 단위·좌표계·시뮬레이션 시계 명세.
2. Chrono 및 Newton P0/P1 별도 실험 프로젝트. 엔진은 아직 하나로 고정하지 않음.
3. 재료/형상 P2/P3를 우선 수행해 실제로 물체 구조가 수정되고 후속 상호작용이 가능한지 검증.
4. 화학·열·역학 P4, 유체 P5로 데이터 결합 프로토콜 검증.
5. World State, solver ownership, region/event store, 저장/복원, B/C 인터페이스를 통합.
6. 생태계와 장기시간 P6, 관측 P7. 모든 필수 분야가 연결된 후 System C 학습 환경으로 사용.

## 13. 조사상 미해결 사항 (구현 블로커 후보)

- 돌의 실제 파괴 형상(조개껍질형 파괴)과 금속/목재를 모두 지원하는 재료별 안정된 구성모델.
- GPU/CPU 사이 잦은 형상 갱신 비용과 솔버 상태 재배치.
- FEM/MPM/Peridynamics 결과를 후속 강체 물리의 충돌 표현으로 변환하는 보존성 있는 알고리즘.
- 다상 유체의 상변화·반응·유체-구조 연성 및 화재의 셀 간 전달 모델.
- 화학반응 네트워크에서 고체·표면 반응과 생물학적 반응의 파라미터 조달.
- 활성 지역/비활성 지역의 상태 추정 차이로 인한 탐색 순서 편향과 장기 오차.
- 신체 운동 제어와 서로 다른 해상도/시간 간격/접촉 모델의 수렴성.
- 상이한 GPL/LGPL/Apache/BSD 라이브러리의 실제 통합/배포 조건.
- 정확한 CPU/GPU/RAM 벤치마크 및 대규모 월드 throughput은 아직 측정하지 않음.

## 14. 확인한 공식 문서 및 기술 출처

- Project Chrono (features, license): https://projectchrono.org/ ; https://projectchrono.org/faq/
- Chrono 10.0.0 뉴스: https://www.projectchrono.org/news/
- Chrono 설치·모듈: https://api.projectchrono.org/ ; https://api.projectchrono.org/tutorial_install_chrono.html
- Chrono collisions/contact: https://api.projectchrono.org/collisions.html
- Chrono FSI: https://api.projectchrono.org/10.0.0/manual_fsi.html
- Chrono preCICE adapters/examples: https://api.projectchrono.org/manual_precice.html ; https://api.projectchrono.org/module_precice_overview.html
- Chrono sensor installation: https://api.projectchrono.org/module_sensor_installation.html
- SOFA topology: https://sofa-framework.github.io/doc/simulation-principles/topology/
- SOFA plugins: https://sofa-framework.github.io/doc/getting-started/build/activate-plugins/
- SOFA license: https://www.sofa-framework.org/download/license/
- MOOSE modules: https://mooseframework.inl.gov/modules/
- MOOSE XFEM: https://mooseframework.inl.gov/modules/xfem/ ; https://mooseframework.inl.gov/syntax/XFEM/
- MOOSE peridynamics: https://mooseframework.inl.gov/moose/modules/peridynamics/
- OpenVDB FAQ: https://www.openvdb.org/documentation/doxygen/faq.html
- OpenVDB tools: https://github.com/AcademySoftwareFoundation/openvdb/blob/master/openvdb_cmd/vdb_tool/README.md
- Newton physics: https://github.com/newton-physics/newton ; https://github.com/newton-physics/newton/blob/main/docs/guide/overview.rst
- Warp install restrictions: https://github.com/NVIDIA/warp/blob/main/docs/user_guide/installation.rst
- Cantera: https://www.cantera.org/ ; https://cantera.org/stable/reference/reactors/index.html
- RMG-Py: https://github.com/ReactionMechanismGenerator/RMG-Py
- Steam Audio C SDK: https://valvesoftware.github.io/steam-audio/doc/capi/index.html
- MFEM EM miniapps: https://mfem.org/electromagnetics/ ; https://mfem.org/features/
- ngspice docs/license: https://ngspice.sourceforge.io/docs.html ; https://ngspice.sourceforge.io/devel.html
- Landlab: https://landlab.csdms.io/ ; https://landlab.csdms.io/user_guide/reference/components.html
- NIST WebBook: https://webbook.nist.gov/
- Materials Project API: https://docs.materialsproject.org/downloading-data/using-the-api/getting-started
- CoolProp: https://coolprop.org/
- preCICE: https://precice.org/ ; https://github.com/precice/precice
- OpenFOAM license: https://openfoam.org/licence/

## 주의

이 문서는 설치·연동·벤치마크를 수행한 결과가 아닌 **공식 문서에 기반한 설계 조사**다. `가능해 보이는 결합`과 `실제로 검증된 통합`을 혼동하지 않는다. 특히 임의 파괴·가공·장기 세계 복원·다중물리 동시 적분은 직접 실증 전까지 핵심 기술 위험으로 유지한다.
