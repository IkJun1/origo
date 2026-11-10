# v0.85 — 실제 경계 물·열·기체 유량의 방향/시간 원장 (W04 부분)

## 구현

4개 기존의 실제 셀 기반 경계 솔버가 `trace_faces=True`인 경우에만
실제로 계산하여 승인한 유량을 **출발 청크 → 도착 청크별**로 집계한다.

- `surface_boundary_transport.py`: 실제 donor-limited 지표수 [m³]
- `soil_boundary_transport.py`: 포화도·공극 용량을 고려한 실제 토양수 [m³]
- `heat_boundary_transport.py`: 양/음의 3D 면 열전도 방향을 구별한 열에너지 [J]
- `gas_boundary_transport.py`: O₂·CO₂ 등 실제 등록 기체종별 양/음의 3D 면 수동 확산 [mol]

같은 경계에서 서로 반대 방향의 셀 유량이 동시에 발생할 수 있으므로
지역 간 **순이동량** 대신 실제 방향별 양의 이동량을 각각 보존한다.
경계 솔버가 만든 유량만을 모아 보고하며 새 물질 재고나 이중 원장을 생성하지 않는다.
`active_region_fields.py`는 원자적 커밋 전 실제 솔버의 전송 총량과
방향별 레코드 합계를 각각 비교하여 일치하지 않으면 전체 후보를 거부한다.

`ActiveRegionFieldWorld.advance(dt, trace_face_ledger=True)`는
승인된 면 전송마다 다음 형태의 이벤트를 **권위 World.log**에 기록한다.

```json
{
  "type": "regional_flux_transfer",
  "domain": "gas_species",
  "resource": "O2",
  "source_region": [0, 0],
  "target_region": [1, 0],
  "quantity": 0.02,
  "unit": "mol",
  "observed_interval_start_s": 0.0,
  "observed_interval_end_s": 0.1,
  "time_precision": "world_substep_bracket",
  "derived_from": "authoritative_conservative_face_solver"
}
```

위 숫자는 형식 예시이며 실제 계산·테스트 값의 대용이 아니다.
한 사건은 World 서브스텝 **시간 구간에서 계산된 실제 교환량**이고
연속시간에서 액적/분자 한 개가 움직인 정확한 사건 시각을 계산한 것은 아니다.
같은 방향·물질·청크 쌍의 여러 물리 셀은 하나의 집계 이벤트로 합쳐진다.
한 물리 스텝에서 저장할 이벤트는 최대 2048개다. 초과하면 후보를 폐기하고
유저에게 오류를 반환한다. 모든 전송 로그는 체크포인트로 영속화된다.

## 적응형 월드 시간과 결합

`adaptive_boundary=True`에서는 각 소분할의 이벤트 시간이 별도로 기록된다.
나중에 CFL 오류로 더 작은 스텝으로 재시도하는 동안 생성된 실패 후보의 로그는
권위 World에 도달하지 않는다. `PagedRegionFieldWorld`와
`DiskBackedRegionWorld`도 같은 opt-in 스위치를 전달한다.
디스크에 기록한 월드를 재시작할 때 레코드 전체가 재생된다.

## 회귀/정량 실험

```bash
uv run pytest -q tests/test_region_flux_journal.py
uv run python scripts/validate_region_flux_journal.py
uv run python scripts/run_validation.py --profile quick
```

4개의 지역에서 양방향 지표수·토양수·열·O₂·CO₂의 실제 이동이
기존 물량·감열·종별 몰수를 보존하는지 검사한다.
진단은 시각적 추측이 아니라 실제 솔버가 승인한 제한된 면 전송량을 합친 것이다.
다른 청크 방문·저장/재시작·적응형 시간 분할과의 동일성,
잘못된 입력/실패에 따른 권위 물리·로그 원본 불변을 테스트한다.

## 아직 해결되지 않은 범위

이 레코드는 경계의 **수동 확산/한정 수문/전도**에 한정된다.
실제 전염·화재·동물의 복합 이동, 3D 난류/압력/엔탈피/화학 반응의
강결합, 실제 out-of-core 다중률 전역 정합, 전체 세계의 완전한
사건 소유권 원장은 아니다. 그래서 W04/F03/F04/T01의 **최종 승인 조건은 미충족**이다.
