# System A v0.13 — 고체 소멸 이후 에너지 소유권 및 잠열 연결 정리

**기준일:** 2026-11-08. 이 문서는 축약 연구 모델의 구현·회귀 검증 범위만 설명하며, 48개 최종 완료 기준을 줄이거나 충족했다고 주장하지 않는다.

## 사용자 PC ZIP 분석과 중요한 버전 차이

업로드된 `verification_results_20261108T023735Z.zip`은 **v0.11 / a537810b4009c96ecc759214bbcd5279e7d5f248**에서 만들어졌다. `environment.json`의 `git_commit` 및 `summary.json`/`pytest-junit.xml`로 확인했다. 당시 원격 `main`은 이미 **v0.12 / 79fdbf0d9daee944620ec1c9cc994c478c25cb9e**였다.

- 사용자 macOS ARM64, Python 3.13.5: pytest **169/169**, 기존 수치 **11/11**, 고급 **34/34**, 실행 작업 **11/11** 통과, 오류·타임아웃 **0**.
- 선택적 Chrono/Newton/Cantera **3개 미설치로 skipped**. 이번 ZIP은 v0.12의 Mac 검증을 의미하지 않는다.
- 추가 PC 버그는 확인되지 않았다. 다만 v0.12 코드 감사를 통해 **고체 소멸 시 에너지 장부/상변화 링크 상태를 잃는 문제**를 별도로 발견하고 수정했다.

## 발견된 문제와 수정

v0.12 `CoupledSimulator._chemical_step`은 응축상 잔여 질량이 `1e-12 kg` 이하이면 강체·열 노드·연결을 제거했다. `ReactiveObject`에 잔류 기체와 원소 장부는 남아 있었지만, `tracked_reactive_sensible_energy_j`와 `tracked_reactive_reference_energy_j`는 **활성 링크만** 순회했다. 따라서 고체 소멸 직후 남은 기체의 감열/기준 화학 에너지가 부분계 총계에서 누락됐다. `phase_water_links` 역시 삭제된 `ThermalNode`를 계속 참조할 수 있어 후속 `step`에서 `KeyError`가 발생할 수 있었다.

1. `RetiredReactiveEnergy`: 강체가 사라졌을 때 살아 있는 `ReactiveObject`의 기존 가스·화학 장부는 그대로 유지하며, 남은 감열 에너지와 원래 연결된 기체/열장, `PhaseWater` 소유 관계를 **수동형 소유권 기록**으로 보존한다. 소멸 후 화학 반응은 자동 지속되지 않는다.
2. `tracked_reactive_sensible_energy_j`, `tracked_reactive_reference_energy_j`, `tracked_reactive_thermochemical_energy_j`: 활성/퇴역 소유자 및 공유되는 장을 각각 중복 없이 합산. 종료된 물체에 연결된 잠열 저장소도 총계에 유지한다.
3. `reactive_energy_breakdown()`: 활성/퇴역 물체 감열, 기체장 감열, 물체/기체장 기준 화학에너지, 잠열 저장소 기여, 중복 제거된 추적 ID를 명시적으로 반환하는 감사용 API.
4. `phase_water_links`: 고체 소멸 시 더 이상 존재하지 않는 `ThermalNode`를 참조하지 않도록 제거한다. 해당 물 저장소의 엔탈피 자체는 남기며 퇴역 기록에 소유 관계를 기록한다. 이미 퇴역 소유자가 보유 중인 잠열 저장소의 중복 연결은 거절한다.
5. 반응 후 응축상과 가스가 **모두 0**이 되어 합산 열용량이 소멸하는 경우에는, 남은 감열을 노출된 공간 열장 셀로 이전하여 열을 잃지 않고 퇴역시킨다. 대응 공간이 없을 경우 임의로 에너지를 버리지 않고 오류로 알린다.
6. 결합 스냅샷 **v9**: `retired_reactive_energy` 추가. v1~v8 로더 지원. 퇴역 소유자·유량 필드·잠열 저장소 ID·에너지 값을 검증하고, `reference_energy_enabled`를 복구한다. 살아 있는 물체가 없는 저장 상태도 이어서 실행 가능하다.

## 검증

```bash
uv run python -m systema retirement-demo --out output/retirement_demo
uv run python scripts/run_validation.py
```

- CPU 컨테이너, 기존 패키지로 `PYTHONPATH=src uv run --no-project ...` 실행: **187/187 pytest** 통과(종전 181개 + 신규 6개).
- 기본 수치 검사 **11/11**, 고급 수치 검사 **42/42**(종전 38개 + 추가 4개).
- `retirement-demo`: 고체 삭제 시 잠열·화학 물질량·감열 장부 유지, 후속 계산/저장/복원 테스트. **질량·원소·열에너지 잔차 0 (이 기준 예제의 출력)**.
- 매우 큰 반응 시간의 유한 반응망에서 응축·기체 재고가 정확히 0이 되는 경우도 테스트. 전량 배출 뒤 남은 감열의 공간장 이전을 확인.
- 기존 v1~v8 로딩, 이전 기능 유지 및 저장·복원 회귀 검증. `run_validation.py` 전체 프로필에 신규 `retirement_demo` 추가.

## 중요 제한

- 퇴역 상태는 **기체의 이동/추가 반응이 없는 불활성 재고 기록**이지, 모든 화학 기체를 일반적인 자유 공간 객체로 전환하는 기능은 아니다. 새로운 소유권 재연결/재반응 정책은 향후 설계 필요.
- 고체 사라짐 판단의 `1e-12kg` 절대 임계값과 복셀 외형 줄임은 모델 편의 규칙이며 실제 재료 파괴/상변화 경계가 아니다.
- 저장된 에너지는 선택적으로 연동된 **국소** 열화학/융해 하위계만 포함한다. 방사열, 주변 공기와의 에너지 교환, 압력 일, 유체 기계에너지, 위치에너지, 실제 화학 표준 엔탈피 및 온도 의존 비열은 여전히 제외된다.
- 완전한 범용 물질/고체·기체·액체 상 변화, 기체 EOS/압축성/고충실 열화학, 강결합 다중물리와 네이티브 엔진은 검증/개발 과제로 남는다.
- 이번 PC ZIP의 소스 버전이 v0.11인 점 때문에 v0.12 및 v0.13 **Mac 결과는 아직 미검증**이다.
