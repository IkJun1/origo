# v0.76 — 3D 기체종의 활성 청크 경계 확산 (SA-1.0 W04/F04 일부)

`exchange_gas_region_boundaries(grids, duration_s)`는 인접 활성 지역의 실제
`GasSpeciesField3D.concentrations`에 존재하는 기체종 농도 [mol/m³]를 읽어
X/Y 공유 3D 셀 면마다 농도 구배에 비례하는 수동 확산량 [mol]을 계산한다.
이동 출발 셀에서 차감한 정확히 같은 몰수가 도착 셀에 추가된다.
이것은 기존 지역 scalar 이동 장부와 분리되어 있어 물량/몰수 이중 소유권을 만들지 않는다.

## 계산과 방호

```text
∆n_face [mol] = D_harmonic [m²/s] × dt [s] / dx² [m²]
                × (c_A-c_B) [mol/m³] × dx³ [m³]
```

- 각 경계 셀에서 `sum(D_face*dt/dx²) ≤ 0.9`를 요구한다.
- 모든 면을 동일한 이전 시점 상태에서 계산하며, 입력 딕셔너리 순서가 결과에 영향을 주지 않는다.
- 기체종별 몰수, 원소별 재고와 음수 농도 여부를 원자적 커밋 전에 검증한다.
- 인접 지역이 없을 때에는 무유량 경계, 확산계수 0이면 무이동이다.
- 잘못된 지역, 데이터, 격자 해상도, 중복 소유자, NaN/Inf, 불안정 시간은 원본을 변경하지 않고 거부한다.
- 저장/복원 후 동일 입력 시 동일 결과, 반복 120스텝 보존을 회귀 테스트한다.

## 검증

```bash
uv run pytest -q tests/test_gas_boundary_transport.py
uv run python scripts/validate_region_boundaries.py
uv run python scripts/run_validation.py --profile quick
```

수치 검증에는 인접한 두 영역의 `O2` 농도차가 이론적으로
`∆c(t)=∆c(0)·exp(-2Dt/dx²)`로 감쇠하는 소형 참조 문제가 포함되어
시간 간격 세분화에 따른 오차 감소도 계측한다.

## 미완성 범위

이것은 3D 격자의 **수동 분자 확산**이지 대류 이류, 압력·밀도·열 피드백,
기체종별 엔탈피 수송 및 반응·발열 강결합을 완료한 것이 아니다.
별도 기체 공간장과 World 휴면 지역 소유권까지 통합한 것도 아니다.
따라서 F04/W04/C03/T04/I01의 SA-1.0 최종 승인 게이트는 모두 미완료다.
