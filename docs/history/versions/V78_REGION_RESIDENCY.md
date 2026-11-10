# System A v0.78 — 네 상태 청크 소유권과 엄격한 0-유량 계산 생략 (SA-1.0 W02 일부)

## 구현

`systema.region_residency.PagedRegionFieldWorld`는 `ActiveRegionFieldWorld`의 실제 물리 소유자를 유지하면서 각 청크에
`ACTIVE` / `BACKGROUND` / `DORMANT` / `UNLOADED`의 상태를 부여한다.
`ACTIVE`/`BACKGROUND`는 현존 NumPy 배열에 저장된다. 후자의 연산 해상도는 아직 ACTIVE와 같다.
`DORMANT`/`UNLOADED`는 물·토양·열·선택적 기체종 필드를 zlib/JSON 압축하여 보관하고 NumPy 원본을 제거한다.
이 두 모드는 모두 메모리 내 압축 데이터이므로 외부 저장 장치에서 스트리밍되는 엄밀한 out-of-core UNLOADED는 아니다.
한 개 이상의 청크를 실제 배열 상태로 유지해야 하는 안전 제약도 있다.

해당 배열의 보존적 원본 소유권은 다른 장부로 복제되지 않는다.
압축 파일의 SHA-256, 원문 byte 길이, 압축 타입, `World.time` 기준 epoch를 검증한 뒤에만 복원한다.
상태 변화는 시간을 진행하지 않으며 메모리 상의 표상/상주 상태만 변경한다.
잘못된 체크섬이나 오래된 epoch의 복원을 거부한다.

## 물리 정확성: 기본 full calculation

매 `advance()` 호출은 모든 archive를 후보에 재구축한 후 경계 수송·월드 시간을 실행하고
기존 정책에 따라 다시 압축한다. 따라서 **계산 중 최대 메모리** 및 CPU 부하가 전체 청크에 비례하며
자율적인 다중해상도/배경 수문/기후 솔버는 구현되지 않았다. 반면 비활성 청크를 얼려
예상치 못한 물질/에너지 손실이 생기는 오류는 피할 수 있다.

## 선택적 0-유량 culling

`advance(seconds, cull_zero_flux=True)`는 내부 물리 이동이 비활성인 **경계 전용 참조 모드**에서만 사용한다.
토양수 포화도, 수면 높이, 3D 열온도, 추적 기체 농도의 공통 면 차이가 모두 정확히 0일 때만
해당 압축 청크의 그 스텝 경계 계산을 생략할 수 있다. 계산 생략 전에는 더 엄격한 안정성 상한을 검토하고,
해석 도중 변동 가능성이 있는 면이 발견되면 관련 청크를 다시 배열로 불러온다.
오류·시간 불안정·불확실한 경계는 기본 전체 계산으로 복귀한다.
다음 스텝에 경계 유량이 생기는 경우 반드시 다시 계산에 포함한다.
지역 전체의 물·감열·기체 몰수를 **상주 + 압축 청크 전체**에서 수집하여 전후 감사한다.
부분 경계 계산의 로그는 영역 전체 유량이 아니므로 보고서에 `materialized-region-subset`으로 식별한다.

**중요:** `local_transport=True`일 때에는 내부의 공간 분산이 경계 구배를 새로 만들 수 있어
`cull_zero_flux=True`와의 병용을 명시적으로 거부한다. 내부 수문/열/기체를 활성화하면
모든 청크를 계산하며 필요한 계산을 숨기지 않는다.

## 관찰자 기반 정책

`set_focus_residency([(x_m,y_m,z_m)], active_radius_chunks=0, background_radius_chunks=1,
dormant_radius_chunks=3)`은 전역 128m 청크 좌표에서 Chebyshev 거리를 계산한다.
관찰자에 가까운 청크부터 상태를 정하고, 기존 등록된 역학 강체가 있는 지역은 ACTIVE로 보호한다.
복원은 이전 청크를 보관하기 전에 이루어져 임시로 상주 청크가 0개가 되는 일을 방지한다.
변경 전체는 후보 상태에서 수행되어 실패하면 이전 정책과 물리 상태가 그대로 유지된다.

## 증거와 남은 W02 요건

```bash
uv run pytest -q tests/test_region_residency.py
uv run python scripts/validate_region_residency.py
uv run python scripts/run_validation.py --profile quick
```

12청크/여러 방문 순서/저장 재시작/오류 복원 및 0유량 수치 참조를 검증한다.
하지만 위의 성과는 **W02 최종 승인**이 아니다. 미충족 조건은 실제 multirate ACTIVE/BACKGROUND/DORMANT
수문·기후·생태 모델, out-of-core 저장 매체 연동, 장기 메모리/CPU 상한,
미활성 청크 물리 경계의 장기 수렴 및 실측 검증이다.
