# System A 수치·물리 모델 근거와 유효 범위

본 문서는 계산식을 명시하지만 실제 물성 교정·학술 검증을 대신하지 않습니다. 코드에서 사용하는 수치는 문제에 따라 실험적 데이터로 교정해야 합니다.

## 고전역학

- 준암시적 Euler: `v[n+1]=v[n]+a[n]*dt`, `x[n+1]=x[n]+v[n+1]*dt`.
- 임펄스 법선 접촉: `J = -(1+e)*min(v_rel·n,0)/(inv_m1+inv_m2)`; 분리 시 충격 없음.
- Coulomb 마찰 임펄스는 `|J_t| <= mu*J_n` 및 회전 관성 영향 포함.
- 구 회전 관성 `I = (2/5)m r²` ; 방향 단위 쿼터니언 적분. 토크를 수신하지만 좌표 의존성 구는 없음.
- 거리 관절: Hooke/점성 `F = k(L-L0)+c*v_rel` (constraint 정확히 강제하지 않는 compliance).
- 외부에서 `Body.force`/`Body.torque`로 누적한 하중은 **한 번의 `step(dt, substeps=N)` 호출 전체 시간 `dt`**에 걸쳐 유지하고 호출 종료 시 소비합니다. 관절의 탄성/감쇠력은 서브스텝마다 현재 상태에서 다시 계산합니다. 이 구분이 없으면 외력이 `1/N`만 작용하던 오류가 발생합니다.
- Sweep-and-prune x 정렬+YZ AABB prune; 매우 높은 밀도일 때 최악 O(N²).
- 전방 충돌의 CCD/임의 볼록 메시/관절 solver는 아직 부족함.

## 사면체 FEM

- `surface_point_forces`는 활성 경계 삼각면의 무게중심 좌표 N_i로
  F_i=N_i*F를 분배한다. 합력과 원점 모멘트를 1e-10 N / N·m 이내로
  검사한다. 접촉 구조 분석은 관측 창의 전체 충격량 합을 창 길이로 나누며
  접촉 서브스텝의 최대 힘이나 동적 변형으로 해석하지 않는다.
  반환 탄성에너지는 등가 정적 진단값으로 별도 World 에너지 입금이 없다.

- TetModel.solve/손상 탄성 해의 `FEMResult.reaction_forces`는 고정
  자유도의 `K*u-f` [N]이며 자유 노드는 0이다. 외력 합력과 모멘트의
  반대 방향으로 작용하는 지지 반력으로, 접촉 충격량이나 동적 접합이 아니다.

- `scripts/validate_structural.py`는 nu=0, E=1e9 Pa인 합성 재료의
  1×0.2×0.2 m 보에 순수 끝단 모멘트 1 N·m를 일관 절점하중으로 가한다.
  3D 선형탄성 해석해와 비교했을 때 끝면 평균 변위 오차는
  0.2/0.1/0.05/0.025 m 격자에서 약 75.91/45.19/17.65/5.17%다.
  **거친 선형 사면체는 이 굽힘에서 과도한 강성을 보인다.** 축방향
  패치 통과만으로 굽힘 정확도를 추론하지 않는다. 실측 교정/접촉/파손은
  미검증이며 고정 조건·실패 기록은 PHYSICS_DEVELOPMENT_PLAN.md에 있다.

- 선형 isotropic small-strain 구성 법칙 `sigma = D * epsilon`, `K_e = volume(B^T D B)`.
- 6개 tetra/cube; 주어진 고정 노드, 힘으로 희소 선형 시스템 풀고 각 요소의 응력/변형에너지 계산.
- 균열 기준: 최대 인장 주응력 > `tensile_strength` => 요소 손상/비활성화 후보.
- 대변형·비선형 소성/접촉/실제 crack front/동적 리메시 미지원.
- FEM으로 요소 삭제한 뒤 내부 단절면 충돌 메시/질량 원장을 만드는 전체 파이프라인은 별도 작업.

## 3D 복셀·표면 가공

