"""M01 재료 물성 표. 구현된 모델이 읽는 물성만 싣는다. 값은 사전 지식(미검증, C 등급 확인은 해당 실험에서)."""
# 밀도 kg/m3, 마찰계수(자기 쌍), 반발계수(자기 쌍), 구름 저항 계수 μ_r(무차원, τ = μ_r·N·r)
# color: 렌더 반사색 RGB(시각 물성, 사전 지식). B에는 영상으로만 닿는다
MATERIALS = {
    'granite': dict(density=2650.0, friction=0.5, restitution=0.1, rolling=0.02, color=(0.50, 0.47, 0.44),
                    source='밀도·마찰: 일반 공학 표 어림(미검증). μ_r: 단단한 면 위 돌 구름 어림 0.01~0.05(미검증)'),
    'wood': dict(density=600.0, friction=0.5, restitution=0.3, rolling=0.03, color=(0.55, 0.40, 0.25),
                 source='건조 침엽수 어림(미검증)'),
    'soil': dict(density=1500.0, friction=0.6, restitution=0.0, rolling=0.05, color=(0.40, 0.33, 0.25),
                 source='지면. 무른 땅의 구름 저항이 단단한 면보다 크다는 어림(미검증)'),
    'ochre': dict(density=2500.0, friction=0.6, restitution=0.1, rolling=0.03, color=(0.70, 0.25, 0.12),
                  source='황토(산화철 점토) 덩이 어림(미검증). 안료(M02 확장, EXP10)'),
}
SKIN = (0.75, 0.57, 0.45)


def get(name):
    return MATERIALS[name]
