"""S02 타격 파쇄(축약 모델). 입력은 코어의 충돌 사건(첫 10 ms 창 충격량, 접근 속도 v_n, 점, 법선, 상대 속도, 창 끝의 정상 상태 힘).
- 충돌 에너지 E = ½·μ·v_n²(μ = 두 물체의 환산 질량, 정적 물체는 무한). 엔진 충격량을 쓰지 않는다: 돌끼리의 Hertz 접촉 시간(약 0.1 ms)은
  팔이 반응하는 시간보다 훨씬 짧아 쥔 손·팔의 질량이 충돌에 들지 않는데, 강체 엔진은 쥐기·관절 구속으로 팔 전체를 한 스텝에 멈춘다
  (ACCURACY_TARGET '소비자 값은 실제 재료로'). 창 충격량은 진단으로만 남긴다.
- E를 두 물체의 탄성 유연도 (1−ν²)/Y 비로 나눈다(Hertz 접촉에서 각 물체가 저장하는 몫).
- 균열 면적 A_req = η·E_i / G_c. 균열 평면은 표면과 원뿔 균열 각 γ를 이루며 접선 방향 t(16방향)로 기운다. 방향마다 타격점 아래 깊이 δ로 평면을 옮겨 단면 A(δ) ≤ A_req인 가장 깊은 δ를 찾고, 같은 에너지로 가장 깊이
  들어가는 방향(자유 면이 받쳐 주는 쪽)을 고른다. 타격점을 지나는 평면부터 A(0) > A_req면 그 방향은 열리지 않는다(둥근 면은 거의 모든 방향이
  막힌다). 한 충돌에서는 균열이 가장 깊이 들어가는 물체 하나만 깨진다. 에너지가 클수록 조각이 크다.
  shortcut: 균열은 평면 하나다(실제 조개껍질 모양 균열은 옆으로 좁다). 곧은 모서리를 치면 모서리 전체 길이로 뻗는다. 조각 모양이 감각으로
  틀려 보이면 원뿔 균열 + 볼록 분해로 바꾼다.
- 결과는 물성(Y, ν, G_c)·형상·충돌에서만 나온다. 재료 이름으로 갈리지 않는다.
- 결이 있는 재료(물성 split_energy, 물체 grain)는 쐐기 쪼개기다(S01 축약 '나무 결은 방향별 강도', EXP02): 날이 있는 도구(δ0 단면 폭 ≤ WEDGE_W)가
  치면 균열 평면은 날과 타격 방향을 품고, 결과 거의 나란하면 결을 따라 돈다. 파괴 에너지 G = G_결 + (G_끊음 − G_결)·(평면 법선·결)².
  균열 넓이 η_s·E_i / G는 같은 평면에 쌓이고(타격마다 깊어진다), 쌓인 넓이가 그 평면의 단면에 닿으면 둘로 갈라진다. 무딘 도구는 쪼개지 못한다.
  결을 끊는 찍기(벌목)는 물성 chop_energy(잘린 단면 넓이당 타격 에너지, V 홈 깎기 포함)로 쌓인다. 홈 입구는 깊이만큼 넓어 흩어진 타격을 받는다(A101).
- 상대가 눌려 무너지는 재료(물성 cut_strength: 나무·흙덩이·뼈)면 이 물체에 저장되는 탄성 에너지는 p²/2Y × 부피를 넘지 않는다(돌도끼가 나무를 쳐도 깨지지 않는다, A101).
  shortcut: 덜 갈라진 균열은 형상에 없다(보이지 않는다). 결은 곧다(옹이·뒤틀림 없음)."""
import math
import numpy as np
from .section import basis, section, edges, surface_along
from ..o_optics.scene import quat_mat

