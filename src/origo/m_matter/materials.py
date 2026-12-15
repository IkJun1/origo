"""M01 재료 물성 표. 구현된 모델이 읽는 물성만 싣는다. 값은 사전 지식(미검증, C 등급 확인은 해당 실험에서).
모델 코드는 재료 이름으로 갈리지 않는다: 물성이 있으면 그 모델이 적용된다(파괴 에너지 → 취성 파괴, 절삭 강도 → 날로 잘림)."""
# 밀도 kg/m3, 마찰계수(자기 쌍), 반발계수(자기 쌍), 구름 저항 계수 μ_r(무차원, τ = μ_r·N·r)
# youngs Pa, poisson: 충돌 에너지를 두 물체의 탄성 유연도 (1−ν²)/Y 비로 나눈다(S02)
# fracture_energy J/m2: 취성 재료의 균열 표면 에너지 G_c = K_Ic²(1−ν²)/Y (S02)
# cut_strength Pa: 날 접촉 압력이 이를 넘으면 잘린다. cut_energy J/m3: 잘라 낸 부피당 일(S04)
# color: 렌더 반사색 sRGB(시각 물성, 사전 지식). 렌더러는 선형 반사율로 바꿔 쓴다(A162). B에는 영상으로만 닿는다
# impact_modes: 충돌음 모드 표 이름(PyImpact 측정 자료: stone, wood_hard). 없으면 그 물체는 울리지 않는다(흙)
MATERIALS = {
    'granite': dict(density=2650.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.50, 0.47, 0.44),
                    youngs=55e9, poisson=0.25, fracture_energy=38.0, k=2.8, c=790.0, emissivity=0.9, impact_modes='stone', wear=1e-11, abrasive=1.0,
                    source='밀도·마찰: 일반 공학 표 어림(미검증). μ_r: 단단한 면 위 돌 구름 어림 0.01~0.05(미검증). '
                           'Y 50~70 GPa, K_Ic 1.2~1.6 MPa√m → G_c ≈ 38 J/m2(어림, 미검증)'),
    'flint': dict(density=2600.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.30, 0.28, 0.27),
                  youngs=80e9, poisson=0.15, fracture_energy=24.0, k=3.0, c=750.0, emissivity=0.9, impact_modes='stone', wear=5e-12, abrasive=1.0,
                  source='부싯돌(처트). Y 70~90 GPa, K_Ic 1.2~1.8 MPa√m → G_c ≈ 24 J/m2(어림, 미검증). 밀도 2.6 g/cm3'),
    'wood': dict(density=600.0, friction=0.5, restitution=0.3, rolling=0.03, color=(0.55, 0.40, 0.25),
                 youngs=10e9, poisson=0.35, cut_strength=7e6, cut_energy=2e7, impact_modes='wood_hard',
                 cut_strength_rip=3e6, cut_energy_rip=8e6, split_energy=300.0, fracture_energy=1.5e4, bend_strength=6e7, contact_modulus=1e9, chop_energy=5e5,
                 k=0.12, c=1700.0, emissivity=0.9, abrasive=0.1, ignition_T=600.0, char_ignition_T=650.0, char_onset_T=550.0, flame_spread=0.004,
                 burn_flux=0.012, char_flux=0.0025, char_yield=0.25, ash_frac=0.04, o2_vol=1.2, hc_vol=14e6, hc_char=30e6, smoke_yield=0.01,
                 source='건조 침엽수 어림(미검증). 절삭 강도: 결 직각 압축·전단 강도 4~10 MPa 어림. 절삭 에너지 20 J/cm3 어림(미검증). '
                        '결(S01 축약, 물체의 grain): 결을 품는 홈(켜기)은 절삭 강도·에너지가 결을 끊는 홈(자르기)의 약 0.4~0.5배(어림). '
                        '결을 따라 쪼개는 파괴 에너지 G_TL 약 300 J/m2(침엽수 모드 I 150~400), 결을 끊는 파괴 약 15 kJ/m2(어림). '
                        '휨 강도(파괴 계수) 60 MPa(건조 침엽수 40~100). 찍기(결 끊기) 0.5 MJ/m²: 잘린 단면 넓이당 돌도끼 타격 에너지(Chalain 지름 20 cm 버드나무 30~60분·덴마크 30 cm 참나무 30분, 타격 약 40 J·분당 약 40번 어림 → 0.1~3 MJ/m², 강철 도끼는 2~4.5배 빠름). 영률은 결 방향 값. 접촉 강성 1 GPa: 결 직각 영률·국소 눌림(0.5~1 GPa, 어림), 충돌 에너지 나눔에 쓴다'
                        '열: k 0.12 W/mK, c 1,700 J/kgK. 연소: 발화(불씨) 약 600 K, 숯 발화 650 K, 탄화 시작 550 K, 불꽃 질량 유속 12 g/m²s, 숯 2.5 g/m²s, '
                        '숯 수율 25%, 숯의 재 4%, 휘발분 연소열 14 MJ/kg(나무 18 MJ/kg − 숯 몫), 숯 30 MJ/kg, 산소 1.2 kg/kg 휘발분, 연기 1%. '
                        '불꽃 확산 4 mm/s. 모두 사전 지식 어림(미검증, C 등급은 문헌 확인 뒤)'),
    'soil': dict(density=1500.0, friction=0.6, restitution=0.0, rolling=0.05, color=(0.40, 0.33, 0.25),
                 youngs=5e7, poisson=0.3,
                 porosity=0.43, field_capacity=0.27, wilting=0.12, Ks=3.7e-6, bucket_depth=0.5, nitrogen=0.005, dig_strength=1e6, dig_energy=5e5,
                 source='지면. 무른 땅의 구름 저항이 단단한 면보다 크다는 어림. 다진 흙 Y 10~100 MPa(미검증). '
                        '수문: 양토(Rawls 1982: 공극률 0.43, 포장 용수량 0.27, 위조점 0.12, 포화 투수 3.7e-6 m/s = 13 mm/h), 뿌리층 0.5 m(어림). 식물이 쓸 수 있는 질소 5 g/m²(50 kg/ha, 어림·미검증). 파기(A89): 날 압력 1 MPa(양토 관입 저항 0.5~2 MPa) 넘어야 파이고, 흙 1 m³에 마찰 일 0.5 MJ(손으로 파는 일 어림·미검증)'),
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
                 yield_wet=2e4, yield_dry=1e8, adhesive=dict(kind='wet', f_plastic=0.12, tau_dry=2e6), sinter_A=1.54e+09, sinter_Ea=2.0e5, sinter_T=723.0, leak_A=3e-6, fired='fired_clay',
                 source='점토(물 18%의 빚을 수 있는 점토, EXP05 M04 S01). 소성 항복 응력 젖음 20 kPa(손으로 빚는 점토 10~50 kPa 어림) ~ 마름 100 MPa. '
                        '굽기(도자기화): 450 °C 위에서 Arrhenius(E_a 200 kJ/mol, 600 °C 10분에 다 바뀜). 노천 소성 토기가 물을 담게 되는 것은 소결(800 °C~)이 아니라 점토 광물의 탈수(450~700 °C)다(사전 지식·미검증, 위임 결정 A65). '
                        '덜 구운 그릇의 스밈을 구멍 넓이 3 mm² × (1 − 구운 정도)로 둔다(날 그릇이 1~3분에 다 샌다는 어림, A66). '
                        '이음(S06, A95): 물 12%(소성 한계 어림) 위의 점토끼리 눌러 붙고, 이음 세기 = min(항복 응력, 마른 이음 2 MPa)(마른 점토 휨 강도 1~5 MPa 어림·미검증)'),
    'fired_clay': dict(density=1800.0, friction=0.6, restitution=0.1, rolling=0.05, color=(0.70, 0.38, 0.25),
                       youngs=2e10, poisson=0.25, fracture_energy=20.0, k=0.8, c=900.0, emissivity=0.9, impact_modes='stone', joint_tau=1e7,
                       source='구운 점토(토기). Y 10~30 GPa, 깨지는 재료(어림·미검증). 젖어서 이어 붙인 뒤 구운 이음의 전단 강도 10 MPa(A95, 어림·미검증)'),
    'flesh': dict(density=1050.0, friction=0.5, restitution=0.05, rolling=0.05, color=(0.58, 0.31, 0.23),   # 날고기 살(A162): 소 등심 L* 41 a* 26.5 b* 23.5(진열 중 실측) → sRGB. 동물 몸 겉은 털빛(animals.FUR)
                  youngs=1e6, poisson=0.45, cut_strength=2e6, cut_energy=5e5, k=0.45, c=3500.0, emissivity=0.95,
                  blunt_lethal=4.0, vital_frac=0.35,
                  cook=dict(T=330.0, A=2.8e12, Ea=1.0e5, cooked='cooked_flesh'), rot=dict(k20=5.8e-6, Q10=3.0, loss=0.6), food=dict(E=5.0e6, water=0.74, sda=0.20),
                  taste=(0.0, 0.006, 0.0, 0.0003),        # 맛(A117) kg/kg 단·신·쓴·감칠: 고기 젖산 약 0.6%, 유리 글루탐산 약 0.03%(어림)
                  source='동물 몸·사체(털가죽 + 살, 한 재료로, G03 EXP07). 연조직 Y 1 MPa 어림. 가죽 절삭 강도 약 2 MPa, 살을 자르는 에너지 '
                         '약 1.5 kJ/m²를 홈 너비 3 mm로 나눈 5e5 J/m³(어림·미검증). 둔기 치사 에너지 4 J/kg, 급소 깊이 = 몸 두께의 0.35(어림·미검증). '
                         '익음(A85): 57 °C 위 Arrhenius(E_a 100 kJ/mol, 70 °C에서 10분에 다 익음 — 고기 단백질 변성 어림). 부패: 20 °C에서 하루 약 40%(2일 시간 상수), '
                         'Q10 3(4 °C에서 약 6배 느림), 다 썩으면 처음 질량의 60%가 분해 기체·물로(어림·미검증). '
                         '먹기(A103): 사슴고기 날것 약 120 kcal/100 g = 5.0 MJ/kg, 수분 74%(식품 성분표 어림, 사전 지식). '
                         '소화 비용 sda(A138) 0.20: 식이 열 생성이 단백질 에너지의 20~30%·지방 0~3%(Westerterp 2004), 사슴고기 에너지의 약 75%가 단백질'),
    'cooked_flesh': dict(density=1000.0, friction=0.5, restitution=0.05, rolling=0.05, color=(0.42, 0.26, 0.15),
                         youngs=2e6, poisson=0.45, cut_strength=1.5e6, cut_energy=4e5, k=0.45, c=3300.0, emissivity=0.95, rot=dict(k20=2.9e-6, Q10=3.0, loss=0.6),
                         food=dict(E=6.6e6, water=0.65, sda=0.17), taste=(0.0, 0.005, 0.0003, 0.0006),   # 맛(A117): 익히면 감칠맛이 늘고 마이야르 쓴맛이 조금(어림)
                         source='익은 고기(C04, A85). 날것보다 단단하고 덜 썩는다(부패 속도 절반, 어림·미검증). 먹기(A103): 구운 사슴고기 약 158 kcal/100 g = 6.6 MJ/kg, 수분 65%(식품 성분표 어림). '
                                '소화 비용 sda 0.17(A138): 익힌 고기의 식이 열 생성이 날것보다 13% 낮다(비단뱀, Boback 2007 · Carmody 2011 인용)'),
    'seed': dict(density=1200.0, friction=0.5, restitution=0.2, rolling=0.05, color=(0.62, 0.50, 0.30), youngs=5e8, poisson=0.3,
                 food=dict(E=1.37e7, water=0.13, sda=0.10),                                   # 먹기(A103): 밀 낟알 약 327 kcal/100 g, 수분 13%(식품 성분표 어림). sda(A138): 녹말 5~10%·단백질 20~30%의 가중 어림
                 taste=(0.015, 0.001, 0.0002, 0.0),                                 # 맛(A117): 밀 당류 약 1.5%(어림)
                 plant=dict(T_base=8.0, T_opt=25.0, T_max=38.0, beta_germ=0.4, beta_dry=0.15, imbibe=1.0, tt_germ=40.0, tt_emerge=60.0, tt_flower=600.0, tt_mature=1100.0,
                            rue=1.3e-3, wue=4e-3, sla=25.0, f_leaf=0.5, k_ext=0.6, a_max=0.15, a_shoot=0.75, a_fruit=0.7, wf_shoot=4.0, n_frac=0.03,
                            h_max=0.55, shoot_h=0.02, stem_w=0.008, stem_material='plant_stem', seed_half=(0.005, 0.007, 0.010), detach_F=4.0, max_seeds=36),
                 source='콩 꼴 한해살이 씨앗(지름 약 1.4 × 2 cm, 1.8 g)과 그 식물(G02 단순화, A71). 온도: 기준 8 °C, 최적 25 °C, 상한 38 °C. '
                        '씨앗은 제 질량만큼 물을 먹어야 튼다(콩 어림). 고인 물이나 젖은 흙(β ≥ 0.4)에서 먹고 흙이 마르면(β < 0.15) 날아간다. 수열 시간: 싹 틈 40 °C·일, 돋음 60, 꽃 600, 여묾 1100 °C·일(봄에 심으면 약 100일). '
                        '빛 이용 효율 1.3 g 마른 물질/MJ PAR, 증산 효율 4 g/kg 물, 비엽면적 25 m²/kg(마른 줄기잎의 잎 몫 0.5), 소광 계수 0.6, 한 포기 몫 0.15 m², '
                        '줄기잎 배분 0.75(꽃 뒤 열매 0.7), 조직 물 4 kg/kg, 질소 3%, 꼭지 끊는 힘 4 N. 모두 사전 지식 어림(미검증, C 등급은 문헌 확인 뒤)'),
    'plant_stem': dict(density=700.0, friction=0.6, restitution=0.1, rolling=0.05, color=(0.30, 0.50, 0.20), youngs=1e8, poisson=0.3,
                       source='풀 줄기(정적 몸, 질량은 식물 장부). 색은 잎을 대신한다(시각 프록시, 잎은 그리지 않음)'),
    'sandstone': dict(density=2300.0, friction=0.6, restitution=0.1, rolling=0.03, color=(0.72, 0.62, 0.48), youngs=15e9, poisson=0.2,
                      fracture_energy=30.0, k=2.5, c=800.0, emissivity=0.9, impact_modes='stone', wear=2e-10, abrasive=10.0,
                      source='사암(갈돌·숫돌, S04 마모 A88). 밀도 2.3 g/cm³, Y 10~20 GPa. 마모: 같은 마찰 일에 부싯돌을 화강암끼리보다 10배 깎고(모래알 연마) 자신은 '
                             '화강암의 20배 닳는다. 부싯돌 날을 사암에 갈아 2시간(마찰 7.5 W)에 약 3 cm³ 덜어 내는 어림(미검증)'),
    'ice': dict(density=917.0, friction=0.05, restitution=0.1, rolling=0.01, color=(0.82, 0.88, 0.94), youngs=9e9, poisson=0.33,
                fracture_energy=1.0, k=2.2, c=2100.0, emissivity=0.97, melt=dict(T=273.15, L=3.34e5), impact_modes='stone',
                source='얼음(M04, A86): 밀도 917 kg/m³, 녹는점 273.15 K, 잠열 334 kJ/kg, k 2.2 W/mK, c 2.1 kJ/kgK(물성 표준값). '
                       '마찰 0.05(젖은 얼음 0.02~0.1), K_Ic 약 0.1 MPa√m → G_c 약 1 J/m²(어림)'),
    'obsidian': dict(density=2400.0, friction=0.4, restitution=0.1, rolling=0.02, color=(0.08, 0.08, 0.10), youngs=70e9, poisson=0.17,
                     fracture_energy=4.0, k=1.3, c=840.0, emissivity=0.9, impact_modes='stone', wear=8e-12, abrasive=1.0,
                     source='흑요석(화산 유리, M01): 밀도 2.4 g/cm³, Y 약 70 GPa, K_Ic 약 0.7 MPa√m → G_c 약 4 J/m²(부싯돌보다 잘 깨지고 날이 더 예리하다). 어림·미검증'),
    'basalt': dict(density=2900.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.25, 0.25, 0.25), youngs=70e9, poisson=0.25,
                   fracture_energy=60.0, k=1.7, c=840.0, emissivity=0.9, impact_modes='stone', wear=6e-12, abrasive=2.0,
                   source='현무암(망치돌·갈판, M01): 밀도 2.9 g/cm³, Y 60~80 GPa, K_Ic 약 2 MPa√m → G_c 약 60 J/m²(질겨 망치돌에 맞다). 어림·미검증'),
    'bone': dict(density=1900.0, friction=0.4, restitution=0.3, rolling=0.03, color=(0.88, 0.85, 0.76), youngs=17e9, poisson=0.3,
                 fracture_energy=1500.0, cut_strength=5e7, cut_energy=5e7, k=0.5, c=1300.0, emissivity=0.9, impact_modes='wood_hard', wear=5e-11, abrasive=0.5,
                 source='뼈(피질골, M01): 밀도 1.9 g/cm³, Y 15~20 GPa, 파괴 인성 약 2~5 MPa√m(질기다, G_c 약 1.5 kJ/m²). 절삭 강도 50 MPa(돌날로 긁어 다듬는다). 어림·미검증'),
    'hide': dict(density=1100.0, friction=0.7, restitution=0.0, rolling=0.05, color=(0.55, 0.40, 0.28), youngs=5e7, poisson=0.4,
                 tensile_strength=2e7, cut_strength=3e6, cut_energy=8e5, k=0.2, c=2500.0, emissivity=0.95, rot=dict(k20=1.0e-6, Q10=3.0, loss=0.5),
                 source='날가죽·가죽끈(S05 감기·M01): 인장 강도 10~30 MPa, 절삭 강도 약 3 MPa. 날가죽은 살보다 느리게 썩는다(어림·미검증)'),
}
SKIN = MATERIALS['skin']['color']
MATERIALS['resin'] = dict(density=1070.0, friction=0.6, restitution=0.1, rolling=0.05, color=(0.55, 0.30, 0.08), youngs=1e9, poisson=0.35, k=0.15, c=1800.0, emissivity=0.9,
                          adhesive=dict(kind='melt', T_soft=343.15, soft_yield=1e4, tau=1e6),
                          source='송진(소나무 수지) 덩이(S06 접착, A95): 밀도 1.07 g/cm³, k 0.15 W/mK, c 1.8 kJ/kgK. 70 °C 위에서 무르고(연화점 60~80 °C) 무른 송진의 항복 응력 10 kPa, '
                                 '굳은 이음의 전단 강도 1 MPa(송진·밀랍 접착제 겹침 전단 0.5~2 MPa 어림). 모두 어림·미검증. 타지 않는다(shortcut: 송진은 잘 탄다)')
