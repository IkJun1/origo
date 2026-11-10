# System A 수치·물리 모델 근거와 유효 범위

계산식과 적용 범위를 적는다. 실측 교정이나 학술 검증을 대신하지 않는다. 물성 수치는 대부분 참고 크기이며 실측 교정되지 않았다.
새 정량 시험은 실행 **전에** 7절에 조건·임계값을 적고, 실행 후 결과를 같은 줄에 붙인다. 임계값은 결과를 보고 완화하지 않는다.

## 1. 고전역학

- 준암시적 Euler: `v[n+1]=v[n]+a[n]dt`, `x[n+1]=x[n]+v[n+1]dt`. 단위 쿼터니언 자세 적분.
- 법선 임펄스: `j_n = -(1+e)v_n / [1/m_A+1/m_B + (r_A×n)ᵀI_A⁻¹(r_A×n) + (r_B×n)ᵀI_B⁻¹(r_B×n)]`, 분리 중이면 0. Coulomb 마찰 `|J_t| ≤ μJ_n`.
- e와 μ는 모든 강체 접촉 경로(지면·지형·복셀·구·CCD)가 `materials.contact_coefficients(재료A, 재료B)`에서 가져온다. μ는 문헌 표에 있는 쌍(금속·유리·목재 일부)만 출처가 있고 나머지는 두 재료 공칭값 중 작은 값(unsourced). e는 출처가 없어 0.12 하나다(unsourced, 속도 의존 없음).
- 구 관성 `I=(2/5)mr²`. 복셀 물체는 셀 질량 균등 분배, COM `Σm_i x_i/M`, 관성은 평행축 정리 + 정육면체 자기 관성 `m_i pitch²/6·I`. `I_world = R I_local Rᵀ`, `ω' = ω + Δt I_world⁻¹τ`.
- 복셀 narrowphase: cube/sphere 최근접점, cube/cube 15축 SAT + cKDTree 후보, 회전 cube의 지면 투영. 쌍당 대표 접점 하나. 침투 위치 보정은 에너지·각운동량 보존을 보장하지 않는다.
- 거리 관절은 Hooke/점성 compliance `F=k(L-L0)+c·v_rel`(정확한 구속 아님). 그리퍼 감쇠는 두 앵커를 잇는 선 방향으로만 투영해 고립계 각운동량을 보존한다.
- 외력 `Body.force/torque`는 한 번의 `step(dt, substeps=N)` 전체에 걸쳐 유지되고 호출 끝에 소비된다. 관절력은 서브스텝마다 재계산한다.
- Broadphase: x축 sweep-and-prune + YZ AABB. 고밀도에서 최악 O(N²).
- CCD는 구 전용 사건 기반(`continuous_collisions.py`). 임의 볼록/비볼록 CCD와 다중 접점 안정화는 없다.
- 네이티브 경로: 스텝마다 적분기 하나. native 위치·속도·자세·각속도를 완전성·유한성·쿼터니언 길이로 검사한 뒤 교체하고, 외력은 성공 후에만 소비한다. 형상·질량·관성·외부 강체 상태·중력/지면이 바뀌면 백엔드를 재구성한다. Chrono 접촉 콜백의 `react_forces`는 접촉 평면 좌표계의 반력이며 CPU `Contact.impulse`[N·s]와 같은 것으로 취급하지 않는다(관찰 전용). Chrono `ChLinkTSDA`는 연성 스프링/댐퍼다.

## 2. 고체·재료

**정적 사면체 FEM (`fem.py`, `fracture_fem.py`)**
- 선형 등방 소변형 `σ = Dε`, `K_e = V_e BᵀDB`. 정육면체당 6 Tet, 희소 선형 시스템.
- 균열 후보: 최대 인장 주응력 > `tensile_strength` 요소의 손상/비활성화. 대변형·소성·실제 crack front·동적 재메시는 없다.
- `FEMResult.reaction_forces`: 고정 자유도의 `K·u - f`[N], 자유 노드는 0. 지지 반력이며 접촉 충격량이 아니다.
- `surface_point_forces`: 활성 외부 삼각면의 barycentric 형상함수 `F_i = N_i F`. 합력·원점 모멘트를 1e-10 N / N·m 안으로 검사하고 내부 면·영역 밖 점은 거부한다.
- 거친 선형 사면체는 굽힘에서 과도하게 강하다(7절 B1/B2). 축방향 패치 통과로 굽힘 정확도를 추론하지 않는다.

