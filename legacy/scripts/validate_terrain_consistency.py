"""W01: collision, RGB camera and hydrology read one terrain state (NUMERICS 7: W1-cross).

Run: python scripts/validate_terrain_consistency.py
Thresholds were fixed before the run. The camera reference intersection is computed
independently of optics.py (own ray march and bisection; scalar terrain.sample at the hit).
"""
from __future__ import annotations
import json
import math
from pathlib import Path

import numpy as np
from systema.connections.coupling import CoupledSimulator
from systema.m_matter.materials import get_material
from systema.k_mechanics.mechanics import Body
from systema.o_optics.optics import Camera
from systema.w_world.world import World


def check(name, value, limit, **extra):
    return dict(name=name, value=float(value), limit=float(limit), passed=bool(value <= limit), **extra)


def steep_world():
    world = World(7, mechanics='cpu')   # W1 checks the CPU terrain readers exactly; Chrono: K2-terrain
    world.enable_terrain(cell_m=16., amplitude_m=6.)      # slopes above 0.38 exist (granite)
    return world


def gradient(sample):
    nx, ny, nz = sample.normal
    return -nx/nz, -ny/nz


def sampling():
    terrain = steep_world().terrain
    rng = np.random.default_rng(7)
    edges = np.array([0., 16., 32., 64., 128., 256., 384.])
    x = np.concatenate((rng.uniform(0., 512., 1800), np.repeat(edges, 1) + 1e-9, edges,
                        np.full(len(edges)*2, 200.3), rng.uniform(120., 136., 172)))[:2000]
    y = np.concatenate((rng.uniform(0., 512., 1800), edges + 7.7, edges + 3.1,
                        np.concatenate((edges, edges - 1e-9)), rng.uniform(120., 136., 172)))[:2000]
    height, gx, gy, material = terrain.sample_many(x, y)
    scalar = [terrain.sample(a, b) for a, b in zip(x, y)]
    dh = max(abs(s.height_m - h) for s, h in zip(scalar, height))
    dg = max(max(abs(gradient(s)[0] - u), abs(gradient(s)[1] - v)) for s, u, v in zip(scalar, gx, gy))
    mismatch = sum(s.material != m for s, m in zip(scalar, material))
    world = steep_world()
    sim = CoupledSimulator(world)
    sim.register_terrain_water((120., 120.), (16, 16), 1.)     # spans the 128 m chunk seam
    centres = [(120. + (i + .5), 120. + (j + .5)) for i in range(16) for j in range(16)]
    bed = max(abs(sim.water.terrain[i, j] - world.terrain.height(*centres[i*16 + j]))
              for i in range(16) for j in range(16))
    granite = int(np.sum(material == 'granite'))
    return [check('sample vs sample_many height [m]', dh, 1e-12),
            check('sample vs sample_many gradient', dg, 1e-12),
            check('sample vs sample_many material mismatches', mismatch, 0, granite_points=granite),
            check('water bed vs terrain height [m] (bitwise)', bed, 0.)]


def find_spot(terrain, steep):
    for x in np.arange(140., 400., 1.7):
        for y in np.arange(140., 400., 2.3):
            slope = terrain.sample(x, y).slope
            if (slope > .55) if steep else (slope < .08):
                return float(x), float(y)
    raise AssertionError('no test spot')


def contacts():
    out = []
    for steep in (True, False):
        for radius in (.1, 1.):
            world = steep_world()
            x, y = find_spot(world.terrain, steep)
            z = world.terrain.height(x, y) + radius + .02
            world.add_body(Body('ball', (x, y, z), radius=radius, mass=radius**3*8000., material='iron'))
            worst_height = worst_normal = 0.
            mismatches = count = 0
            for _ in range(400):
                for c in world.step_mechanics(1e-3):
                    sample = world.terrain.sample(c.point[0], c.point[1])
                    worst_height = max(worst_height, abs(c.point[2] - sample.height_m))
                    worst_normal = max(worst_normal, float(np.abs(np.asarray(sample.normal) - c.normal).max()))
                    mismatches += c.material_b != sample.material
                    count += 1
            label = f"{'granite slope' if steep else 'soil flat'} r={radius:g} m"
            out += [check(f'{label} contacts recorded (>=1)', 0 if count else 1, 0, contacts=count),
                    check(f'{label} contact point off surface [m]', worst_height, 1e-9),
                    check(f'{label} contact normal vs sample', worst_normal, 1e-9),
                    check(f'{label} contact material mismatches', mismatches, 0)]
    return out


