# v0.81 — W02 이동 중 강체의 청크 소유권 보호

## 보장하는 범위

`PagedRegionFieldWorld`가 실제 CPU 강체 `World.mechanics.bodies`의 월드 위치를 읽어
128m 청크 인덱스를 판정한다. 이동 중인 강체를 보유한 등록 청크는 데이터를
강제로 압축·언로드할 수 없다.

- `transition(region, 'DORMANT'|'UNLOADED')`는 현재 강체가 있는 청크에 대해 거부한다.
- `advance(dt)`에서 스텝 시작 전 강체가 있는 청크를 ACTIVE로 승격한다.
- CPU 적분 결과 강체가 다른 청크로 이동했다면, **동일한 후보 실행 안에서**
  새 청크를 ACTIVE로 승격한 다음 원래의 지역 저장 정책을 복구한다.
- 경계 유량 0 판정으로 청크 계산을 생략하는 경우에도 강체가 있는 청크는
  보호 대상이며, 계산 생략 통계는 실제 생략한 청크 수만 보고한다.
- 전체 처리 실패 시 기존 물리 상태·시계·청크 정책은 그대로 남는다.

## 검증

```bash
uv run pytest -q tests/test_region_residency.py
uv run python scripts/validate_disk_region_store.py
uv run python scripts/run_validation.py --profile quick
```

이동하는 강체가 인접 128m 지역 경계를 실제로 건너는 시나리오와
이전 정책으로 언로드된 강체 위치를 다시 불러오는 시나리오를 검증한다.
전체 resident 참조 World와 저장·복원 상태가 동일한지도 검사한다.

## 범위 한계

보호되는 객체는 **CPU 강체 월드에 등록된 몸체**이며, 아직 독립된
동물의 경로·지형 편집 프로세스·전역 native 물리 엔진 내부 소유권을
모두 포함한 것은 아니다. 이 기능이 3D 역학·유체를 국소 LOD로
연산한다는 의미도 아니다. W02와 W04 최종 승인은 여전히 보류한다.
