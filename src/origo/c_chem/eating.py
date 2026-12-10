"""먹기(I02 확장 섭취, B BP1, A103·A127): 먹기 명령(eat)이 켜졌고 쥔 물체가 입술에 닿으면 문다. 모델은 재료 이름으로 갈리지 않는다:
무른 것(영률 SOFT_Y 이하)은 베어 씹어 삼키고, 물성 'food'가 있으면 수분·에너지가 몸에 든다(없으면 0: 씹어 삼켜도 배가 차지 않는다).
- 입술에 닿음(lips): 입 점이 쥔 물체 볼록 껍질 안이거나 겉에서 LIP 안. 입 촉각(닿음·온도·이가 들어간 깊이)도 이것으로 잰다.
- 한 입 BITE kg, 다음 입은 CHEW s 뒤(씹고 삼킨다: 연구 어림 한 입 약 10 g, 분당 약 5번). 물체가 1.5입보다 가벼우면 통째로 삼킨다.
  아니면 물체 무게 중심에서 입 쪽 방향에 수직인 평면으로 입 쪽 BITE 몫을 잘라 낸다(형상 변경, 잘린 질량은 개체 몸 계정 ('body', 'food', k)로).
- 감각 eaten = (질량, 수분 = 질량 × food.water, 에너지 = 질량 × food.E, 독성 = 질량 × 썩음 정도 r)(익힌 것은 HEAT_STABLE 몫, A138). 에너지는 소화 비용을 빼기 전 값이다(생리가 food.sda 몫을 몸 열로 뺀다).
- 감각 taste(A117) = 재료의 맛 성분 taste(단맛·신맛·쓴맛·감칠맛 kg/kg) + r × (0, ROT_SOUR, ROT_BITTER, 0)(썩으면 산·아민이 는다, 어림). 문 틱에만.
shortcut: 입은 점이다(이빨 자국 모양 없이 평면으로 잘린다). 먹을 것이 아닌 것은 맛이 없다(재료 taste 없음). 씹는 동안 입이 막히지 않는다(마시기와 같이 할 수 있다)."""
import numpy as np
from ..m_matter import materials

BITE = 0.010              # 한 입 kg
CHEW = 12.0               # 한 입 씹는 시간 s
LIP = 0.01                # 입술: 쥔 물체 겉이 입 점에서 이 안이면 닿았다(A127, 예전에는 꼭짓점 8 cm라 큰 물체는 귀퉁이만 물렸다)
BITE_F, BITE_A = 300.0, 1e-4   # 무는 힘 N(어른 어금니 최대 약 500~700 N의 절반쯤, 어림), 이가 닿는 넓이 m²(어림): 이가 들어간 깊이 = 힘 / (영률 × 넓이)
DEPTH_MAX = 0.01          # 깊이 감각 상한(한 입 두께쯤)
SOFT_Y = 1e9              # 이보다 무른 재료(영률 Pa)만 베어 문다(어림: 고기·가죽·잎·풀·흙·점토·씨앗. 나무·뼈·돌·얼음·숯은 아니다)
RETRY = 0.5               # 단단한 것을 다시 무는 간격 s
ROT_SOUR, ROT_BITTER = 0.02, 0.005   # 다 썩은 고기의 신맛·쓴맛 더함(kg/kg, 어림)


def account(k): return ('body', 'food', int(k))


def lips(w, k, mouth):
    """개체 k가 쥔 물체 가운데 입술에 닿은 것(입 점이 물체 볼록 껍질 안이거나 겉에서 LIP 안). 없으면 None. 쥔 물체는 제 몸과 부딪치지 않아(3.5절) 접촉 힘이 없다:
    닿음은 거리로 잰다. shortcut: 볼록 껍질로 재서 오목한 물체(그릇 속)도 닿은 것으로 본다. 쥐지 않은 것(땅·사체)은 몸통 촉각 칸이 느낀다."""
    best = None
    for h in range(2):
        b = w.core.gripped(k, h); o = w.body_obj.get(int(b)) if b >= 0 else None
        if o is None: continue
        g = w.geom.get(o); key = (o, g['rev']); hulls = w.bodywater.hulls
        if key not in hulls:
            from scipy.spatial import ConvexHull
            hulls[key] = ConvexHull(np.asarray(g['V'] if 'V' in g else g['Vh'], float)).equations   # 몸체 좌표 면: n·x + d ≤ 0이 안
        R, x = w.body_frame(o); E = hulls[key]; s = float((E[:, :3] @ (R.T @ (mouth - x)) + E[:, 3]).max())   # 가장 바깥 면까지(겉 밖이면 거리 이하)
        if s <= LIP and (best is None or s < best[1]): best = (o, s)
    return None if best is None else best[0]


