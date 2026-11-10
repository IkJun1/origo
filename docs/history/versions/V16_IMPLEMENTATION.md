# System A v0.16 — 주역학 실행 경로와 선택적 Chrono 연동 (2026-11-08)

## 입력 PC 검증 결과

`verification_results_20261108T033130Z.zip`은 v0.15 커밋 `1e73bce287d3fe18182d720e3dd8883bff5349ca`에서 실행되었다. macOS arm64, Python 3.13.5: pytest **216/216**, 기본 수치 11/11, 고급 수치 50/50, 원클릭 실행 15/15 통과. 선택적 Chrono, Newton, Cantera는 설치되지 않아 3건 건너뜀. 검증 ZIP에서 수정해야 할 실패는 발견되지 않았다.

## 구현 결과

- `World.use_native_mechanics('chrono')`와 `World.step_mechanics(dt, substeps)`: CPU 기준 솔버와 Chrono가 **같은 강체를 이중 적분하지 않도록** 월드의 시간 진행을 단일 선택 엔진으로 라우팅한다. 기본 CPU 경로는 유지.
- `native_runtime.NativeMechanicsRuntime`: `GeometrySync`의 add/update/remove 체크섬과 실행 직전 상태를 사용해 네이티브 백엔드 인스턴스를 재구축한다. 월드에서 물체 생성/삭제 또는 반지름/질량/관성 등 변경 시 재등록. 월드에서 수동으로 위치·속도 또는 중력/바닥을 변경한 경우에도 재동기화. 백엔드 동기화에 실패하면 실행을 거절한다.
- `ChronoSpheres`: 중력·바닥 좌표·현재 회전과 각속도를 초기 설정하고, 호출자가 지정한 외력/토크를 서브스텝 전체에 전달한다. Chrono 최신/구형 누산기 API 양식을 지원하며 네이티브 상태에서 위치·속도·자세·각속도를 가져온다.
- 반환된 네이티브 상태의 ID/형상/유한값/유효 쿼터니언을 **전체 먼저 검증**한 뒤 원본 월드에 커밋한다. 실패 시 일부 바디만 업데이트하지 않는다. 실패 후 엔진 인스턴스를 무효화하고 재등록을 강제한다.
- 세계 스냅샷은 강체 수치 상태만 저장하며 네이티브 런타임은 저장하지 않는다. 재시작 후에는 CPU가 기본이고 `use_native_mechanics`로 명시적으로 다시 선택해야 한다.
- `CoupledSimulator.step`은 네이티브 접촉 이벤트의 상세 impulse를 아직 수신하지 못하므로 **일부만 적용되는 것을 방지하기 위해 실행 전 오류 처리**한다. 기존 CPU 결합 파이프라인은 변경되지 않는다.
- 새 `tests/test_native_runtime.py`, `tests/test_chrono_world_contract.py`는 실제 Chrono 대신 계약 백엔드와 PyChrono API 스텁으로 이중적분 방지, 힘·회전, topology 변경, 상태 검증, 지원 범위 차단을 검사한다. 이 결과를 실제 native 통과로 간주하지 않는다.
- `scripts/smoke_native_world.py`는 PyChrono가 설치된 환경에서 **실제** World 기반의 위치·속도·추가·삭제를 검사하는 선택적 검사. `run_validation.py`의 `native_world_chrono` 항목으로 자동 실행하거나 설치 부재 시 skipped 처리한다.

## 지원 한계와 마일스톤 판정

1. **실제 Chrono 엔진으로 World.advance를 구동하는 경로는 구현**, 다만 **구형·관절 없음**으로 제한. 본 실행 환경에는 PyChrono가 설치되지 않아 이 경로의 실제 API 동작은 **미검증**. 사용자의 PC 결과 ZIP에도 Chrono 미설치.
2. 임의 복셀 형상·복합 재료의 네이티브 메시 충돌 및 동적 재등록은 **아직 구현되지 않음**. 대신 그 장면을 구형 프록시로 대체하는 위험을 차단한다. 계약을 만족하는 외부 백엔드에서 topology 재생성 동작은 테스트함.
3. 네이티브 접촉점·충격량·마찰 이력, 거리를 유지하는 관절, native-CPU 에너지/운동량 동등성, 3D FEM 파괴 연계, 장기 GPU 성능은 미완성/미검증.
4. `GeometrySync`는 등록 트랜잭션을 위한 스냅샷 계약이며 네이티브 collider를 직접 생성하는 기능이 아니다. 지원되지 않는 조합은 정상 결과인 척하지 않고 오류로 처리한다.
5. 기존 **48개 엄격 최종 완료 항목은 이 업데이트만으로 충족 판정되지 않는다.** 특히 전문 역학 주경로의 모든 요구사항을 완료로 표시하지 않는다.

## 검증 명령

일반 실행: `uv run python scripts/run_validation.py`

PyChrono 설치 환경에서: `uv run --no-sync python scripts/smoke_native_world.py` (사용 중인 `uv` 가상환경에 `pychrono`가 설치되어 있어야 하며, Conda 설치판은 해당 Conda 환경에서 실행). 테스트 결과 ZIP의 `native_world_chrono` 항목을 반드시 확인.

## v0.16 로컬 전체 실행 결과

- 독립 CPU 환경: **229/229 pytest**, 기본 수치 11/11, 고급 수치 50/50, 자동 실행 15/15 통과.
- `verification_results/verification_results_20261108T034030Z.zip`: 15 pass, 0 fail/error/timeout, 4 skipped (3 기존 선택적 엔진과 새로운 `native_world_chrono`).
- 추가 13개 계약 테스트는 모사된 네이티브 백엔드/Chrono API를 대상으로 실행했으며 실물 라이브러리의 정확도나 ABI 호환성을 증명하지 않음.
