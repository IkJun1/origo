# v0.74 — 3D 온도장의 인접 지역 전도 (W04/T01 부분)

## 실제 구현

`systema.heat_boundary_transport.exchange_heat_region_boundaries(grids, duration_s)`는
`HeatField3D`가 소유한 3차원 온도·밀도·비열·열전도도를 직접 사용한다.
인접 지역의 X/Y 경계에서 일치하는 각 3D 셀 면을 찾아 열량을 동일 크기로 출금·입금한다.

```text
Q_face [J] = k_harmonic [W/(m K)] × dx [m] × dt [s] × (T_A - T_B) [K]
C_cell [J/K] = rho [kg/m³] × cp [J/(kg K)] × dx³ [m³]
ΔT_A = -Q_face/C_A , ΔT_B = +Q_face/C_B
```

모든 면을 동일한 초기 상태에서 계산하고, 양쪽 실제 셀에서 열량이 보존되도록 후보 배열에 적용한다.
전도율은 두 재료의 조화평균을 사용하며 이웃이 없는 청크 외곽은 단열 경계다.
명시적 전도 Courant 합계 `dt * Σ(G_face)/C_cell ≤ 0.95` 및 절대온도 양수성,
유한 수치, 전체 열에너지 합계, 격자 호환성, 재료 데이터 검사를 모두 통과해야 상태를 확정한다.
어느 지역이 실패하더라도 다른 지역의 현재 온도 배열은 수정되지 않는다.

## 재현·검증

```bash
uv run pytest -q tests/test_heat_boundary_transport.py
uv run python scripts/run_validation.py --profile quick
```

작은 셀의 정확한 전도 에너지 교환, 서로 다른 열용량/전도도,
실제 3D 면 주소, 방문 순서 독립성, 절연 지역, 불안정 dt 거부,
스냅샷/재시작, 100회 닫힌 지역의 에너지 일관성을 시험한다.

## 정확한 제약

이 열량은 고정 열용량을 가진 닫힌 지역 사이의 **감열 전도**이며,
복사/대류/상변화/화학종 엔탈피/기계적 마찰열은 자동으로 합산하지 않는다.
독립된 `HeatField3D` 소유자만 계산한다. `World`의 비활성 청크,
지역 기후/강수 상태, `ThermalNode` 등과의 자동 양방향 교환은 후속 개발 대상이다.
따라서 SA-1.0의 T01/W04/I01 최종 완료 게이트는 변경하지 않는다.
