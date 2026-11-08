# v0.82 — W04 강체의 청크 경계 통과를 기록하는 결정론적 사건 로그

## 구현 범위

CPU 강체가 기존 `World.advance(seconds, physics_step=...)`를 통해 이동할 때
매 적분 서브스텝 전후의 실제 `World.chunk_of(body.position)`을 비교한다.
서로 다른 논리 지역(128m)으로 변한 경우 다음 정보를 영속 `World.log`에 저장한다.

- 사건 타입: `body_region_transition`, 실물 강체의 영속 ID `body_id`
- `from_region`, `to_region`: 동일한 0~63 좌표의 출발/도착 청크
- `observed_interval_start_s`, `observed_interval_end_s`: 관측된 서브스텝 시간 구간
- `time_precision='physics_substep_bracket'`: 실제 연속시간 경계 통과 시각은 미계산

독립 강체 사건은 같은 서브스텝 내 ID 정렬 순서로 기록한다.
사건 로그는 전체 성공한 `World.advance()`의 마지막에만 확정하며,
저장 후 다시 로딩해 이어 실행해도 같은 본문을 보유한다.
현재 CPU World wrapper와 디스크 원자적 체크포인트에서도 해당 로그가 그대로 유지된다.

## 검증

```bash
uv run pytest -q tests/test_world_region_crossing_events.py
uv run pytest -q tests/test_region_residency.py
uv run python scripts/validate_disk_region_store.py
uv run python scripts/run_validation.py --profile quick
```

경계 통과 / 비통과 / 대각선 통과 / 두 강체 등록 순서 변경 / 저장 후 이어 실행 /
비정상 시간과 fast-background 거부를 테스트한다. 디스크 기반 6청크 실험에서도
실제 이동한 강체가 압축 목적지 청크를 ACTIVE로 만들고, 동일 사건이 월드 로그에 남는지 검증한다.

## 엄격한 한계

- 시간은 **적분 서브스텝으로 둘러싼 구간**이지 연속 시간의 정확한 교차 시점(TOI)이 아니다.
- 한 서브스텝에서 여러 청크를 뛰어넘으면 중간 청크를 모두 통과했다고 증명하지 않는다.
- 출발 또는 도착 위치가 논리 월드 바깥이면 정확한 경계 소유권 이전을 지원하지 않는다.
- `step_mechanics()`를 World 시간 없이 단독 호출하는 경로에는 이 로그가 자동 추가되지 않는다.
- 자체 동물 제어기, 유체 물질/병원체/화재 전파의 실제 인과 사건은 아직 별도 모델이다.
- 직렬화 불가능한 네이티브 엔진 전체 롤백도 완료하지 않았다.

따라서 SA-1.0 W04/W03/W02의 최종 승인 조건은 여전히 미완료이고,
이번 항목은 **강체 이동에 한정된 부분 구현**으로만 기록한다.