ETA = 0.015                  # 충돌 에너지 중 균열 표면으로 가는 비율(모델 계수, 어림·미검증: 손 타격 2~3 m/s에서 조각 2~5 cm가 되는 값)
GAMMA = math.radians(22.0)   # Hertz 원뿔 균열이 표면과 이루는 각(유리 원뿔 끼인각 136°에서, 사전 지식)
A_FLOOR = 2e-4               # 이보다 작은 균열(조각 약 2 cm 미만)은 보이는 결과가 없다(미세 손상, D9와 같은 크기)
ETA_SPLIT = 0.3              # 쐐기 타격 에너지 중 결을 따른 균열로 가는 비율(어림·미검증: 1 kg 돌도끼 6~9 m/s 한두 번에 지름 10 cm 통나무 끝이 갈라지는 값)
WEDGE_W = 2e-3               # 도구가 δ0 깊이에서 이 폭 이하면 날(쐐기)이다(30° 쐐기 0.3 mm, 반지름 3 cm 둥근 돌 약 11 mm)
KEEP_SPLIT = 0.02             # 새 타격이 기존 균열 평면에서 이 거리(벌어진 균열 입구로 쐐기가 미끄러져 드는 폭: 등 두께 3.5 cm 쐐기의 절반 남짓, 어림·미검증) 안이면 날 방향과 상관없이 그 균열을 넓힌다(쐐기가 열린 틈으로 들어간다)


def compliance(mat):
    """Hertz 접촉에서 물체가 저장하는 몫의 유연도. 국소 접촉 강성(contact_modulus: 나무는 결 직각·눌림)이 있으면 그것."""
    return (1 - mat.get('poisson', 0.3) ** 2) / mat.get('contact_modulus', mat['youngs'])


def tilt_dirs(V, p, n_in, d):
    """균열이 기울 수 있는 접선 방향 16개. 타격 방향은 법선 성분(에너지)과 맞은 점으로만 결과에 든다:
    바깥으로 스치는 타격도 안으로 미는 타격도 조각은 자유 면 쪽으로 떨어진다(형상이 정한다)."""
    u, v = basis(n_in); ph = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    return list(np.cos(ph)[:, None] * u + np.sin(ph)[:, None] * v)


def crack(V, E, p, n_in, d, A_req):
    """가장 쉬운 균열: 기울 수 있는 방향마다 A(δ) ≤ A_req인 가장 깊은 δ를 찾아, 같은 에너지로 가장 깊이 들어가는 방향을 고른다.
    타격점을 지나는 평면부터 A(0) > A_req인 방향은 열리지 않는다. 반환 (m, c, δ, A) 또는 None. 평면 m·x = c, 조각은 m·x > c 쪽."""
    dmax = 0.5 * float(((V - p) @ n_in).max())
    if dmax <= 0: return None
    best = None
    for t in tilt_dirs(V, p, n_in, d):
        m = -math.cos(GAMMA) * n_in + math.sin(GAMMA) * t
        area = lambda dl: section(V, E, m, m @ (p + dl * n_in))[0]
        if area(0.0) > A_req: continue
        if area(dmax) <= A_req: dl = dmax
        else:
            lo, hi = 0.0, dmax
            for _ in range(14):
                mid = 0.5 * (lo + hi)
                if area(mid) <= A_req: lo = mid
                else: hi = mid
            dl = lo
        a_ = area(dl)
        if a_ > 0 and (best is None or dl > best[2]): best = (m, float(m @ (p + dl * n_in)), dl, a_)
    return best