def bite(w, k, mouth, next_tick):
    """개체 k가 입술에 댄 쥔 물체를 문다. next_tick: 다음 입을 물 수 있는 틱. 반환: (eaten 4, taste 4, 새 next_tick, 이가 들어간 깊이 m(문 틱만, 아니면 0)).
    무른 것(영률 SOFT_Y 이하)은 한 입 베어 씹어 삼킨다(먹을 것이 아니면 수분·에너지 0). 단단한 것은 이가 들어가지 않는다(RETRY s 뒤 다시 문다)."""
    out = np.zeros(4)
    if w.clock.tick < next_tick: return out, np.zeros(4), next_tick, 0.0
    o = lips(w, k, mouth)
    if o is None: return out, np.zeros(4), next_tick, 0.0
    mat = materials.get(w.objects[o]['material']); fd = mat.get('food', {})
    depth = min(DEPTH_MAX, BITE_F / (mat['youngs'] * BITE_A))
    if mat['youngs'] > SOFT_Y: return out, np.zeros(4), w.clock.tick + int(round(RETRY / 0.002)), depth
    V = w.mesh_world(o)[0]; L = w.ledger; acc = account(k)
    if acc not in L.index: L.open(acc, 0.0)
    m0 = L[('object', o)]; r = w.food.toxicity(o)
    rot = w.food.st.get(o, {}).get('r', 0.0)                                # 맛은 익혀도 남는다(산·아민)
    if m0 <= 1.5 * BITE:                                                   # 통째로
        w.remove_object(o, acc); got = m0
    else:
        got = _cut(w, o, V, mouth, BITE, acc)
        s = w.food.st.get(o)
        if s is not None: s['m0'] *= (m0 - got) / m0                       # 썩음 손실은 남은 몫에서
    water, E = got * fd.get('water', 0.0), got * fd.get('E', 0.0)
    out += (got, water, E, got * r)
    w.physio.ingest(k, water, E, got * r, fd.get('sda', 0.0))
    taste = np.asarray(mat.get('taste', (0.0,) * 4), float) + rot * np.array([0.0, ROT_SOUR, ROT_BITTER, 0.0])
    return out, taste, w.clock.tick + int(round(CHEW / 0.002)), depth


def _cut(w, o, Vw, mouth, kg, dst):
    """물체 o의 입 쪽 kg 몫을 잘라 낸다(입 방향에 수직인 평면, 이분법). 잘린 질량."""
    import manifold3d as m3
    from ..m_matter.geometry import hull_mesh, mesh_mass_props
    g = w.geom.get(o); R, x = w.body_frame(o); rho = materials.get(w.objects[o]['material'])['density']
    d = R.T @ (mouth - Vw.mean(0)); d /= np.linalg.norm(d) + 1e-12             # 몸체 좌표의 입 방향
    body = m3.Manifold.hull_points(np.asarray(g['V'], float)); e = g['V'] @ d; lo, hi = float(e.min()), float(e.max())
    m_all = mesh_mass_props(g['V'], g['F'], rho)[0]; keep = None
    for _ in range(30):                                                    # 입 쪽(d·x > c)이 kg가 되는 c
        c = 0.5 * (lo + hi); P = body.split_by_plane(d.tolist(), c)[1]    # [1]: 법선 반대쪽(남는 쪽)
        m_keep = P.volume() * rho
        if m_all - m_keep > kg: lo = c
        else: hi = c; keep = P
    if keep is None or keep.is_empty(): w.remove_object(o, dst); return m_all
    hm = hull_mesh(keep.to_mesh64().vert_properties[:, :3]); m_obj = w.ledger[('object', o)]
    b = w.objects[o]['body']; w.geom.edit(o, hm.vertices, hm.faces, w.core, w.ledger, b, dst); w.changed.add(b)
    return m_obj - w.ledger[('object', o)]