- 복셀 질량 = density×occupied_count×pitch³. 분할시 연결성분을 생성하고 중심/관성/질량 재산출.
- 물리적 손상 인식은 `effective_work >= Gc * estimated_fracture_area`로 단순화 (정확한 응력기반 균열 아님).
- 마모 부피 상한 `V_removed = contact_work * specific_wear * min(1,tool_hardness/target_hardness)`; 각 영역의 가용 부피로 절단.
- 큰 복셀에서 작은 마모가 사라지지 않도록 `SurfaceWearField`는 mm급 2.5D 높이장만 국소 생성. 3D 단면/언더컷은 미지원.
- `specific_wear` 자료는 실측 보정되지 않았으며 소재별 광범위한 조건에 적용하지 말 것.

## 지표수

- 중력으로 구동되는 수면 차, weir-like 전달량을 각 인접 셀면에서 계산.
- donor cell의 유효 수량을 넘기지 않도록 유량을 제한, 내부 셀 간 반대 부호로 적용해 닫힌 격자에서 체적 보존.
- 온전한 연속 Navier-Stokes나 수면의 파동/운동량 PDE가 아님. 실현 가능한 수문 근사일 뿐.
- 구 침수부 부력은 Archimedes `F_b=rho_water*g*V_submerged`, 부분 침수 구 체적 `π h²(r-h/3)`.

## 열/상변화

- 두 집중 열 노드의 교환은 열용량 가중 평균과 지수 감쇠의 해석해로 적분해 두 노드 내부 에너지 보존.
- 대류: `T(t)-T_air=(T0-T_air)*exp(-hA*dt/mCp)`.
- 복사: `Q=emissivity*sigma*A*(T⁴-T_air⁴)*dt`, 열 평형을 크게 초과하지 않도록 제한.
- 물 엔탈피: 고체 `Cp=2100`, 액체 `4186` J/(kg K), 융해 잠열 `334000 J/kg`, 273.15 K에서 상변화 평탄부.

## 화학

- 각 종의 원소수 및 양론식은 `Reaction.__post_init__`에서 검증.
- 반응 extent: `xi=min(n_reagent/nu)*[1-exp(-k*dt)]` (제한된 1차 노출 속도 모델).
- 반응 열 `q=xi*deltaH`로 열 노드에 전달 가능.
- 원소/질량 보존은 원자량 기반. 반응 `WOOD +6 O2 -> 6 CO2 +5 H2O`에서 `WOOD=C6H10O5`라는 가상 단일 성분으로 집계한다는 가정에 유의.
- 실제 목재 연소는 탄화·열분해·수분·연기·복잡한 기체반응이 결합되므로 현 모델은 제어 가능한 참조 반응에 불과.

## 광학·음향

- 핀홀 카메라 광선과 구의 해석 교차, 지면 및 Lambert 확산 조명, 재료별 대표 색상. `refract`와 Fresnel/Schlick은 독립 광학 함수.
- 파형 `p(t)=A/r * exp(-alpha*r) * sin(2πf(t-t0-r/c))`, 시뮬레이션 시간과 전파 지연 포함.
- Occlusion은 구 장애물에 의한 축약 감쇠로, 회절/3D 파동방정식 대신 사용. 고정밀 음향이나 실제 대화 음성 합성 아님.

## 전자기학

- Coulomb `F=k*q1*q2*r/|r|³` (근거리 수치 특이성 보호).
- 자기 쌍극자 장 `B=(mu0/(4πr³))*(3 n(m·n)-m)`.
- `EMF=-N*(Phi_now-Phi_prev)/dt`.
- DC 회로는 known voltage nodes를 Dirichlet boundary로 두고 conductance matrix에 KCL 적용. 저항 발열 `I²R`와 lumped thermal 노드 결합.
- 3D 공간 전자기/맥스웰 PDE, 상호 유도, 자기력 등의 완전한 연결은 미지원.

## 기후·생태·장기 시간

- 각 지역 날씨는 시드·좌표·절대 day를 hash/계절 함수에 넣어 생성; 방문 순서에 영향받지 않음.
- 식생 로지스틱 growth + 수분/온도/영양 제한, 초식 섭취/포식, 낙엽/미생물 분해/영양 환원.
- 환경 병원체 load와 숙주 집합 SEIR 유사 상태. 동물 Utility AI 및 제한적인 familiar/mount 판단.
- 지역은 마지막 방문 이후 매 simulation day를 차례로 계산; 열/물류/화재가 청크 경계를 실제로 통과하는 완성형 지연 모델은 아직 구현되지 않음.

## 직접 수행한 검증

