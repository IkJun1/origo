# v0.86 — 저장 가능한 3D MAC 유속장과 기체종의 유한체적 이류/확산 (F04 부분)

## 계산 및 실제 물리 상태

`GasSpeciesField3D(..., flow=IncompressibleMAC3D(...))`에 기존 MAC의
staggered face velocity `u`, `v`, `w` [m/s]를 저장할 수 있도록 연결했다.
유속장은 대상 기체의 실제 3D 농도 격자와 셀 크기가 같아야 하며,
모든 값이 유한하고 벽의 법선 유속이 0이고 국소 MAC 이산 발산이
`1e-7 s⁻¹`를 넘지 않는지 검증한다. 전달받은 외부 객체와 별도로
**유속장 자체를 복사**하여 다른 모듈이 뒤에서 수정해도 가스 계산이 바뀌지 않는다.

저장된 흐름은 `GasSpeciesField3D.to_dict()/from_dict()`에 함께 직렬화된다.
`ActiveRegionFieldWorld`, 압축된 지역, `DiskBackedRegionWorld`의
기존 동일 가스 소유자 경로에 포함되어 다시 불러온 뒤에도 동일하게 실행한다.

`integrate_local_region_fields(...)`는 지역의 GasSpeciesField3D에
저장된 flow가 있는 경우 **기존 `MAC.advect_density`의 보존적
donor-cell upwind 유한체적 이류 → 기존 Fickian 분자 확산**을 실행한다.
없으면 이전과 같이 분자 확산만 수행해 저장된 이전 세계와 호환된다.
모든 기체종의 몰수 보존, 비음수 및 유한성 검사를 마친 뒤에만
해당 기체종 묶음의 원본 농도 배열을 갱신한다. 한 종이라도
실패하면 그 지역의 다른 종도 변경하지 않는다.

## 적용 범위

- 3D 셀 내 O₂·CO₂ 등 지원되는 개별 기체종의 농도·몰수 상태는 실제 물리 소유자이다.
- MAC 유속장은 외부에서 계산·제공하고 저장되는 **일방향 입력**이다.
- 분자 확산과 이류의 순서는 1차 연산자 분할이므로 시간 오차가 남는다.
- 가스가 유속장에 역으로 가하는 밀도·점성·압력 변화를 풀지 않는다.
- 각 MAC 지역은 닫힌 벽 유동장이다. **청크 간 바람에 의한 이류는 아직 구현되지 않았고**
  청크 경계에는 기존 수동 분자 확산만 존재한다.
- 기체 반응·연소·잠열·대기 혼합층·강수 및 전지구 기상까지 결합한 것으로 주장하지 않는다.

## 해석해 및 단계별 테스트

```bash
uv run pytest -q tests/test_gas_mac_local_coupling.py
uv run python scripts/validate_gas_mac_local.py
uv run python scripts/run_validation.py --profile quick
```

2×2×2 닫힌 격자의 XY 소용돌이 속도는 4개의 셀을 따라 한 방향의
순환을 만든다. 이에 대한 분석적 연속시간 선형 시스템
`dc/dt = Qc, c(t) = exp(Qt)c(0)`을 독립적인 SciPy 행렬 지수 함수로 계산한다.
0.3 m/s, dx=1m, t=1s에서 4→8→16개 단계의 시간 오차 감소와
기체종별 몰수 폐쇄를 검증한다. 두 기체종 중 뒤의 종에서 오류가 나면
앞 종도 변경하지 않는 직접 장애주입, 디스크 체크포인트/재개도 시험한다.

이 기능은 W03/F04/I01의 부분 구현이며, 전체 3D 대기/다상 유동
및 기후로의 강결합이 검증되기 전에는 최종 게이트를 승인하지 않는다.
