# v0.2 기술 설계/수치 방법 및 다음 구현 작업

## 계산 상태 소유권

- `World`가 시간/강체 상태/지형-지역 시간/3D 복셀 형상/반응 전반의 기준 ID를 보유합니다.
- `CoupledSimulator`가 열노드, 지역 3D 필드, 반응물체 및 미시 시각-음향 연계의 실행 일정을 관리합니다. 국소 필드는 기존 물리 모델을 교체하지 않고 필요할 때 추가로 활성화됩니다.
- `HeatField3D`는 셀별 rho, cp, T, k와 dx를 저장합니다. 단열 외벽과 조화평균 면 열전도율을 사용합니다. 전도에서 두 셀에 정확히 반대 부호의 열량을 적용하므로 반올림 오차 외 총에너지 보존.
- `IncompressibleMAC3D`는 면 중심 속도 u/v/w, 압력 셀 중앙 위치를 사용합니다. `step()`은 semi-Lagrangian 이류, 명시적 점성, 가속도, Poisson pressure projection을 호출합니다. 무유입 폐쇄 벽과 일정 밀도 한정. 이류가 운동량을 수치적으로 소산할 수 있으므로 고정밀 CFD로 오인하면 안 됩니다.
- `ElectrostaticField3D`는 고정 전극 전압, 자유 전하 밀도, 전기 유전율과 절연 외벽으로 `-div(eps grad(phi))=rho` 해석합니다. 고정 전극이 없는 계는 영공간 특이점을 막기 위해 거부합니다.
- `DamageableTetMesh`는 기존 선형 탄성 요소에 `(1-d)^2` 강성 스케일과 비가역 임계응력 손상을 적용합니다. 파괴된 요소가 만든 공극과 새 표면의 실제 재메시는 **추가 구현이 필요**합니다. 소성·동적 균열 유도와 다릅니다.
- `ReactiveObject`는 화학 `Mixture`의 기체/응집체 재고를 하나의 보존 계정으로 다룹니다. 기체의 총질량은 객체의 강체 질량에 포함하지 않으며, 고체 질량만 구조물의 질량으로 반영합니다. 외형은 경계 복셀의 일정 비율을 제거하는 **축약 모델**이므로 연소 전선 계산이 아닙니다.
- `RegionalFluxLedger`는 계산된 이동량을 모두 두 번씩 기록하는 대신, 단일 트랜잭션에서 출발 지역의 차감·도착 지역의 가산을 함께 처리합니다. 수문·생태 모델이 실제 이동량을 계산해 주어야 하며, 현재는 자동 계산하지 않습니다.

## 전문 엔진 연결의 실제 계약

1. `mesh_interchange.export_engine_scene`이 메시를 로컬 좌표로 내보내고 COM/관성·질량·회전·속도·revision을 JSON에 기록합니다. 외부 엔진은 mesh collision shapes 지원, 오목 메시 처리, 질량 관성 정합, 충돌 안정성 등을 확인해야 합니다.
2. 물체 분리/생성 시에는 하나의 기준 월드 상태에서 새 메시/동역학 개체를 만들고 이전 상태를 안전하게 해제합니다. 외부 엔진과 CPU 참조 솔버가 같은 rigid body를 이중으로 적분하지 않도록 보장해야 합니다.
3. `external_coupling.PreciceCoupler`는 공식 Python `Participant` API를 따릅니다. 읽기·쓰기 메쉬와 데이터 이름은 실제 `precice-config.xml`과 일치해야 하고, 파트너 솔버가 별도 실행 중이어야 합니다. 암시적 결합에는 **깊은 상태 checkpoint/rollback**이 필수입니다.
4. `external_coupling.CanteraClosedGas`는 외부 반응기 기구 파일을 불러와 닫힌 기상 반응기의 과도 계산을 실행합니다. 고체 원소/반응을 직접 계산하는 확장은 별도 화학 기구·다상성 장 처리가 필요합니다.
5. 외부 라이브러리 설치가 가능한 GPU 머신에서는 `scripts/smoke_optional_backends.py --backend {chrono,newton,cantera}`로 실제 API 접근을 재현합니다. 이것들은 실제 설치·런타임 동작 시점에서만 'native verified'로 변경할 수 있습니다. preCICE는 실제 **두 개 파트너 및 XML 구성**이 필요하므로 mock test만으로 실물 동작이 입증되지 않습니다.

## 원본 문서 확인

- Newton collision pipeline / ModelBuilder: https://newton-physics.github.io/newton/stable/concepts/collisions.html
- preCICE Python Participant API: https://api.precice.org/python/latest/
- preCICE checkpoint and steering: https://precice.org/docs/couple-your-code/step-by-step/steering-methods/
- Cantera Python reactor overview: https://cantera.org/stable/python/zerodim.html
- Chrono docs: https://api.projectchrono.org/

## 구현 우선순위 (요구사항 축소 아님)

1. **동적 임의 형상 접촉:** 외부 엔진에서 삼각형/볼륨 메쉬 콜라이더를 실제 재등록하고, COM 및 관성텐서·접촉 안정성을 검증.
2. **다중물리 강결합:** 반응 전선, 열계면, 기체·유체 이동, 에너지/질량/운동량을 커플링 잔차까지 맞추는 보존형 솔버.
3. **고충실 파괴:** FEM/MPM/Peridynamics/XFEM 중 실제 재료별 균열 경로와 동적 재메시를 연계; 현재 요소 소거를 실제 파괴로 오인 금지.
4. **영역 간 실제 PDE/시계 연결:** 사건의 도달시간 모델에 물·열·토사 등의 경계 유량, 기후·생태·질병의 실제 행렬·ODE 상태를 물리적으로 결합.
5. **생물 신체/감각:** 종별 근골격·근육·조직·손상·성대·귀 모델 및 가상 인간 신체 System B와 공통 접촉 인터페이스.
6. **장기 실험 처리량:** 국소 FEM/CFD CUDA 가속, 정밀 영역 분리, 바이너리 체크포인트, 능동 청크 우선 큐와 리플레이.

## 재현 명령

```bash
python -m pip install -e '.[test,visualize]'
python -m pytest -q
python scripts/validate_numeric.py
python scripts/validate_advanced_numeric.py
python -m systema advanced-demo
python -m systema export-engine
python -m systema scenarios
```

**학술적 경고:** 본 코드는 사람/동물의 생존·손상이나 현실의 건축·재료·화재·감염 위험을 예측하는 검증된 해석 프로그램이 아닙니다. 물성/접촉/반응 파라미터는 연구용 초기값입니다.
