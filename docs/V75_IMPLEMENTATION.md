# v0.75 — CPU World의 단일 시계에서 활성 청크 3종 필드 실행 (SA-1.0 W03/W04/I01 일부)

## 확장된 실제 경로

`ActiveRegionFieldWorld`는 기존 권위 `World` 인스턴스와 활성 지역별
`SurfaceWater`, `SoilWaterGrid`, `HeatField3D`를 한 덩어리로 보관하고,
실행 시 `World.time` 및 기존 강체 역학을 함께 진행한다.

1. `to_dict`/`from_dict`를 이용해 **World + 물·열 필드 전체 후보 상태**를 만든다.
2. `exchange_active_region_fields`에서 인접 청크 간 물·열의 실제 저장량을 계산한다.
3. 기존 `World.advance`를 같은 후보에서 실행해 강체 물체를 물리적으로 이동시킨다.
4. 모든 계산·감사가 성공한 후에만 World 및 물·열 소유자를 함께 교체한다.
5. 어떤 단계에서든 오류가 발생하면 원본 World 시계 및 물리/물·열 상태가 불변이다.

스냅샷 형식 `version=1`은 기존 World 스냅샷과 활성 지역별 필드를 하나의 JSON으로 저장한다.
임시 파일로 쓴 후 원자적 파일 이름 변경으로 저장하며, 동일 상태에서 이어 실행할 수 있다.

## 통합 실행 및 자동 검증

```bash
uv run pytest -q tests/test_active_region_runtime.py
uv run python scripts/smoke_active_region_runtime.py
uv run python scripts/run_validation.py --profile full
```

`smoke_active_region_runtime.py`는 권위 World의 연속적인 실제 `TerrainHeightfield`로
접하는 2개의 128m 활성 청크에 각 2×2 수문 격자와 2×2×2 열 격자를 만들고,
낙하하는 강체를 배치해 CPU 시간 진행·청크 물/열 이동·총량 감사·저장 복원을 시험한다.
샘플의 격자 폭은 64m이므로 상세 수문·대류 모델이라 볼 수 없다.

## 미완성과 과학적 범위

- 단일 World 시계 사용은 검증하지만, 글로벌 활성/휴면/재활성화 자동 스케줄링은 아직 없다.
- 전문 네이티브 엔진 내부 상태 복제/원자적 롤백은 아직 미지원이며 해당 경로는 명확하게 거부한다.
- `Region.ecology.soil_water`와 `Region.groundwater_m` 등 레거시 지역 요약 변수는 새 보존 물량의 소유자가 아니다.
- 실제 수문은 포화도 확산/중력 수면 수송 축약 모델이며 Darcy-Richards/3D FSI 완성은 아니다.
- `World`와 `CoupledSimulator` 전체의 반응·잠열·대사·에너지 소유권 강결합은 여전히 미완성이다.
- 기존 최종 **W03/W04/F03/T01/I01** 게이트와 EXP 시나리오들은 모두 승인 대기 상태로 둔다.