`output/numeric_validation.json` 참조. 측정 가능한 수치 오차를 보되, 실제 현실과 비교하는 물성 검증으로 해석하지 말 것.


## v0.6 기체 종별 3D 유한체적 이류·확산

- 기체 농도 `c_s[i,j,k]`는 종별 mol/m³. 각 셀의 몰수 `n_s=c_s·Δx³`.
- MAC 면속도 `u`에 대해 1차 상류 차분 경계 플럭스: `F = max(u,0)·c_left + min(u,0)·c_right`. 같은 플럭스를 좌우 셀에 반대 부호로 적용.
- 닫힌 상자 외부 법선 플럭스는 0. 비압축장 여부와 무관하게 각 종의 공간 적분량이 수치 오차 내 보존되도록 구성.
- Fick 확산: 면을 통한 `D·Δt/Δx²·(c_left-c_right)`를 동일·반대 방향 전달. 3D 6-이웃 단순 명시적 시간 적분 안정성을 위해 `6DΔt/Δx² ≤ 0.9`로 세분화.
- 이류는 기존 `MAC3D.advect_density`가 셀별 유출량 CFL `≤0.9`로 세분화함. 이류→확산 1차 operator splitting.
- 반응기에서 공간장으로 옮기는 CO₂·H₂O 등의 몰수는 `gas.moles`에서 차감 후 새 셀에 `Δn/Δx³` 추가. 총 반응기+공간장의 종별 원소 장부는 전환 전후 동일.
- 모델 불포함: 농도 의존 유동/압력/온도, 개방 경계, 가스 엔탈피/에너지 운반, 반응 전선과 벽면 질량 전달. 정확한 물리 범위는 `docs/V06_IMPLEMENTATION.md`.


## v0.7: 실제 점유 복셀 관성·충돌 계산

- 질량: 점유 셀들의 총 유효 질량 M을 셀마다 균등 분배한다. COM은 `Σ m_i x_i / M`; 국소 관성은 중심점에 대한 평행축 정리 + 큐브 고유 관성 `m_i pitch²/6 · Identity`. 변형 후 COM을 원점으로 이동하면서 world voxels 위치·각속도 유래 속도를 보존한다.
- 방향: unit quaternion을 R로 바꿔 `I_world=R I_local Rᵀ`, 토크는 `ω' = ω + Δt I_world⁻¹τ`로 반영. 회전 동역학의 gyroscopic torque와 각운동량 정확 보존은 미구현.
- 점유 복셀 narrowphase: cube/sphere closest point, cube/cube 15-axis SAT + cKDTree 셀 후보, ground에 대한 회전 cube support projection. 대표 접점 한 개에서 법선 임펄스 `j_n = -(1+e)v_n / [1/m_A+1/m_B + (r_A×n)ᵀ I_A⁻¹(r_A×n) + (r_B×n)ᵀ I_B⁻¹(r_B×n)]`, 접선은 쿨롱 상한으로 제한. 위치 침투 보정은 엄밀한 에너지/각운동량 보존을 보장하지 않음.
- 잠긴 셀 체적: 회전 cube의 Z 투영 반높이에서 partial submergence 선형 보간. 완전히 잠긴 경우 `Σ occupied pitch³`. 수면 변화와 운동량 교환 없는 일방향 정수압 근사.
- 큰 시간 간격의 연속 충돌 검출/여러 접점 접촉 안정화는 **없는 것**으로 명시한다.


## v0.8 bounded reactive oxygen and localized heat exchange

For an oxygen intake link with rate cap `R` mol/s, timestep `Δt` and O₂ cell inventory `M`, the gross import is `min(R Δt, M)`. After chemistry integration, at most that imported inventory is returned from remaining parcel O₂; the net loss equals the O₂ consumed from the spatial field (subject to existing parcel oxygen). Nonnegative concentrations are enforced without clipping negative inventory after the fact.

For reaction heat `Q`, a configured field fraction `f ∈ [0,1]` supplies `f Q` J to the selected heat cell, and `(1-f) Q` J to the body thermal node. This is a source-splitting identity, **not global energy conservation**: neither gas enthalpy advection nor the energy carried by reacted/removed solid mass is included in the exchange ledger.

The chemical reaction itself follows the previous simplified temperature-triggered bounded first-order extent, and O₂ uptake has an externally prescribed rate cap. Single-cell coupling does not resolve oxygen diffusion to actual object surfaces or predict real ignition and spread.