**동적 사면체 FEM (`dynamic_fem.py`)**
- `M ü + K u = f`, 집중 질량 `m_i = ρ Σ_e V_e/4`, velocity Verlet.
- 안정 조건: 사전 Gershgorin 상한으로 `dt ≤ 1.6/√(max row sum |M^-1/2 K_ff M^-1/2|)`. 주변형률 절댓값 ≤ `max_strain`(기본 0.08), 뒤집힌 Tet 거부. 위반 시 상태를 바꾸지 않고 거부한다.
- 에너지: `T = ½Σm_i|v_i|²`, `U = ½uᵀKu`, `W_force = ∫f·du`(스텝 내 상수 외력의 정확한 구간 일), 충격량 일 = `T_after - T_before`. `Δ(T+U) - W_force`는 부호 있는 적분 오차로 기록할 뿐 열·파괴 에너지로 보지 않는다.
- 고정 지지가 있으면 `linear_momentum_n_s`는 보존되지 않을 수 있다(지지 반작용).
- World 결합 시 FEM 적분은 각 고체의 `max_dt_s`로 독립 미소 스텝을 고르고, 50,000회를 넘으면 거부한다.

**복셀·표면 가공 (`geometry.py`, `surface.py`)**
- 질량 = Σ 재료별 `density × pitch³`. `effective_mass_kg`가 있으면 모든 셀에 같은 비율을 곱한다(셀별 밀도 변화 없음).
- 연결 성분 분리 시 원래 강체 속도장을 각 파편 COM에서 샘플링해 총 선운동량을 보존한다.
- 손상 판정 `effective_work ≥ Gc × 추정 파단 면적`(응력 기반 균열 아님).
- 마모 상한 `V_removed = contact_work × specific_wear × min(1, tool_hardness/target_hardness)`, 영역 가용 부피로 절단. `specific_wear`는 실측 보정되지 않았다.
- `SurfaceWearField`는 mm급 2.5D 높이장. 3D 단면·언더컷은 없다. 결과는 격자 해상도에 의존한다.

## 3. 유체·수문

- 지표수(`fluids.py`): 수면 차에 따른 weir형 면 유량, donor 셀 가용량으로 제한, 반대 부호 적용으로 닫힌 격자 체적 보존. Navier–Stokes·파동 운동량 PDE가 아닌 수문 근사.
- 부력: `F_b = ρ_w g V_sub`. 구 부분 침수 `πh²(r - h/3)`, 회전 cube는 Z 투영 반높이로 선형 보간, 완전 침수는 `Σ pitch³`. 수면 변화·운동량 교환이 없는 일방향 정수압.
- 3D MAC(`field_solvers.py`): 폐쇄 영역 압력 투영. 자유수면·이동 경계·유입/유출은 없다.
- 기체종 수송(`gas_transport.py`): 셀 몰수 `n = cΔx³`. 1차 상류 면 플럭스 `F = max(u,0)c_L + min(u,0)c_R`를 양쪽 셀에 반대 부호로 적용, 닫힌 외부 법선 플럭스 0. Fick 면 확산 `DΔt/Δx²(c_L - c_R)`, 안정 조건 `6DΔt/Δx² ≤ 0.9`, 이류는 셀 유출 CFL ≤ 0.9로 세분화. 이류→확산 1차 분할. 농도 의존 유동·압력·개방 경계는 없다.
- 청크 경계 수송: 표면수(중력, 위치에너지 비증가 검사), 토양수(포화도), 열(전도), 기체(확산), 지정 풍속 이류(체적 출입 균형, donor CFL). 바람은 외부에서 지정한 경계조건이며 압력/MAC에서 유도한 값이 아니다.

## 4. 열·상변화