def reference_hits(terrain, origin, rays, step=.1, limit=80.):
    """Independent first crossing: fixed-step march, then 60 bisections, then scalar sample."""
    t = np.full(len(rays), np.nan)
    previous = np.zeros(len(rays))
    open_rays = np.ones(len(rays), bool)
    for k in range(1, int(limit/step) + 1):
        ids = np.flatnonzero(open_rays)
        if not len(ids):
            break
        here = origin + rays[ids]*(k*step)
        below = here[:, 2] <= terrain.height_many(here[:, 0], here[:, 1])
        lo, hi = previous[ids[below]], np.full(int(below.sum()), k*step)
        for _ in range(60):
            mid = (lo + hi)/2
            p = origin + rays[ids[below]]*mid[:, None]
            above = p[:, 2] > terrain.height_many(p[:, 0], p[:, 1])
            lo, hi = np.where(above, mid, lo), np.where(above, hi, mid)
        t[ids[below]] = (lo + hi)/2
        open_rays[ids[below]] = False
        previous[ids[~below]] = k*step
    return t


def camera():
    world = steep_world()
    x, y = find_spot(world.terrain, True)
    eye = np.array([x - 6., y - 6., world.terrain.height(x, y) + 9.])
    cam = Camera(eye, (x, y, world.terrain.height(x, y)), fov=50, width=64, height=48)
    rays = cam.rays()
    shape = (cam.height, cam.width)
    depth = np.full(shape, np.inf)
    colour = np.zeros((*shape, 3), np.uint8)
    normal = np.zeros((*shape, 3))
    cam._render_terrain(rays, world.terrain, depth, colour, normal)
    flat = rays.reshape(-1, 3)
    reference = reference_hits(world.terrain, eye, flat)
    hit = np.isfinite(depth.ravel())
    both = hit & np.isfinite(reference)
    rgb = cam.render([], terrain=world.terrain)
    light = np.array([.5, -.6, 1.])/np.linalg.norm([.5, -.6, 1.])
    worst_normal = 0.
    worst_rgb = mismatches = 0
    kinds = set()
    for index in np.flatnonzero(both):
        p = eye + flat[index]*reference[index]
        sample = world.terrain.sample(p[0], p[1])
        n = np.asarray(sample.normal)
        worst_normal = max(worst_normal, float(np.abs(normal.reshape(-1, 3)[index] - n).max()))
        mismatches += tuple(colour.reshape(-1, 3)[index]) != tuple(get_material(sample.material).rgb)
        shade = min(max(.35 + .65*max(0., float(n @ light)), .1), 1.)
        expected = np.clip(np.array(get_material(sample.material).rgb)*shade, 0, 255).astype(np.uint8)
        worst_rgb = max(worst_rgb, int(np.abs(rgb.reshape(-1, 3)[index].astype(int) - expected).max()))
        kinds.add(sample.material)
    return [check('terrain pixels hit by both (>=1000 of 3072)', 0 if both.sum() >= 1000 else 1, 0,
                  pixels=int(both.sum()), materials=sorted(kinds)),
            check('hit agreement (pixels hit by exactly one)', int(np.sum(hit != np.isfinite(reference))), 0),
            check('camera vs reference ray distance [m]', float(np.abs(depth.ravel() - reference)[both].max()), 1e-9),
            check('camera vs sample normal', worst_normal, 1e-9),
            check('camera material mismatches', mismatches, 0),
            check('RGB vs material colour x shading (channel)', worst_rgb, 1),
            check('both materials seen (granite and soil)', 0 if {'granite', 'soil'} <= kinds else 1, 0)]


def reproducibility():
    world = steep_world()
    rng = np.random.default_rng(3)
    x, y = rng.uniform(0., 1024., 300), rng.uniform(0., 1024., 300)
    before = world.terrain.sample_many(x, y)
    restored = World.from_dict(json.loads(json.dumps(world.to_dict()))).terrain.sample_many(x, y)
    again = steep_world().terrain.sample_many(x, y)
    same = all(np.array_equal(a, b) and np.array_equal(a, c) for a, b, c in zip(before, restored, again))
    return [check('save/restore and same-seed regeneration bitwise', 0 if same else 1, 0)]


def run(write=True):
    groups = dict(sampling=sampling(), contacts=contacts(), camera=camera(), reproducibility=reproducibility())
    report = dict(passed=all(c['passed'] for g in groups.values() for c in g), terrain=dict(seed=7, cell_m=16.,
                  amplitude_m=6.), **groups)
    if write:
        path = Path('output/terrain_consistency_validation.json')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    result = run()
    for group in ('sampling', 'contacts', 'camera', 'reproducibility'):
        for c in result[group]:
            print(('PASS ' if c['passed'] else 'FAIL ') + f"{c['name']}: {c['value']:.3e} (limit {c['limit']:.1e})")
    if not result['passed']:
        raise AssertionError('W01 terrain consistency validation failed')