MATERIALS['foliage'] = dict(density=80.0, friction=0.8, restitution=0.05, rolling=0.2, color=(0.22, 0.38, 0.16), youngs=1e6, poisson=0.3, k=0.1, c=2000.0, emissivity=0.95,
                            source='나무 수관(잎·잔가지 덩이, A96 자연 채우기): 겉보기 밀도 80 kg/m³(잎 덩이 어림). 단단한 볼록 덩이로 둔다(타지 않는다: shortcut). 모두 어림·미검증')
MATERIALS['bark'] = dict(MATERIALS['wood'], density=450.0, color=(0.42, 0.33, 0.24), tensile_strength=1.5e7, youngs=2e9, cut_strength=3e6, cut_energy=6e6,
                         source='나무껍질(속껍질 끈·불쏘시개, M01·S05): 밀도 0.45 g/cm³, 인장 강도 약 15 MPa(속껍질 섬유). 연소 값은 나무를 따른다(어림·미검증)')
MATERIALS['grass'] = dict(MATERIALS['wood'], density=150.0, color=(0.70, 0.65, 0.40), youngs=5e8, cut_strength=1e6, cut_energy=1e6, tensile_strength=8e6,
                          ignition_T=570.0, flame_spread=0.02, abrasive=0.1,
                          source='마른 풀(불쏘시개·깔개·꼰 끈, M01): 다발 밀도 0.15 g/cm³, 불이 빨리 번진다(나무의 5배), 발화 약 570 K. 나머지 연소 값은 나무를 따른다(어림·미검증)')


def get(name):
    return MATERIALS[name]
