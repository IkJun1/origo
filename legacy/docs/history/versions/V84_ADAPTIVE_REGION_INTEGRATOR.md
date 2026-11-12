# v0.84 — 청크 경계 CFL 적응형 물리 시간 적분 (W03/W04/F03/F04/T01 부분)

## 기능과 실제 보장

`ActiveRegionFieldWorld.advance(dt,adaptive_boundary=True,max_boundary_substeps=128)`는
기존 **실제** 지표수 `SurfaceWater`, 토양수 `SoilWaterGrid`, 3D 감열 `HeatField3D`,
3D 기체종 `GasSpeciesField3D`의 인접 지역 경계 교환을 하나의 후보 World와 함께 전진시킨다.
한 번의 경계 교환에서 CFL 또는 Courant 수치를 위반하면, 전체 후보를 원본에서 다시 만들어
요청한 월드 시간을 2, 4, 8, ...개의 동일 시간 간격으로 나눠 검증한다.
**에너지/물량 보존 오류나 잘못된 입력을 임의로 무시하지 않는다.**

각 소분할에서 `local_transport=True`일 때의 순서는
`내부 물리 반 스텝 → 인접 청크 경계 교환 → 내부 물리 반 스텝 → World 강체/사건 시간 전진`이다.
지역 내부 연산에는 2D 지표수 이동·토양 침투·2D 토양 확산·3D 열전도·3D 기체 수동 확산을 포함한다.
실패한 시도는 원본을 건드리지 않고 버린다. 전체 substep 성공 때만 World/물/열/기체를 함께 커밋한다.

`PagedRegionFieldWorld.advance`와 `DiskBackedRegionWorld.advance`에도 동일 스위치가 전달된다.
압축 청크가 있는 경우에도 계산에 필요한 물리 상태를 복원하여 전체 계산을 수행하고,
성공하면 다시 보관·원자적 디스크 저장한다. `cull_zero_flux=True`와
`adaptive_boundary=True`의 조합은 여러 소분할 동안의 0 유량이 보장되지 않으므로 거부한다.

## 정량·재현 증거

```bash
uv run pytest -q tests/test_adaptive_region_integrator.py
uv run python scripts/validate_adaptive_boundary.py
uv run python scripts/run_validation.py --profile quick
```

분석 대상은 양쪽 지역 공통 인터페이스의 2개 셀, 고정 해상도 1m,
수동 확산계수 1.1 m²/s, 총 시간 0.9초이다. 한 쌍의 농도·온도 차는
`Δ(t) = Δ(0) exp(-2Dt/dx²)`를 따라 감쇠하므로 2→4→8개 스텝의 수렴성을
열·포화도·기체 3영역에서 검증한다. 같은 시간 분할의 자동/수동 실행은 정확히 일치한다.
물·열·몰수의 총합은 폐쇄계 보존값과 비교한다. 지형 수면 CFL 위반 사례에서는
실패 전후 전체 CPU World·강체·모든 격자·시간 불변 및 재실행·디스크 재시작 동등성을 시험한다.

결과 보고서 `adaptive_boundary`의 `boundary_reports`는 **각 소분할별 실제 솔버 결과**이며,
최상위의 이전 `boundary` 항목은 **마지막 소분할의 결과**이므로 전체 구간 합계가 아니다.
`integrated_absolute_flux` 항목에는 각 소분할에서 실제 수송한 표면수[m³], 토양수[m³],
감열[J], 종별 기체[mol]의 **절대 수송량 합계**가 기록된다.
방향이 상쇄되는 순이동량이나 전역 에너지 생성으로 해석하지 않는다.

## 남은 게이트

이는 모든 물리 도메인에 대해 CFL을 만족하는 **명시적 시간 세분화**다.
실제 다중 해상도 청크 LOD, 물리 CPU/GPU 장시간 제한, Darcy–Richards 지하수,
3D 자유수면 압력장, 엔탈피 이동, 화학반응·동물 시간과의 강결합,
전량 네이티브 엔진 내부 상태 저장은 별도 미완료 작업이다.
적응에 따른 재시도는 최초 원본을 재복제하므로 최적 성능의 시간 스케줄러는 아니다.
최종 W03/W04/F03/F04/T01 승인 상태는 변경하지 않는다.
