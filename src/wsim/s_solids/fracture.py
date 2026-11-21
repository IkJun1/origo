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
- 결과는 물성(Y, ν, G_c)·형상·충돌에서만 나온다. 재료 이름으로 갈리지 않는다."""
import math
import numpy as np
from .section import basis, section, edges, surface_along
from ..o_optics.scene import quat_mat

ETA = 0.015                  # 충돌 에너지 중 균열 표면으로 가는 비율(모델 계수, 어림·미검증: 손 타격 2~3 m/s에서 조각 2~5 cm가 되는 값)
GAMMA = math.radians(22.0)   # Hertz 원뿔 균열이 표면과 이루는 각(유리 원뿔 끼인각 136°에서, 사전 지식)
A_FLOOR = 2e-4               # 이보다 작은 균열(조각 약 2 cm 미만)은 보이는 결과가 없다(미세 손상, D9와 같은 크기)


def compliance(mat):
    return (1 - mat.get('poisson', 0.3) ** 2) / mat['youngs']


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

    def state(self): return None
    def load(self, s): pass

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
