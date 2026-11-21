"""M01 재료 물성 표. 구현된 모델이 읽는 물성만 싣는다. 값은 사전 지식(미검증, C 등급 확인은 해당 실험에서).
모델 코드는 재료 이름으로 갈리지 않는다: 물성이 있으면 그 모델이 적용된다(파괴 에너지 → 취성 파괴, 절삭 강도 → 날로 잘림)."""
# 밀도 kg/m3, 마찰계수(자기 쌍), 반발계수(자기 쌍), 구름 저항 계수 μ_r(무차원, τ = μ_r·N·r)
# youngs Pa, poisson: 충돌 에너지를 두 물체의 탄성 유연도 (1−ν²)/Y 비로 나눈다(S02)
# fracture_energy J/m2: 취성 재료의 균열 표면 에너지 G_c = K_Ic²(1−ν²)/Y (S02)
# cut_strength Pa: 날 접촉 압력이 이를 넘으면 잘린다. cut_energy J/m3: 잘라 낸 부피당 일(S04)
# color: 렌더 반사색 RGB(시각 물성, 사전 지식). B에는 영상으로만 닿는다
MATERIALS = {
    'granite': dict(density=2650.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.50, 0.47, 0.44),
                    youngs=55e9, poisson=0.25, fracture_energy=38.0,
                    source='밀도·마찰: 일반 공학 표 어림(미검증). μ_r: 단단한 면 위 돌 구름 어림 0.01~0.05(미검증). '
                           'Y 50~70 GPa, K_Ic 1.2~1.6 MPa√m → G_c ≈ 38 J/m2(어림, 미검증)'),
    'flint': dict(density=2600.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.30, 0.28, 0.27),
                  youngs=80e9, poisson=0.15, fracture_energy=24.0,
                  source='부싯돌(처트). Y 70~90 GPa, K_Ic 1.2~1.8 MPa√m → G_c ≈ 24 J/m2(어림, 미검증). 밀도 2.6 g/cm3'),
    'wood': dict(density=600.0, friction=0.5, restitution=0.3, rolling=0.03, color=(0.55, 0.40, 0.25),
                 youngs=10e9, poisson=0.35, cut_strength=7e6, cut_energy=2e7,
                 source='건조 침엽수 어림(미검증). 절삭 강도: 결 직각 압축·전단 강도 4~10 MPa 어림. 절삭 에너지 20 J/cm3 어림(미검증)'),
    'soil': dict(density=1500.0, friction=0.6, restitution=0.0, rolling=0.05, color=(0.40, 0.33, 0.25),
                 youngs=5e7, poisson=0.3,
                 source='지면. 무른 땅의 구름 저항이 단단한 면보다 크다는 어림. 다진 흙 Y 10~100 MPa(미검증)'),
    'ochre': dict(density=2500.0, friction=0.6, restitution=0.1, rolling=0.03, color=(0.70, 0.25, 0.12),
                  youngs=1e9, poisson=0.3,
                  source='황토(산화철 점토) 덩이 어림(미검증). 안료(M02 확장, EXP10)'),
    'skin': dict(density=1000.0, friction=0.8, restitution=0.0, rolling=0.0, color=(0.75, 0.57, 0.45),
                 youngs=1e6, poisson=0.45,
                 source='개체 몸(손·팔). 연조직 Y 0.1~10 MPa 어림(미검증). 몸 쪽 충돌 에너지 몫을 정하는 데만 쓴다'),
}
SKIN = MATERIALS['skin']['color']


def get(name):
    return MATERIALS[name]
