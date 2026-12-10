"""영역 두 단계(ARCHITECTURE 6.3절, W02·W04): 개체 반경 64 m 안은 상세(Jolt 몸체), 밖은 집계. 전환은 장부 이체로만 한다.
잠든 몸체만 기록(자세·revision·형상·재료)으로 얼린다. 집계 재고(분진 등)는 청크 계정으로 합쳐 넘기고, 되돌릴 때 시드로 정한 규칙으로 나눈다."""
import numpy as np
from ..k_mech import agents as ka

CHUNK = 128.0


def chunk_of(x, y):
    return (int(np.floor((x + 4096.0) / CHUNK)), int(np.floor((y + 4096.0) / CHUNK)))


class Regions:
    def __init__(self, world, radius=64.0):
        self.w, self.radius = world, radius
        self.frozen = {}             # 물체 -> 몸체를 다시 만들 기록
        self.cells = {}              # (청크) -> 상세 분진 칸 배열(가짜 필드, kg). 장부 계정 ('dust', 청크, 'detail')
        self.detail = set()          # 상세 단계 청크

    def centers(self):
        ids = np.array([a['torso'] for a in self.w.agents], np.uint32)
        return self.w.core.poses64(ids)[:, :2] if len(ids) else np.zeros((0, 2))

    def update(self):
        """제어 틱 경계에서 부른다. 물체 번호 순서로 처리해 결과가 방문 순서와 무관하다."""
        C = self.centers(); w = self.w
        def near(p): return len(C) and np.min(np.hypot(*(C - p[:2]).T)) <= self.radius
        live = sorted(o for o, r in w.objects.items() if r['body'] is not None)
        X = w.core.poses64(np.array([w.objects[o]['body'] for o in live], np.uint32)) if live else np.zeros((0, 13))
        for o, x in zip(live, X):
            b = w.objects[o]['body']
            if not near(x) and not w.core.is_active(b): self.freeze(o, x)
        for o in sorted(self.frozen):
            if near(self.frozen[o]['pose']): self.thaw(o)

    def freeze(self, o, x):
        w = self.w; b = w.objects[o]['body']; s = w.core.spec(b)
        self.frozen[o] = dict(pose=x[:7].copy(), spec=s)
        w.core.remove_body(b); w.objects[o]['body'] = None; del w.body_obj[b]

    def thaw(self, o):
        w = self.w; r = self.frozen.pop(o); s = r['spec']
        b = w.core.add_body(s['kind'], np.asarray(s['p'], np.float32), r['pose'][:3], r['pose'][3:7].astype(np.float32), ka.DYNAMIC, ka.L_MOVING,
                            s['friction'], s['restitution'], s['rolling'], s['mass'], np.asarray(s['inertia'], np.float32), s['allow_sleep'], s['linear_cast'], o, False)
        w.core.set_rev(b, s['rev']); w.objects[o]['body'] = b; w.body_obj[b] = o

    # ---- 집계 재고 전환(가짜 분진 필드) ----
    def open_dust(self, chunk, cells):
        """상세 분진 칸을 만든다(세계를 만들 때만). 장부에는 칸 합을 한 계정으로 둔다(배열 모듈 규칙, 6.1절)."""
        self.cells[chunk] = np.asarray(cells, float); self.detail.add(chunk)
        self.w.ledger.open(('dust', chunk, 'detail'), float(self.cells[chunk].sum())); self.w.ledger.open(('dust', chunk, 'aggregate'))

    def to_aggregate(self, chunk):
        led = self.w.ledger; amt = led[('dust', chunk, 'detail')]
        led.transfer(('dust', chunk, 'detail'), ('dust', chunk, 'aggregate'), amt)
        self.cells[chunk] = np.zeros_like(self.cells[chunk]); self.detail.discard(chunk)

    def to_detail(self, chunk, seed, tick):
        """집계 → 상세: (세계 시드, 청크, 틱)으로 정한 디리클레 분배. 칸 합 = 이체한 양(마지막 칸이 나머지를 받는다)."""
        led = self.w.ledger; amt = led[('dust', chunk, 'aggregate')]
        rng = np.random.default_rng([seed, chunk[0], chunk[1], tick])
        f = rng.dirichlet(np.ones(self.cells[chunk].size)); c = f * amt; c[-1] = amt - np.sum(c[:-1])
        led.transfer(('dust', chunk, 'aggregate'), ('dust', chunk, 'detail'), amt)
        self.cells[chunk] = np.maximum(c, 0.0).reshape(self.cells[chunk].shape); self.detail.add(chunk)
