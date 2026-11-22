"""M01 재료 물성 표. 구현된 모델이 읽는 물성만 싣는다. 값은 사전 지식(미검증, C 등급 확인은 해당 실험에서).
모델 코드는 재료 이름으로 갈리지 않는다: 물성이 있으면 그 모델이 적용된다(파괴 에너지 → 취성 파괴, 절삭 강도 → 날로 잘림)."""
# 밀도 kg/m3, 마찰계수(자기 쌍), 반발계수(자기 쌍), 구름 저항 계수 μ_r(무차원, τ = μ_r·N·r)
# youngs Pa, poisson: 충돌 에너지를 두 물체의 탄성 유연도 (1−ν²)/Y 비로 나눈다(S02)
# fracture_energy J/m2: 취성 재료의 균열 표면 에너지 G_c = K_Ic²(1−ν²)/Y (S02)
# cut_strength Pa: 날 접촉 압력이 이를 넘으면 잘린다. cut_energy J/m3: 잘라 낸 부피당 일(S04)
# color: 렌더 반사색 RGB(시각 물성, 사전 지식). B에는 영상으로만 닿는다
# impact_modes: 충돌음 모드 표 이름(PyImpact 측정 자료: stone, wood_hard). 없으면 그 물체는 울리지 않는다(흙)
MATERIALS = {
    'granite': dict(density=2650.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.50, 0.47, 0.44),
                    youngs=55e9, poisson=0.25, fracture_energy=38.0, k=2.8, c=790.0, emissivity=0.9, impact_modes='stone',
                    source='밀도·마찰: 일반 공학 표 어림(미검증). μ_r: 단단한 면 위 돌 구름 어림 0.01~0.05(미검증). '
                           'Y 50~70 GPa, K_Ic 1.2~1.6 MPa√m → G_c ≈ 38 J/m2(어림, 미검증)'),
    'flint': dict(density=2600.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.30, 0.28, 0.27),
                  youngs=80e9, poisson=0.15, fracture_energy=24.0, k=3.0, c=750.0, emissivity=0.9, impact_modes='stone',
                  source='부싯돌(처트). Y 70~90 GPa, K_Ic 1.2~1.8 MPa√m → G_c ≈ 24 J/m2(어림, 미검증). 밀도 2.6 g/cm3'),
    'wood': dict(density=600.0, friction=0.5, restitution=0.3, rolling=0.03, color=(0.55, 0.40, 0.25),
                 youngs=10e9, poisson=0.35, cut_strength=7e6, cut_energy=2e7, impact_modes='wood_hard',
                 cut_strength_rip=3e6, cut_energy_rip=8e6, split_energy=300.0, fracture_energy=1.5e4, bend_strength=6e7, contact_modulus=1e9,
                 k=0.12, c=1700.0, emissivity=0.9, ignition_T=600.0, char_ignition_T=650.0, char_onset_T=550.0, flame_spread=0.004,
                 burn_flux=0.012, char_flux=0.0025, char_yield=0.25, ash_frac=0.04, o2_vol=1.2, hc_vol=14e6, hc_char=30e6, smoke_yield=0.01,
                 source='건조 침엽수 어림(미검증). 절삭 강도: 결 직각 압축·전단 강도 4~10 MPa 어림. 절삭 에너지 20 J/cm3 어림(미검증). '
                        '결(S01 축약, 물체의 grain): 결을 품는 홈(켜기)은 절삭 강도·에너지가 결을 끊는 홈(자르기)의 약 0.4~0.5배(어림). '
                        '결을 따라 쪼개는 파괴 에너지 G_TL 약 300 J/m2(침엽수 모드 I 150~400), 결을 끊는 파괴 약 15 kJ/m2(어림). '
                        '휨 강도(파괴 계수) 60 MPa(건조 침엽수 40~100). 영률은 결 방향 값. 접촉 강성 1 GPa: 결 직각 영률·국소 눌림(0.5~1 GPa, 어림), 충돌 에너지 나눔에 쓴다'
                        '열: k 0.12 W/mK, c 1,700 J/kgK. 연소: 발화(불씨) 약 600 K, 숯 발화 650 K, 탄화 시작 550 K, 불꽃 질량 유속 12 g/m²s, 숯 2.5 g/m²s, '
                        '숯 수율 25%, 숯의 재 4%, 휘발분 연소열 14 MJ/kg(나무 18 MJ/kg − 숯 몫), 숯 30 MJ/kg, 산소 1.2 kg/kg 휘발분, 연기 1%. '
                        '불꽃 확산 4 mm/s. 모두 사전 지식 어림(미검증, C 등급은 문헌 확인 뒤)'),
    'soil': dict(density=1500.0, friction=0.6, restitution=0.0, rolling=0.05, color=(0.40, 0.33, 0.25),
                 youngs=5e7, poisson=0.3,
                 porosity=0.43, field_capacity=0.27, wilting=0.12, Ks=3.7e-6, bucket_depth=0.5, nitrogen=0.005,
                 source='지면. 무른 땅의 구름 저항이 단단한 면보다 크다는 어림. 다진 흙 Y 10~100 MPa(미검증). '
                        '수문: 양토(Rawls 1982: 공극률 0.43, 포장 용수량 0.27, 위조점 0.12, 포화 투수 3.7e-6 m/s = 13 mm/h), 뿌리층 0.5 m(어림). 식물이 쓸 수 있는 질소 5 g/m²(50 kg/ha, 어림·미검증)'),
    'ochre': dict(density=2500.0, friction=0.6, restitution=0.1, rolling=0.03, color=(0.70, 0.25, 0.12),
                  youngs=1e9, poisson=0.3, pigment=(0.70, 0.25, 0.12), pigment_wear=4e-9,
                  source='황토(산화철 점토) 덩이 어림(미검증). 안료(M02 확장, EXP10): 닳음률 4 mm³/J(분필로 칠판에 10 N·10 cm 그으면 약 5 mg이 묻는 어림)'),
    'charcoal': dict(density=400.0, friction=0.4, restitution=0.1, rolling=0.03, color=(0.07, 0.07, 0.07),
                     youngs=3e9, poisson=0.3, pigment=(0.05, 0.05, 0.05), pigment_wear=1e-8, impact_modes='wood_hard',
                     source='숯 덩이 어림(미검증). 무르다: 닳음률 10 mm³/J(어림). 안료(EXP10)'),
    'fiber': dict(density=1300.0, friction=0.7, restitution=0.0, rolling=0.05, color=(0.65, 0.58, 0.38),
                  youngs=2e9, poisson=0.3, tensile_strength=20e6, impact_modes='wood_hard',
                  source='풀·나무껍질 섬유를 꼰 끈 어림: 인장 강도 10~50 MPa(미검증). 감기 결합(S05 축약)의 가닥 강도'),
    'skin': dict(density=1000.0, friction=0.8, restitution=0.0, rolling=0.0, color=(0.75, 0.57, 0.45),
                 youngs=1e6, poisson=0.45,
                 source='개체 몸(손·팔). 연조직 Y 0.1~10 MPa 어림(미검증). 몸 쪽 충돌 에너지 몫을 정하는 데만 쓴다'),
    'clay': dict(density=1900.0, friction=0.7, restitution=0.0, rolling=0.1, color=(0.55, 0.47, 0.38),
                 youngs=1e7, poisson=0.45, contact_modulus=1e7, cut_strength=1e5, cut_energy=2e5, k=1.0, c=1400.0, emissivity=0.9,
                 yield_wet=2e4, yield_dry=1e8, sinter_A=1.54e+09, sinter_Ea=2.0e5, sinter_T=723.0, leak_A=3e-6, fired='fired_clay',
                 source='점토(물 18%의 빚을 수 있는 점토, EXP05 M04 S01). 소성 항복 응력 젖음 20 kPa(손으로 빚는 점토 10~50 kPa 어림) ~ 마름 100 MPa. '
                        '굽기(도자기화): 450 °C 위에서 Arrhenius(E_a 200 kJ/mol, 600 °C 10분에 다 바뀜). 노천 소성 토기가 물을 담게 되는 것은 소결(800 °C~)이 아니라 점토 광물의 탈수(450~700 °C)다(사전 지식·미검증, 위임 결정 A65). '
                        '덜 구운 그릇의 스밈을 구멍 넓이 3 mm² × (1 − 구운 정도)로 둔다(날 그릇이 1~3분에 다 샌다는 어림, A66)'),
    'fired_clay': dict(density=1800.0, friction=0.6, restitution=0.1, rolling=0.05, color=(0.70, 0.38, 0.25),
                       youngs=2e10, poisson=0.25, fracture_energy=20.0, k=0.8, c=900.0, emissivity=0.9, impact_modes='stone',
                       source='구운 점토(토기). Y 10~30 GPa, 깨지는 재료(어림·미검증)'),
    'flesh': dict(density=1050.0, friction=0.5, restitution=0.05, rolling=0.05, color=(0.52, 0.42, 0.32),
                  youngs=1e6, poisson=0.45, cut_strength=2e6, cut_energy=5e5, k=0.45, c=3500.0, emissivity=0.95,
                  blunt_lethal=4.0, vital_frac=0.35,
                  source='동물 몸·사체(털가죽 + 살, 한 재료로, G03 EXP07). 연조직 Y 1 MPa 어림. 가죽 절삭 강도 약 2 MPa, 살을 자르는 에너지 '
                         '약 1.5 kJ/m²를 홈 너비 3 mm로 나눈 5e5 J/m³(어림·미검증). 둔기 치사 에너지 4 J/kg, 급소 깊이 = 몸 두께의 0.35(어림·미검증)'),
    'seed': dict(density=1200.0, friction=0.5, restitution=0.2, rolling=0.05, color=(0.62, 0.50, 0.30), youngs=5e8, poisson=0.3,
                 plant=dict(T_base=8.0, T_opt=25.0, T_max=38.0, beta_germ=0.4, beta_dry=0.15, imbibe=1.0, tt_germ=40.0, tt_emerge=60.0, tt_flower=600.0, tt_mature=1100.0,
                            rue=1.3e-3, wue=4e-3, sla=25.0, f_leaf=0.5, k_ext=0.6, a_max=0.15, a_shoot=0.75, a_fruit=0.7, wf_shoot=4.0, n_frac=0.03,
                            h_max=0.55, shoot_h=0.02, stem_w=0.008, stem_material='plant_stem', seed_half=(0.005, 0.007, 0.010), detach_F=4.0, max_seeds=36),
                 source='콩 꼴 한해살이 씨앗(지름 약 1.4 × 2 cm, 1.8 g)과 그 식물(G02 단순화, A71). 온도: 기준 8 °C, 최적 25 °C, 상한 38 °C. '
                        '씨앗은 제 질량만큼 물을 먹어야 튼다(콩 어림). 고인 물이나 젖은 흙(β ≥ 0.4)에서 먹고 흙이 마르면(β < 0.15) 날아간다. 수열 시간: 싹 틈 40 °C·일, 돋음 60, 꽃 600, 여묾 1100 °C·일(봄에 심으면 약 100일). '
                        '빛 이용 효율 1.3 g 마른 물질/MJ PAR, 증산 효율 4 g/kg 물, 비엽면적 25 m²/kg(마른 줄기잎의 잎 몫 0.5), 소광 계수 0.6, 한 포기 몫 0.15 m², '
                        '줄기잎 배분 0.75(꽃 뒤 열매 0.7), 조직 물 4 kg/kg, 질소 3%, 꼭지 끊는 힘 4 N. 모두 사전 지식 어림(미검증, C 등급은 문헌 확인 뒤)'),
    'plant_stem': dict(density=700.0, friction=0.6, restitution=0.1, rolling=0.05, color=(0.30, 0.50, 0.20), youngs=1e8, poisson=0.3,
                       source='풀 줄기(정적 몸, 질량은 식물 장부). 색은 잎을 대신한다(시각 프록시, 잎은 그리지 않음)'),
}
SKIN = MATERIALS['skin']['color']


def get(name):
    return MATERIALS[name]
