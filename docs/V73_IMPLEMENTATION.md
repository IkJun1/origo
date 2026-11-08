# v0.73 — 실제 물 소유자를 통한 청크 경계 유량 (SA-1.0 W04/F03 부분 구현)

## 범위

인접 활성 청크가 각자 소유한 `SoilWaterGrid.water_m3`와 `SurfaceWater.depth` 사이에 한정하여
청크 경계를 통과하는 실제 보존형 수송을 구현한다. 기존 `RegionalFluxLedger`에는
동일 물량을 다시 입금하지 않는다. 수송 장부는 여기서 파생된 진단값이며 별도의 물 소유자가 아니다.

### 1. 토양수 경계

- `systema.soil_boundary_transport.exchange_soil_region_boundaries`
- 기존 `SoilWaterGrid.lateral_diffusion`과 일치하는 **포화도 구배 기반** 수평 확산 참조.
- 경계 물량: ΔV = D_harmonic * dt / dx² * min(cap_A, cap_B) * (s_A - s_B).
- 물량 [m³], D [m²/s], dt [s], 격자폭 dx [m], 포화도 s [-].
- 같은 면에 대해 반대 부호의 물량을 두 실제 셀에만 반영. 같은 저장소의 이중 등록 금지.
- 경계 누적 Courant <=0.9, 유한 수량, 비음수/유한 공극 용량, 도착 셀 공간 제한을 사전 검증.
- 방문·등록 순서와 무관한 동시 계산, 오류 시 모든 청크 원본 보존, 스냅샷 재시작 재현.

### 2. 지표수 경계

- `systema.surface_boundary_transport.exchange_surface_region_boundaries`
- 기존 `SurfaceWater.step`과 호환되는 **중력 수면 높이** 기준 weir-like 근사.
- 수면 = 지형 고도 + 수심 [m]; |Q| = c * dx * sqrt(2*g*|Δhead|) * |Δhead| [m³/s].
- 경계면 q의 부호는 상대 수면 높이로 결정하며, 모든 face를 초기 상태에서 동시에 계산.
- 공통 물리 셀폭·타일 형상 요구, 건조 도너의 출금 제한, 닫힌 영역 물 총량 보존.
- 경계 수면 구배의 명시적 안정성: 각 셀의 Σ(c·sqrt(2g|Δhead|)·dt/dx) ≤ 0.45.
- 밀도와 지형·수심을 이용한 중력 위치에너지 ρg A (bed·h+h²/2)를 전후 계산하며 인위적 에너지 증가를 거부한다.
- 감소한 중력 위치에너지는 **미해결 소산 진단값**이다. 열 소유자에게 자동으로 입금했다고 주장하지 않는다.
- 실제 `SurfaceWater.depth`만 갱신한다. 지역 원장/이벤트에는 이중 재고를 만들지 않는다.

### 3. 결합된 두 물 소유자

- `systema.active_region_water.exchange_active_region_water`
- SurfaceWater와 SoilWaterGrid가 동일한 활성 청크/격자에 위치하는지 검사.
- 양쪽 솔버를 **복제된 후보 상태**에서 실행하고, 수면/토양/대기 재고 합계를 검증한 후 함께 커밋.
- 한쪽 솔버의 CFL, 격자 부정합, NaN 등 오류 발생 시 **두 도메인 원본 전부 불변**.
- 대기 저장량은 확인만 하고 변경하지 않으며 표면-토양 **침투**는 기존 국소 수문 솔버가 담당.

## 실행

```python
from systema.active_region_water import exchange_active_region_water

# surface_tiles: {(x,y): SurfaceWater}; soil_tiles: {(x,y): SoilWaterGrid}
summary = exchange_active_region_water(surface_tiles, soil_tiles, duration_s=1.0)
```

```bash
uv run pytest -q tests/test_soil_boundary_transport.py tests/test_surface_boundary_transport.py tests/test_active_region_water.py
uv run python scripts/run_validation.py --profile quick
```

## 검증 조건과 제약

이 구현은 **활성 지역들이 명시적으로 이미 생성되어 있을 때에만** 실행한다.
휴면 청크 재활성화·경계 계보·시간 스케줄링·지역 규모 3D 지하수 압력해석은 미완성이다.
토양의 `hydraulic_diffusivity`는 참조용 포화도 확산 계수이며 **Darcy/Richards 수리전도도와 동일하지 않다**.
수면 유량도 보존형 물량 수송 근사이며 3D 운동량/난류/자유수면 Navier–Stokes 모델이 아니다.
또한 아직 전역 `World.Region.groundwater_m`의 소유권을 이전하지 않는다. 물리 범위가 서로
다르므로 임의의 매핑으로 통합하지 않는다.

전체 월드 `W04`, 수문 `F03`, 다중 솔버 `I01`의 SA-1.0 완료 기준에는
청크 로딩·시간 인과성·지하수 압력/실측 보정·장기 수렴 실험 등이 더 필요하므로 **최종 승인하지 않는다**.

새 기능에는 닫힌 총량, 인접·비인접 경계, 지형 높이차, 비동일 투수확산도,
해상도·타일 불일치, CFL, 원자적 실패 롤백, 스냅샷 재현 및 반복 수치 안정성 테스트가 포함된다.
완료 주장은 반드시 해당 커밋의 CI 보고서와 함께 확인한다.
