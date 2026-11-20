"""렌더 전용 SAPIEN 장면(렌더·관찰자 프로세스가 같이 쓴다). 메시는 Jolt 충돌 형상의 삼각형(보이는 것 = 부딪히는 것, A2)."""
import numpy as np

TILE = 16.0


def tri_mesh(sapien, tris, mat):
    V = np.ascontiguousarray(tris.reshape(-1, 3), np.float32); F = np.arange(len(V), dtype=np.uint32).reshape(-1, 3)
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-20
    return sapien.render.RenderShapeTriangleMesh(V, F, np.repeat(n, 3, 0).astype(np.float32), np.zeros((len(V), 2), np.float32), mat)


def quat_mat(q):
    w, x, y, z = q.T
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y), 2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
                     2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1).reshape(-1, 3, 3)


class RenderScene:
    """칸(slot)마다 물체를 따로 그리거나(깨어 있음, 갓 잠듦), 16 m 타일의 정적 메시에 묶는다(4.2절). 칸 상태는 배열로 둔다."""

    def __init__(self, pkg, n_slots):
        import sapien
        self.sapien = sapien
        self.scene = sapien.Scene()
        self.scene.set_ambient_light([0.3, 0.3, 0.3]); self.scene.add_directional_light([0.3, 0.2, -1], [1, 1, 1], shadow=False)
        self.mat = sapien.render.RenderMaterial(base_color=[0.5, 0.45, 0.4, 1])
        self.add_static(pkg['terrain'])
        self.tris = {}; self.mesh_rev = np.full(n_slots, -1, np.int64)
        self.known = np.zeros(n_slots, bool); self.free_ = np.zeros(n_slots, bool); self.tile_of = {}   # slot -> 타일 열쇠
        self.ent = {}; self.asleep = np.zeros(n_slots, bool)
        self.tiles = {}; self.rebuilds = 0
        for s, (rev, t) in pkg['meshes'].items(): self.set_mesh(s, rev, t)

    def add_static(self, tris):
        rb = self.sapien.render.RenderBodyComponent(); rb.attach(tri_mesh(self.sapien, tris, self.mat))
        e = self.sapien.Entity(); e.add_component(rb); self.scene.add_entity(e); return e

    def set_mesh(self, s, rev, tris):
        """새 칸 또는 새 revision: 따로 그리는 칸으로 둔다(타일에 있었으면 뺀다)."""
        if s in self.tile_of: self.tiles[self.tile_of.pop(s)][0].discard(s)
        if s in self.ent: self.scene.remove_entity(self.ent.pop(s))
        self.tris[s] = tris; self.mesh_rev[s] = rev; self.known[s] = True
        self.make_free(s)

    def make_free(self, s):
        self.ent[s] = self.add_static(self.tris[s]); self.free_[s] = True

    def rebuild(self, key, P):
        members, ent = self.tiles.get(key, (set(), None))
        if ent is not None: self.scene.remove_entity(ent)
        ent = None
        if members:
            ms = np.array(sorted(members)); R = quat_mat(P[ms, 3:7].astype(float))
            tris = np.concatenate([np.einsum('ij,tkj->tki', R[i], self.tris[s]) + P[s, :3] for i, s in enumerate(ms)]).astype(np.float32)
            ent = self.add_static(tris)
        self.tiles[key] = (members, ent); self.rebuilds += 1

    def update(self, P, rev, active, merge_now):
        """한 프레임: revision 확인, 타일에서 빼기(깨어남), 1초마다 편입(잠듦), 따로 그리는 칸의 자세. 바뀐 타일 수를 돌려준다."""
        k = self.known
        if (self.mesh_rev[k] != rev[k]).any(): raise RuntimeError('stale mesh')       # 낡은 형상을 그리지 않는다
        act = active.astype(bool)
        dirty = set()
        for s in np.nonzero(k & ~self.free_ & act)[0]:                                 # 깨어난 칸: 타일에서 뺀다
            key = self.tile_of.pop(int(s)); self.tiles[key][0].discard(int(s)); dirty.add(key); self.make_free(int(s))
        self.asleep = k & self.free_ & ~act
        if merge_now:                                                                  # 잠든 칸: 모의 1초마다 편입
            for s in np.nonzero(self.asleep)[0]:
                s = int(s); key = (int(np.floor(P[s, 0] / TILE)), int(np.floor(P[s, 1] / TILE)))
                self.scene.remove_entity(self.ent.pop(s)); self.free_[s] = False
                self.tiles.setdefault(key, (set(), None))[0].add(s); self.tile_of[s] = key; dirty.add(key)
        for key in dirty: self.rebuild(key, P)
        sp = self.sapien.Pose
        for s in np.nonzero(self.free_ & (act | self.asleep))[0]:
            self.ent[int(s)].set_pose(sp(P[s, :3], P[s, 3:7]))
        return len(dirty)
