# v0.77 — 활성 지역 물·열·수동 기체 4종 소유권의 원자적 World 실행

## CPU 실행 범위

`exchange_active_region_fields(surface, soil, heat, duration_s=dt, gas_grids=gas)`는
기존의 실제 지표수·토양수·3D 감열장에 선택적으로 기체종 `GasSpeciesField3D`를 연결한다.
네 번째 소유자의 실제 몰수는 수동 확산으로 경계를 이동하고 종별로 출금/입금이 일치한다.
위치/격자폭/셀 차원 및 원본 객체 중복 소유권을 검증하며, 어느 단계든 실패하면 네 도메인 전체를 폐기한다.

`ActiveRegionFieldWorld`는 가상 `World.time`과 CPU 강체 적분기를 포함하여 동일한 후보에서 실행한다.
기체장을 연결한 경우 스냅샷은 `version=2`이고, 기체장이 없으면 기존 `version=1`을 보존한다.
기존 v1 저장은 그대로 읽으며 v2 저장은 네 개 필드와 모든 기체종 재고를 포함한다.
실제 지형과 낙하 강체, 2개의 128m 청크(각 수면/토양 2×2, 열/기체 2×2×2)를 사용하는
`scripts/smoke_active_region_runtime.py`를 full 검증에서 실행한다.

## 검증

```bash
uv run pytest -q tests/test_gas_boundary_transport.py tests/test_active_region_fields.py tests/test_active_region_runtime.py
uv run python scripts/validate_region_boundaries.py
uv run python scripts/run_validation.py --profile full
```

## 과학적 한계

- 기체는 **수동 확산**이고, 그에 동반되는 감열·형성 엔탈피, 유체 압력/속도 및 밀도 변화는 아직 결합하지 않았다.
- 세계 대기 장과 Region의 요약 기후·동물·화학 반응이 실제로 전부 연동된 것은 아니다.
- 에너지와 물질 전체 전역 보존은 제한된 소유자에 대해서만 검증된다.
- 실측 물성·3D CFD·Darcy/Richards·비활성 청크 로딩·네이티브 엔진 원자 롤백은 미완성.
- 정식 SA-1.0 W04/F04/T01/I01/I04/EXP 기준은 여전히 승인 대기다.