## v0.9 국소 물질/열유동 추가

- 한 노출 복셀면은 `pitch²` [m²]. 이웃 복셀이 비어 있거나 구조 격자 바깥일 때 노출되며, 면 중심 월드 좌표를 `floor((face_world - field_origin)/dx)`로 셀에 연결한다. 월드/격자 바깥 면은 계산 도메인 밖이므로 교환하지 않는다.
- 산소 최대 질량 전달: `min(n_O2, flux_mol_m2_s × exposed_area_m2 × dt)` per participating cell. 미사용 분자는 본래 도메인에 반환한다.
- 반응 생성물 1차 배출 비율: `1 - exp(-k dt)` (`k` [1/s]), 고정된 풀에 대한 시간 간격 분할 불변. 새로운 화학 반응이 매 단계 발생하므로 전체 반응 결과의 시간적 수렴은 별도 검증해야 한다.
- 일정 체적열용량 `C_v = ρ cp` [J/(m³ K)]을 갖는 `HeatField3D`의 `e = C_v T` [J/m³]에 MAC donor-cell 유한체적 이류를 적용한다. 도메인 닫힘, 유동의 이산 발산≈0, 고정된 균일 C_v 조건에서 `sum(e dx³)`를 보존한다. 비균일 C_v와 열화학 종별 엔탈피는 **지원하지 않는다**.
- Boussinesq 부력은 `Δw_z = g β (T_face - T_ref) dt`, 이후 압력 투영. 실제 압축성 밀도, 온도·조성 상태방정식, 기체 팽창, 중력 퍼텐셜 및 총 에너지 장부를 계산하는 것이 아니다. 강한 온도 차에서는 정확도가 낮다.


### v0.10 정적 몰 열용량 기반 감열 수송

세포별 `C = C_carrier + Σ_i c_i cᵥ,i` [J/(m³·K)], `E = C T` [J/m³]. 불투과 경계·비압축 속도장에서 배경 캐리어 `C_carrier T`, 각 종 농도 `c_i`, 각 종 감열 `c_i cᵥ,i T`를 **동일한 면 유량**으로 상류 이류하고, 종별 농도와 감열에 동일한 6-이웃 Fick 확산 플럭스를 적용한다. 새 `E`와 `C`에서 `T = E/C`를 재계산한다. 고정 물질/에너지량에 대한 닫힌 격자 보존을 테스트한다. 외부 가스 질량 유입은 별도 에너지 거래(명시적 진단)이며 전역 에너지 보존으로 취급하지 않는다. 형성/잠열, 열역학 상태방정식과 압축성은 지원하지 않는다.


## v0.11 reactive sensible-energy ownership

Opt-in mixture/surface chemistry: for each transferred species, `Δn` mol with constant `cv` and source temperature `T_src`, the recipient receives `ΔU = Δn cv T_src` and the sender loses the same energy; gas-cell temperature is recomputed from the updated inventory-weighted sensible heat capacity. Reduced lumped parcel heat capacity `C = m_condensed c_solid + Σn_s cv_s`. Reaction energy `Q_chem` is an explicit source, not separately calibrated formation enthalpy. In a closed/thermally isolated test, `U_parcel,end + U_grid,end - U_parcel,start - U_grid,start - ΣQ_chem ≈ 0`. Ambient convection/radiation and external work/flux must be added separately for a full-world law.


## v0.12: 반응열의 기준 에너지 변환 및 물의 융해 엔탈피

- 축약 반응의 `Σn_i e_i`는 실측 표준 형성 엔탈피가 아니라 지정된 기존 `Q_reaction`과 일치하는 *유효 화학 기준 에너지*이다. 닫힌 반응 하위계에서 `ΔU_sensible + ΔU_ref + ΔH_fusion ≈ 0`; 감열에 이미 들어간 `Q_reaction`을 총 에너지 계산에서 추가 열원으로 다시 더하지 않는다.
- `PhaseWater`의 에너지 원점은 `T=273.15K` 고체(얼음)로, 양의 엔탈피 `0..334000*m` 구간은 273.15K 융해 평탄부. 반응체 감열은 0K 기준의 `C*T`이므로 절대 원점은 달라도 변화분의 보존식은 성립한다.
- `exchange_phase_water`는 `q = GΔt(T_body,after − T_water,after)`를 단조 이분 탐색으로 계산한다. 물체는 `−q`, 물 저장소는 `+q`를 받으며, 반응체의 유효 용량에는 보유 기체의 `n_i cᵥ,i`까지 포함한다. 정압 일, 유동 열교환, 증발과 공간적 고체-액체 계면은 미지원.


