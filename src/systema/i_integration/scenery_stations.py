"""Render-only placeholders for the SA-1.0 integration experiments (EXP01-EXP10) around the observer start.

None of these parts is a World body: no mass, collision, heat, chemistry or ecology owner exists for
them. They mark where each experiment will be built so the observer can walk to it; the label says
"시각 프록시 · 미구현" until real physics replaces the placeholder.
"""
from __future__ import annotations

import math

STATUS = '시각 프록시 · 아직 동작하지 않음'

# (id, code, title, centre x, centre y)
SITES = (
    ('knapping', 'EXP01', '석기 제작', 52.5, 58.0),
    ('woodwork', 'EXP02', '목재 가공', 54.0, 70.5),
    ('fire', 'EXP03', '불 피우기', 60.0, 75.5),
    ('shelter', 'EXP04', '건축·조립', 70.5, 76.0),
    ('pottery', 'EXP05', '점토 그릇·물 담기', 77.0, 70.0),
    ('field', 'EXP06', '재배·농업', 77.5, 58.5),
    ('hunt', 'EXP07', '수렵·도축', 72.5, 50.5),
    ('carry', 'EXP08', '동물 탑승·운반', 63.0, 49.0),
    ('sound', 'EXP09', '생명체 사이의 소리', 52.0, 50.0),
    ('carving', 'EXP10', '문양 조각', 50.0, 64.5),
)

STONE, DARK_STONE, FLINT = (118, 116, 108), (82, 82, 78), (52, 54, 60)
WOOD, BARK, DRY = (128, 88, 52), (92, 64, 40), (168, 140, 92)
CLAY, POT, WATER = (150, 96, 64), (176, 104, 70), (64, 132, 168)
GREEN, SOIL, HIDE, FLAME = (70, 128, 56), (78, 56, 38), (164, 128, 90), (236, 128, 40)


