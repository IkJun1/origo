"""먹기(I02 확장 섭취, B BP1, A103): 먹기 명령(eat)이 켜졌고 쥔 물체가 입에 닿으면 문다. 모델은 재료 이름으로 갈리지 않는다: 물성 'food'가 있으면 먹힌다.
- 입에 닿음: 쥔 물체 꼭짓점이 입에서 REACH 안.
- 한 입 BITE kg, 다음 입은 CHEW s 뒤(씹고 삼킨다: 연구 어림 한 입 약 10 g, 분당 약 5번). 물체가 1.5입보다 가벼우면 통째로 삼킨다.
  아니면 물체 무게 중심에서 입 쪽 방향에 수직인 평면으로 입 쪽 BITE 몫을 잘라 낸다(형상 변경, 잘린 질량은 개체 몸 계정 ('body', 'food', k)로).
- 감각 eaten = (질량, 수분 = 질량 × food.water, 에너지 = 질량 × food.E, 독성 = 질량 × 썩음 정도 r).
- 감각 taste(A117) = 재료의 맛 성분 taste(단맛·신맛·쓴맛·감칠맛 kg/kg) + r × (0, ROT_SOUR, ROT_BITTER, 0)(썩으면 산·아민이 는다, 어림). 문 틱에만.
shortcut: 입은 점이다(이빨 자국 모양 없이 평면으로 잘린다). 먹지 않는 것(돌·나무)은 맛이 없다(핥기 없음). 씹는 동안 입이 막히지 않는다(마시기와 같이 할 수 있다)."""
import numpy as np
from ..m_matter import materials

BITE = 0.010              # 한 입 kg
CHEW = 12.0               # 한 입 씹는 시간 s
REACH = 0.08              # 쥔 물체 꼭짓점이 입에서 이 안이면 문다
ROT_SOUR, ROT_BITTER = 0.02, 0.005   # 다 썩은 고기의 신맛·쓴맛 더함(kg/kg, 어림)


def account(k): return ('body', 'food', int(k))


def bite(w, k, mouth, next_tick):
    """개체 k가 쥔 먹을 것을 문다. next_tick: 다음 입을 물 수 있는 틱. 반환: (eaten 4, taste 4, 새 next_tick)."""
    out = np.zeros(4)
    if w.clock.tick < next_tick: return out, np.zeros(4), next_tick
    for h in range(2):
        b = w.core.gripped(k, h); o = w.body_obj.get(int(b)) if b >= 0 else None
        if o is None: continue
        mat = materials.get(w.objects[o]['material']); fd = mat.get('food')
        if fd is None: continue
        V = w.mesh_world(o)[0]
        if np.linalg.norm(V - mouth, axis=1).min() > REACH: continue
        L = w.ledger; acc = account(k)
        if acc not in L.index: L.open(acc, 0.0)
        m0 = L[('object', o)]; r = w.food.toxicity(o)
        if m0 <= 1.5 * BITE:                                               # 통째로
            w.remove_object(o, acc); got = m0
        else:
            got = _cut(w, o, V, mouth, BITE, acc)
            s = w.food.st.get(o)
            if s is not None: s['m0'] *= (m0 - got) / m0                   # 썩음 손실은 남은 몫에서
        out += (got, got * fd['water'], got * fd['E'], got * r)
        w.physio.ingest(k, got * fd['water'], got * fd['E'], got * r)
        taste = np.asarray(mat.get('taste', (0.0,) * 4), float) + r * np.array([0.0, ROT_SOUR, ROT_BITTER, 0.0])
        return out, taste, w.clock.tick + int(round(CHEW / 0.002))
    return out, np.zeros(4), next_tick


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
