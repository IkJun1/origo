#!/usr/bin/env python3
"""Quantify observer payload savings and authoritative explorer steering.

Headless CPU diagnostic only; it cannot measure actual browser frame time,
GPU rendering correctness, input latency or perceptual motion smoothness.
"""
from __future__ import annotations

import json
from pathlib import Path

from systema.i_integration.explorer import ensure_explorer,AVATAR_ID
from systema.i_integration.demos.nature_showcase import create_nature_showcase
from systema.i_integration.observer_scene import observer_scene
from systema.i_integration.prototype_timeline import PrototypeTimeline


def main():
    sim=create_nature_showcase(521)
    ensure_explorer(sim)
    prior=sim.to_dict()
    full=observer_scene(sim,grid_size=49,extent_m=58.,showcase=True)
    dyn=observer_scene(sim,grid_size=49,extent_m=58.,
                       showcase=True,include_terrain=False)
    if sim.to_dict()!=prior:
        raise AssertionError('viewer scene query modified physical World')
    if full['explorer_id']!=AVATAR_ID or dyn['explorer_id']!=AVATAR_ID:
        raise AssertionError('real registered explorer is missing')
    if full['landscape'] is None or full['landscape']['physical'] or dyn['landscape'] is not None:
        raise AssertionError('scenic backgrounds incorrectly claimed physics')
    if dyn['terrain'] is not None or dyn['bodies']!=full['bodies']:
        raise AssertionError('lightweight scene removed authoritative body owners')
    pack=lambda data:len(json.dumps(data,ensure_ascii=False,
                                    separators=(',',':'),allow_nan=False).encode())
    full_bytes=pack(full)
    dynamic_bytes=pack(dyn)
    if dynamic_bytes>=full_bytes:
        raise AssertionError('dynamic observer frame does not reduce network payload')
    tl=PrototypeTimeline(sim)
    before=tl.sim.world.mechanics.bodies[AVATAR_ID].position.copy()
    for _ in range(4):
        tl.apply('drive',{'seconds':.04,'move':[1.,0.],'jump':False})
    actor=tl.sim.world.mechanics.bodies[AVATAR_ID]
    advanced=bool(actor.position[0]>before[0] and tl.sim.world.time>.15)
    if not advanced or not tl.replay()['ok']:
        raise AssertionError('controlled physical explorer cannot be replayed')
    report=dict(
        case='I03 browser observer reference UI',
        scope='HTTP JSON payload + CPU physical avatar, not GPU browser FPS',
        landscape_extent_m=116.,
        scenic_proxy_physical=False,
        actual_terrain_physical=True,
        registered_explorer=AVATAR_ID,
        full_scene_bytes=full_bytes,
        dynamic_scene_bytes=dynamic_bytes,
        dynamic_network_reduction_fraction=1.-dynamic_bytes/full_bytes,
        render_only_background_features=len(full['landscape']['forest'])+
                                        len(full['landscape']['mountains'])+
                                        len(full['landscape']['boulders'])+2,
        simulated_movement_s=tl.sim.world.time,
        actor_displacement_m=(actor.position-before).tolist(),
        exact_action_replay=True,
        all_passed=True,
        limitation='true UI FPS/latency and visual 3D collision alignment require browser/GPU E2E',
    )
    path=Path('output/observer_interface_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,ensure_ascii=False,
                               indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
