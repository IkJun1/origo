# System A v0.79 — 활성 청크 내부의 실재 물량 수송과 Strang splitting (F03/T01/F04/W03/I01 부분)

## 새 로컬 계산

`systema.local_region_fields.integrate_local_region_fields`는 각 청크의 기존 물리 소유자를 복제한 후보에서
다음 네 가지를 계산하고 모든 분야의 보존량을 검사한 후에만 커밋한다.

1. `SurfaceWater.step(dt)` — 실제 지형과 수면 구배에 따른 2D 지표수의 닫힌 내부 유량.
2. `SoilWaterGrid.infiltrate(surface, dt)` 및 `lateral_diffusion(dt, dx)` — 기존 표면 수량의
   실제 토양 공극으로의 출금/입금, 내부 포화도 확산과 물량·공극 용량 검사.
3. `HeatField3D.step(dt)` — 동일 물리 셀의 3D 내부 전도 및 열용량에 따른 감열 보존.
4. `GasSpeciesField3D._diffuse(concentration, dt)` — 기존 기체종의 수동 3D 분자 확산과 몰수 보존.

모든 청크를 정렬된 순서로 처리하므로 등록·관찰 순서가 수치 결과를 바꾸지 않는다.
조합 전에 원본을 복제하고, 수량·감열·종별 몰수·비음수/공극 용량 및
지표수 중력 위치에너지의 비증가를 확인한다.
감소한 중력 위치에너지는 미해결 소산 진단값이며, **열로 입금했다고 주장하지 않는다**.

## World 시계와 경계 결합

`ActiveRegionFieldWorld.advance(dt, local_transport=True)`의 후보 실행 순서는

```text
각 활성 지역 내부 물리 dt/2
→ 인접 지역 경계 물/열/수동 기체 dt
→ 각 활성 지역 내부 물리 dt/2
→ 동일 후보에서 World.advance(dt)
→ 전체 원자적 커밋
```

각 로컬 단계는 해당 물리 솔버의 명시적 안정성 스텝 제한을 따르고,
경계 단계는 별도로 기존 CFL을 검사한다.
`local_transport`는 기존 API 호환을 위해 기본값 False다.
실패가 발생하면 월드 시계·강체·물·토양·열·기체 중 어느 원본도 변경하지 않는다.

`PagedRegionFieldWorld.advance(dt, local_transport=True)`는 모든 압축 지역을 잠시 로드해
지역 내부+경계 계산을 동일하게 수행하고 다시 보관한다. 0유량 culling은 함께 사용할 수 없으며
이 모드가 지역 내부 PDE를 계산하지 않는다고 가장하지 않는다.

## 테스트

```bash
uv run pytest -q tests/test_local_region_fields.py
uv run python scripts/validate_local_region_fields.py
uv run python scripts/smoke_local_region_runtime.py
uv run python scripts/run_validation.py --profile full
```

해석해가 있는 2-슬래브의 토양 포화도/열온도/산소 농도 차 감쇠를
`exp(-2Dt/dx²)`에 비교하고 시간 스텝을 5→10→20으로 세분화해 오차 감소를 검증한다.
실제 128m 지형 2청크+강체 실험에서도 저장 후 이어 실행과 닫힌 소유량을 확인한다.

## 과학적 한계

이것은 구별 가능한 **다중 솔버 참조의 연산자 분할**이며 고충실 CFD나
압력 기반 Darcy–Richards 수리지질 모형, 3D 자유수면, 전량 잠열,
재료-기체 엔탈피 강결합, 외부 기후 공급·일사 복사·침식·식생 대사까지 완료한 구조가 아니다.
단일 고해상도/저해상도 전역 솔버처럼 해석해서는 안 된다.
SA-1.0의 W02/W03/W04/F03/F04/T01/I01 및 통합 EXP 완료 표시는 계속 보류한다.