def _parts(site, x, y, ground):
    """Primitive parts in world metres; z is measured from the local ground under each part."""
    def z(dx, dy, up=0.):
        return ground(x + dx, y + dy) + up

    def sphere(dx, dy, up, scale, color):
        return dict(shape='sphere', center=[x + dx, y + dy, z(dx, dy, up)], scale=list(scale), color=list(color))

    def box(dx, dy, up, size, color):
        return dict(shape='box', center=[x + dx, y + dy, z(dx, dy, up)], size=list(size), color=list(color))

    def rod(a, b, radius, color):
        return dict(shape='rod', a=[x + a[0], y + a[1], z(a[0], a[1], a[2])],
                    b=[x + b[0], y + b[1], z(b[0], b[1], b[2])], radius=radius, color=list(color))

    def cone(dx, dy, up, height, radius, color):
        return dict(shape='cone', base=[x + dx, y + dy, z(dx, dy, up)], height=height, radius=radius, color=list(color))

    if site == 'knapping':
        parts = [sphere(0, 0, .12, (.55, .45, .22), STONE), sphere(.75, .3, .08, (.14, .11, .1), FLINT),
                 sphere(-.7, .2, .07, (.12, .1, .09), FLINT), sphere(.25, -.65, .08, (.11, .11, .1), STONE)]
        parts += [box(.4 * math.cos(k), .4 * math.sin(k) - .1, .26, (.07, .04, .01), FLINT) for k in range(6)]
    elif site == 'woodwork':
        parts = [rod((0, 0, 0), (0, 0, .55), .32, BARK), box(0, 0, .58, (.5, .5, .04), DRY),
                 rod((.9, -.3, .1), (1.9, -.1, .1), .11, WOOD), rod((.95, .1, .1), (1.95, .3, .1), .1, WOOD),
                 rod((-.9, .4, .05), (-.9, .4, .75), .03, WOOD), box(-.9, .4, .8, (.18, .05, .08), STONE)]
    elif site == 'fire':
        parts = [sphere(.62 * math.cos(k * math.pi / 4), .62 * math.sin(k * math.pi / 4), .06, (.13, .11, .09), DARK_STONE)
                 for k in range(8)]
        parts += [rod((-.35, -.2, .02), (.3, .25, .3), .03, BARK), rod((.35, -.25, .02), (-.25, .3, .3), .03, BARK),
                  cone(0, 0, .02, .55, .22, FLAME), cone(.08, -.05, .02, .35, .14, (250, 196, 60))]
    elif site == 'shelter':
        parts = [rod((-1.2, -1, 0), (0, -1, 1.8), .06, WOOD), rod((1.2, -1, 0), (0, -1, 1.8), .06, WOOD),
                 rod((-1.2, 1, 0), (0, 1, 1.8), .06, WOOD), rod((1.2, 1, 0), (0, 1, 1.8), .06, WOOD),
                 rod((0, -1.1, 1.8), (0, 1.1, 1.8), .07, BARK)]
        parts += [box(-.8 + .4 * k, 2.0, .12 + .24 * row, (.36, .26, .22), STONE) for row in range(3) for k in range(5)]
    elif site == 'pottery':
        parts = [sphere(0, 0, -.02, (1.0, .8, .08), CLAY), sphere(1.3, .2, .2, (.22, .22, .24), POT),
                 sphere(1.75, -.3, .16, (.17, .17, .18), POT), sphere(1.1, -.6, .28, (.2, .2, .32), POT),
                 sphere(-1.2, .3, .02, (.6, .45, .03), WATER)]
    elif site == 'field':
        parts = [box(0, -1.2 + .6 * k, .03, (3.2, .32, .1), SOIL) for k in range(5)]
        parts += [cone(-1.4 + .45 * j, -1.2 + .6 * k, .08, .28, .07, GREEN) for k in range(5) for j in range(7)]
    elif site == 'hunt':
        parts = [rod((-1, 0, 0), (-1, 0, 1.4), .05, WOOD), rod((1, 0, 0), (1, 0, 1.4), .05, WOOD),
                 rod((-1.05, 0, 1.35), (1.05, 0, 1.35), .04, WOOD), box(0, 0, .85, (1.3, .03, .9), HIDE),
                 rod((-.6, 1.0, .05), (1.8, 1.4, .25), .025, BARK), cone(1.8, 1.4, .25, .2, .04, FLINT)]
    elif site == 'carry':
        parts = [rod((-1.6, -.4, .9), (1.4, -.25, .05), .05, WOOD), rod((-1.6, .4, .9), (1.4, .25, .05), .05, WOOD),
                 rod((.2, -.35, .45), (.2, .35, .45), .035, BARK), rod((.9, -.3, .22), (.9, .3, .22), .035, BARK),
                 box(.55, 0, .45, (.8, .5, .3), HIDE)]
    elif site == 'sound':
        parts = [rod((-.8, 0, .3), (.8, 0, .3), .3, BARK), box(0, 0, .62, (1.4, .12, .02), DRY),
                 rod((.9, .8, .02), (1.3, 1.0, .05), .025, (230, 224, 206)), sphere(-1.1, .7, .07, (.09, .08, .07), STONE)]
    else:  # carving
        parts = [box(0, 0, .8, (1.2, .25, 1.6), STONE)]
        parts += [box(-.35 + .23 * k, -.13, .5 + .25 * (k % 3), (.16, .02, .03), DARK_STONE) for k in range(4)]
        parts += [box(.2, -.13, 1.2, (.03, .02, .45), DARK_STONE)]
    return parts


def experiment_stations(world):
    """Placeholders with their ground-anchored parts and a label anchor 2.4 m above the site."""
    def ground(x, y):
        return float(world.terrain.height(x, y)) if world.terrain is not None else float(world.mechanics.ground_z)
    out = []
    for site, code, title, x, y in SITES:
        out.append(dict(id=site, code=code, title=title, status=STATUS, physical=False,
                        label_position=[x, y, ground(x, y) + 2.4], parts=_parts(site, x, y, ground)))
    return out