### v0.13: 퇴역 시 열용량 및 보존 장부

- `C_parcel = m_condensed * c_v,solid + Σ n_gas,i * c_v,i`를 사용한다. 고체 소멸 시 `C_parcel * T_parcel`의 소유권을 잃지 않고 퇴역 기록에 보존한다.
- 모든 물질이 배출되어 `C_parcel=0`이면 최종 잔여 감열은 노출 표면 셀의 열장으로 배분한다. 공간 열장 대상이 없으면 조용한 에너지 폐기 대신 오류로 처리한다.
- `U_subsystem = U_active,sensible + U_retired,sensible + U_grid,sensible + U_parcel,ref + U_grid,ref + H_linked water`에서 활성/퇴역 소유자와 공유 기체장 및 융해 저장소는 중복 없이 합산한다. 실물 전체 에너지와 다른 제한된 근사 장부다.

## v0.14 finite retired-gas ownership transfer

For selected species transfer Δn_i [mol] from a retired parcel at stored T_r:

- ΔC = Σ Δn_i · c_v,i [J/K]
- ΔU_sensible = T_r · ΔC [J]
- U_grid,new = U_grid,old + ΔU_sensible (plus any no-owner residual heat)
- U_retired,new = U_retired,old − ΔU_sensible (minus the same residual heat)
- ΔU_reference = Σ Δn_i · ψ_i (fitted reduced-network potentials)

The same Δn_i is subtracted from parcel inventory and deposited in the
explicitly chosen gas cell. The cell's effective capacity and temperature are
reconstructed from total pre/post sensible energy. This is **an owner-to-owner
transfer**, not hydrodynamic/multiphase reaction closure. Legacy retired v9
snapshots lack the source temperature and require explicit input for transfer.


## v0.15: 다중 물질 복셀 재료와 조각 역학

물체의 질량은 재료 ID별 셀의 `density × pitch³`의 합으로, 무게중심은 질량 가중 셀 중심으로, 관성텐서는 평행축 정리와 각 셀의 정육면체 자기 관성으로 계산합니다. 기존 `effective_mass_kg`가 있으면 모든 셀의 기본 질량에 동일 스케일 인자를 곱하므로, 반응에 따른 *셀별* 밀도 변화는 구현하지 않습니다. 연결 성분 분리 시 기존 강체 속도장을 각 파편 COM 위치에 샘플링해 총 선운동량을 보존합니다. 제거된 재료는 재료별 부스러기 장부로 이전합니다. 이 모델은 격자 해상도 종속이며 접촉 법선·국소 마찰·마모 에너지는 실험 검증 없는 근사입니다.

## v0.16 native rigid time-step ownership

`World.step_mechanics` dispatches to exactly one integrator per step. Native position, velocity, orientation and angular velocity are prevalidated for completeness, finiteness and nonzero quaternion length before replacing World state; caller forces and torques are consumed only after a successful native step. The native backend is rebuilt on geometry/mass/inertia changes, external rigid-state changes, or altered gravity/ground. **Sphere-only** in the Chrono adapter; voxel collisions, distance joints, contact-event reconstruction and numerical convergence versus native are not yet implemented or measured. `CoupledSimulator.step` rejects native mode until those contact impulses are available.


### v0.18 네이티브 접촉 데이터의 단위 분리

Chrono 접촉 콜백의 `react_forces`는 접촉 평면 좌표계의 반력 성분이다. 본 코드의 `NativeContactObservation`에서는 보고된 좌표값과 서브스텝만 보관한다. **CPU 기준 단발 충돌 `Contact.impulse` (N·s)와 등가라고 간주하지 않는다.** 마모/음향 에너지 산식에 입력하지 않으며, 실제 설치된 네이티브 계측 및 기준 충돌 실험으로 충격량 단위/시간 적분을 검증할 때까지 관찰 전용이다. ChLinkTSDA는 고정 길이 구속식이 아닌 연성 스프링/댐퍼라 길이 오차가 허용된다.