class Fracture:
    def __init__(self, world):
        self.w = world; self.log = []          # (틱, 물체, E_i, A_req, δ, 결과 물체 목록)

        self.cracks = {}                      # 물체 -> (몸체 좌표 평면 법선 m, c, 쌓인 넓이 m²)

    def state(self): return {k: (v[0].copy(), v[1], v[2]) for k, v in self.cracks.items()}
    def load(self, s): self.cracks = {k: (v[0].copy(), v[1], v[2]) for k, v in (s or {}).items()}

    def wedge(self, obj, tool_body, X0t, Ei, mat, n_in, p, X0):
        """쐐기 쪼개기(모듈 설명). 다루었으면 True(결이 있는 물체는 원뿔 균열로 가지 않는다)."""
        w = self.w; to = w.body_obj.get(tool_body)
        if ETA_SPLIT * Ei / mat['split_energy'] < A_FLOOR: return True      # 가장 쉬운 결 방향으로도 2 cm²가 안 되는 약한 충돌(형상 계산 전에 거른다)
        if to is None or 'V' not in w.geom.get(to): return True
        gt = w.geom.get(to); Et = gt.get('E')
        if Et is None: Et = gt['E'] = edges(gt['F'])
        Rt = quat_mat(np.asarray(X0t[3:7])[None])[0]; Vt = gt['V'] @ Rt.T + X0t[:3]
        from .cutting import tool_contact
        A, e0, L, W = tool_contact(Vt, Et, n_in)
        if A <= 0 or W > WEDGE_W: return True                             # 무딘 도구: 결을 벌리지 못한다
        R0 = quat_mat(np.asarray(X0[3:7])[None])[0]
        g = w.objects[obj]['grain']; pl = R0.T @ (p - X0[:3]); nl = R0.T @ n_in; el = R0.T @ e0
        m = np.cross(el, nl); m /= np.linalg.norm(m) + 1e-300
        c2 = float(m @ g) ** 2; Gs = mat['split_energy'] / ETA_SPLIT                # 넓이당 타격 에너지: 결 따라 G_결/η_s, 결 끊는 찍기는 chop_energy(V 홈 깎기 포함)
        if c2 < 0.5: m = m - (m @ g) * g; m /= np.linalg.norm(m); c2 = 0.0   # 결과 거의 나란한 균열은 결을 따라 돈다(결을 따른 파괴 에너지)
        Ge = Gs + (mat.get('chop_energy', mat['fracture_energy'] / ETA_SPLIT) - Gs) * c2
        A_add = Ei / Ge                                                   # 결 끊는 찍기는 한 번이 작아도 쌓인다(가벼운 접촉은 위 문턱에서 걸렀다)
        gg = w.geom.get(obj); Eo = gg.get('E')
        if Eo is None: Eo = gg['E'] = edges(gg['F'])
        cr = self.cracks.get(obj)
        keep = max(KEEP_SPLIT, np.sqrt(cr[2])) if cr is not None and float(cr[0] @ g) ** 2 >= 0.5 else KEEP_SPLIT   # 결 끊는 V 홈은 입구가 깊이만큼 넓다(shortcut: 깊이 ≈ √쌓인 넓이, 둥근 줄기 어림)
        if cr is not None and abs(cr[0] @ pl - cr[1]) < keep: m, c, acc = cr[0], cr[1], cr[2] + A_add
        elif cr is not None and A_add < cr[2]: return True                 # 다른 자리의 작은 타격은 더 깊은 균열을 지우지 않는다(물체마다 균열 하나)
        else: c, acc = float(m @ pl), A_add
        full = section(gg['V'], Eo, m, c)[0]
        self.log.append((w.clock.tick, obj, Ei, A_add, acc, full))
        if full <= 0: return True
        if acc < full: self.cracks[obj] = (m, c, acc); return True
        self.cracks.pop(obj, None)
        R, x = w.body_frame(obj); mw = R @ m; cw = float(mw @ (R @ (m * c) + x))
        Vm = w.mesh_world(obj)[0].mean(0); p0 = Vm - (mw @ Vm - cw) * mw           # 단면 가운데(둥근 줄기의 축)
        out = w.split_object(obj, mw, cw)
        if float(m @ g) ** 2 >= 0.5 and 'chop_energy' in mat and len(out) == 2: self.notch(out, mw, p0, -n_in)
        return True

    def notch(self, pieces, mw, p0, s):
        """찍어 끊은 자리의 V 홈(A101): 두 조각 끝에서 친 쪽(s) 45° 쐐기를 덜어 낸다(나무 부스러기 → 분진). 홈 꼭짓점은 단면 가운데.
        윗조각은 등 쪽 반만 그루터기에 얹혀 홈 쪽으로 기울었으면 쓰러진다(등 쪽으로 기운 나무는 밀어야 한다).
        shortcut: 부스러기는 물체가 아니라 분진이다. 홈은 끊어질 때 한 번에 생긴다(덜 찍힌 홈은 보이지 않는다, 쪼개기와 같음)."""
        w = self.w; s = s - (s @ mw) * mw; s /= np.linalg.norm(s) + 1e-300
        for o in pieces:
            if o not in w.objects or w.objects[o]['body'] is None: continue
            sg = 1.0 if (w.mesh_world(o)[0].mean(0) - p0) @ mw > 0 else -1.0
            nb = (s - sg * mw) / np.sqrt(2.0); cb = float(nb @ p0)
            for k in w.split_object(o, nb, cb):
                if k in w.objects and (w.mesh_world(k)[0].mean(0) @ nb) > cb: w.remove_object(k, w.dust(w.objects[k]['material']))

    def consume(self, rows):
        w = self.w
        for r in rows:
            a, b = int(r[2]), int(r[3]); p = r[4:7]; n = r[7:10]; vn = r[10]; vrel = r[12:15]
            if not vn > 0: continue
            mu = w.reduced_mass(a, b)
            if not mu > 0: continue
            E = 0.5 * mu * vn * vn
            ma, mb = w.body_material(a), w.body_material(b)
            if ma is None or mb is None: continue
            ca, cb = compliance(ma), compliance(mb)
            cand = []                                                       # 한 충돌에서는 균열이 가장 깊이 들어가는 물체 하나만 깨진다
            for bid, mat, share, n_in, d, X0 in ((a, ma, ca / (ca + cb), -n, vrel, r[16:23]), (b, mb, cb / (ca + cb), n, -vrel, r[23:30])):
                obj = w.body_obj.get(bid)
                if obj is None or 'fracture_energy' not in mat or w.objects[obj].get('static') or 'V' not in w.geom.get(obj): continue
                po = mb if bid == a else ma                                 # 상대가 눌려 무너지는 재료(절삭 강도)면 이 물체는 그 압력 이상으로 눌리지 않는다:
                if 'cut_strength' in po: share = min(share, po['cut_strength'] ** 2 / (2 * mat['youngs']) * w.ledger[('object', obj)] / mat['density'] / E)   # 저장 탄성 에너지 ≤ p²/2Y × 부피
                if 'split_energy' in mat and w.objects[obj].get('grain') is not None:          # 결이 있는 재료: 쐐기 쪼개기
                    other = b if bid == a else a; Xo = r[23:30] if bid == a else r[16:23]
                    self.wedge(obj, other, Xo, E * share, mat, n_in, p, X0); continue
                A_req = ETA * E * share / mat['fracture_energy']
                if A_req < A_FLOOR or np.linalg.norm(d) == 0: continue
                g = w.geom.get(obj); Ed = g.get('E')
                if Ed is None: Ed = g['E'] = edges(g['F'])
                R0 = quat_mat(np.asarray(X0[3:7])[None])[0]                 # 충돌 시작 스텝의 몸체 좌표에서 푼다
                pl, nl, dl = R0.T @ (p - X0[:3]), R0.T @ n_in, R0.T @ d
                nl /= np.linalg.norm(nl); dl /= np.linalg.norm(dl)
                pl = surface_along(g['V'], g['F'], pl, nl)                 # 접촉점은 한쪽 몸체 표면의 점이다: 이 몸체 표면으로
                cp = crack(g['V'], Ed, pl, nl, dl, A_req)
                if cp is not None: cand.append((cp[2], obj, cp, A_req, E * share))
            if not cand: continue
            _, obj, cp, A_req, Ei = max(cand, key=lambda c: c[0])
            R, x = w.body_frame(obj); m = R @ cp[0]
            out = w.split_object(obj, m, cp[1] + m @ x)
            self.log.append((w.clock.tick, obj, Ei, A_req, cp[2], out))