- 집중 열 노드 교환: 열용량 가중 평균과 지수 감쇠 해석해로 적분해 내부에너지 보존. 대류 `T(t)-T_air = (T0-T_air)exp(-hA dt/mCp)`. 복사 `Q = εσA(T⁴-T_air⁴)dt`(평형 초과 제한).
- 물 엔탈피: 고체 2100, 액체 4186 J/(kg·K), 융해 잠열 334,000 J/kg, 273.15 K 평탄부. `PhaseWater`의 원점은 273.15 K 얼음.
- `exchange_phase_water`: `q = GΔt(T_body,after - T_water,after)`를 단조 이분 탐색으로 풀어 물체 −q, 물 +q. 정압 일·유동 열교환·공간 계면은 없다.
- 3D 열장 감열 이류: `e = C_v T`[J/m³]의 MAC donor-cell 이류. 닫힌 영역·이산 발산≈0·균일 `C_v`에서 `Σ e dx³` 보존.
- 혼합 기체 감열(`mixture_thermal.py`): `C = C_carrier + Σ c_i c_v,i`, `E = CT`. 캐리어·종 농도·종 감열을 같은 면 유량으로 이류하고 같은 Fick 플럭스로 확산한 뒤 `T = E/C`. 외부 가스 유입의 감열은 `species_exchange_sensible_enthalpy_j` 진단으로만 드러난다.
- Boussinesq 부력: `Δw_z = gβ(T_face - T_ref)dt` 후 압력 투영. 온도 상대편차 ~10% 이내·균일 열용량에서만 쓴다. 압축성·상태방정식·위치에너지 장부는 없다.
- 복사 패치(`radiative_heat.py`): 두 3D 열 셀을 동면적 확산-회색 패치로 연결해 Stefan–Boltzmann 교환. 방출률·시야계수·면적은 수동 입력이고 가림은 계산하지 않는다.
- 증발·응축(`surface_vapor_phase.py`): 273–323 K Magnus 포화 증기압의 제한 완화율. 지표수 ↔ 3D H₂O 기체 몰수와 감열 ↔ 잠열을 합산 보존.

## 5. 화학

- 종별 원소 수와 양론은 `Reaction.__post_init__`에서 검증. extent `ξ = min(n/ν)·[1 - exp(-kΔt)]`(온도 트리거 제한 1차 모델), 반응열 `q = ξΔH`.
- `WOOD = C6H10O5` 가상 단일 성분의 `WOOD + 6O₂ → 6CO₂ + 5H₂O`. 실제 목재 연소(탄화·열분해·수분·연기)가 아닌 참조 반응.
- O₂ 흡입: 상한 `R`[mol/s]이면 반입량 `min(RΔt, M)`. 반응 후 쓰지 않은 반입분만 돌려준다. 반응열 분할 `fQ`(셀), `(1-f)Q`(물체)는 분배 항등식이지 전역 에너지 보존이 아니다.
- 노출면 교환: 면적 `pitch²`, 면 중심을 `floor((x - origin)/dx)` 셀에 매핑. O₂ 최대 전달 `min(n_O2, flux × area × dt)`. 생성물 배출 비율 `1 - exp(-kdt)`.
- 반응 감열: 종 `Δn`, `c_v`, 원천 온도 `T_src`에 대해 수신측 `+Δn c_v T_src`, 송신측 같은 양 감소. 응축상 `C = m c_solid + Σ n_s c_v,s`.
- 화학 기준 에너지(`energy_reference.py`): `Σ n_i e_i`는 기존 `Q_reaction`과 맞춘 **유효 기준 에너지**이며 실측 형성 엔탈피가 아니다. 닫힌 반응계에서 `ΔU_sensible + ΔU_ref + ΔH_fusion ≈ 0`. 감열에 이미 들어간 반응열을 다시 더하지 않는다.
- 퇴역 고체: `C_parcel T_parcel`을 퇴역 기록에 보존. 물질이 모두 배출되면 잔여 감열을 노출면 셀로 보내고, 대상 셀이 없으면 오류로 처리한다(조용히 버리지 않음). 퇴역 기체 이전 `ΔU = T_r Σ Δn_i c_v,i`, `ΔU_ref = Σ Δn_i ψ_i`.

## 6. 광학·음향·전자기·생태

- 광학: 핀홀 카메라, 구·지면 해석 교차, 복셀 3D-DDA, Lambert 확산, 재료별 대표 색. `refract`/Fresnel–Schlick은 독립 함수.
- 음향: `p(t) = A/r · exp(-αr) · sin(2πf(t - t0 - r/c))`, 구 장애물 축약 감쇠. 소형 3D 선형 음향 파동 FV 솔버(`acoustic_wave.py`) 별도. 회절·공명·음성 합성은 없다.
- 전자기: Coulomb `F = kq1q2 r/|r|³`(근거리 특이성 보호), 자기 쌍극자 `B = μ0/(4πr³)(3n(m·n) - m)`, `EMF = -NΔΦ/Δt`, DC 회로 KCL(Dirichlet 전압 노드) + `I²R` 열. 주기 경계 진공 Maxwell leapfrog(`maxwell.py`). 도체·유전체 경계, 상호 유도, 자기력 결합은 없다.
- 기후·생태: 날씨는 시드·좌표·절대 일자의 해시/계절 함수. 식생 로지스틱 성장(수분·온도·영양 제한), 초식·포식, 분해, SEIR 유사 병원체. 청크 경계를 실제로 넘는 열·물·화재·동물의 장기 모델은 없다.

## 7. 사전 고정 시험 기준과 결과

| ID | 대상 | 조건 (실행 전 고정) | 임계값 | 결과 | 재현 |
|---|---|---|---|---|---|
| B1 | 정적 FEM 순수 굽힘 | 1×0.2×0.2 m 보, E=1e9 Pa, ν=0(합성), 끝 모멘트 1 N·m를 `t_x=-Mz/I`로 일관 절점하중. 해석해 `u_x=-κxz, u_z=κx²/2`, 끝면 평균 변위 `ML²/(2EI)`, 에너지 `M²L/(2EI)`. 격자 0.2/0.1/0.05 m, 셀당 6 Tet | 끝면 변위·에너지 상대오차 ≤10%, 세분화마다 감소, 합력 ≤1e-12 N, 모멘트 ≤1e-12 N·m, 일-에너지 ≤1e-10 J | **0.05 m에서 실패**(변위 17.65%, 에너지 17.48%). 0.2/0.1/0.05 m 변위 75.91/45.19/17.65%로 감소 | `scripts/validate_structural.py` |
| B1-patch | 축방향 패치 | 같은 보 끝면에 100 N 균등, `u_x=Px/(Ebh)`, `U=P²L/(2Ebh)` | 상대오차 ≤1e-10 | 통과(변위 2.67e-15, 에너지 4.78e-15) | 같음 |
| B2 | B1 세분화 | B1 격자 유지 + 0.025 m(40×8×8셀, 15,360 Tet) 추가, 같은 기준. B1 실패는 `coarse_target_passed=false`로 보존 | B1과 같음 | 통과(변위 5.17%, 에너지 5.13%, 일-에너지 1.94e-17 J). 일반 재료·격자 정확도를 뜻하지 않음 | 같음, 원시값 `STRUCTURAL_BASELINE_RESULTS.json` |
| C | 정적 지지 반력 | 편심 하중·고정점 외력·완전 구속·손상 강성 | 합력/모멘트 잔차 ≤1e-9(단위), 굽힘 기준 ≤1e-10 N / N·m | 통과(0.025 m: 1.61e-11 N, 1.30e-11 N·m) | `tests/test_fem_reactions.py` |
| D | 접촉 충격량 → FEM 등가 정적 | 1×0.2×0.2 m 정지 복셀 상자, 1 kg 구 공구 v=(0.8,0,−1) m/s, 0.01 s/4 서브스텝, 합성 E=1e9 Pa, ν=0.2 | 충격량 기록 vs 운동량 변화 ≤1e-10 N·s, 하중 분배 1e-10, 지지 포함 평형 ≤1e-8 N / N·m, 저장→복원 동일 | 통과(평균 하중 ≈(19.44,0,−111.52) N, 잔차 3.56e-15 N, 평형 4.70e-11 N / 7.67e-12 N·m) | `scripts/validate_contact_structure.py` |
| E | 동적 FEM 고유모드 | 0.1 m 정육면체 6 Tet, E=1e6 Pa, ν=0.2, ρ=1000, x=0 고정, 진폭 2e-5 m, 1/4 주기, 독립 일반화 고유모드 `Kv=ω²Mv` 기준 | dt 세분화에 따른 오차 감소 | dt 4.15e-4/2.07e-4/1.05e-4 s에서 변위 오차 0.121/0.030/0.0078%, 에너지 드리프트 0.24/0.060/0.016% (격리 환경 측정) | `scripts/validate_dynamic_fem.py` |
| F1a | World 변형체 병진 | 무구속 균일 병진 `x(t)=x₀+vt` | 꼭짓점 오차·운동량 오차 기계정밀도 수준, 저장/재시작 비트 동일 | 통과(꼭짓점 1.42e-14 m, 운동량 9.94e-19 N·s) | `scripts/validate_world_deformable.py` |
| F1b | 짝 임펄스 각운동량 | 지지 없는 FEM `Σx_i×m_iv_i` + 강체 `x×mv + I_world ω`, 같은 세계 접촉점에 반대 임펄스 | 전후 합산 각운동량 동일 | 통과 | `tests/test_world_deformable_owners.py` |

수치는 실행 환경에 따른 반올림 차이가 있다. 실측 재료 교정·접합·파손·EXP04는 위 시험으로 입증되지 않는다.
