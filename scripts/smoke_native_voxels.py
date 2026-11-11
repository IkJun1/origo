#!/usr/bin/env python3
"""Real PyChrono voxel-compound contact / native topology smoke (no mock)."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.vec import v3


def main():
    world = World()
    world.mechanics.ground_z = 0.
    solid = VoxelSolid.block((.2,.2,.2),.1,'wood')
    body = world.add_body(Body('voxel_block',v3(3,3,.6),material='wood'),solid)
    world.use_native_mechanics('chrono')  # Fail explicitly when not supported.
    assert world._native_runtime.backend.compound_box_counts['voxel_block'] == 1
    for _ in range(160):
        world.step_mechanics(.0025)
    # The object must contact the floor, not tunnel through it. A finite
    # tolerance accounts for contact stabilization on different Chrono builds.
    assert .07 <= body.position[2] <= .6, f'failed voxel/ground contact: z={body.position[2]}'
    old_z = float(body.position[2])
    body.velocity[:]=0
    body.position[:]=v3(3,3,1)
    world.step_mechanics(.0025)
    # Rebuild from manually edited pose, then apply geometry removal.
    cells=solid.cells.copy();cells[0,0,0]=False;solid.edit(cells=cells)
    world.refresh_body_geometry('voxel_block')
    world.step_mechanics(.0025)
    assert world._native_runtime.backend.compound_box_counts['voxel_block']>=1
    assert world._native_runtime.rebuild_count >= 3

    split=np.ones((5,1,1),bool)
    split[2,0,0]=False
    world2=World();world2.mechanics.ground_z=-100
    world2.add_body(Body('linked',v3(4,4,4),material='wood'),
                    VoxelSolid(split,.1,v3(-.25,-.05,-.05),'wood'))
    world2.use_native_mechanics('chrono')
    children=world2.split_disconnected('linked')
    world2.step_mechanics(.0025)
    assert set(world2._native_runtime.backend.map)==set(children)
    assert all(world2._native_runtime.backend.compound_box_counts[n]==1 for n in children)
    print(json.dumps(dict(backend='chrono',actual_native_api=True,
        scope='rigid voxel compound boxes; floor contact; shape rebuild; split',
        ground_contact_block_z_m=old_z,after_update_boxes=world._native_runtime.backend.compound_box_counts['voxel_block'],
        fragment_ids=children,successful=True,
        caveat='Exact voxel occupancy via cuboids, not arbitrary triangle mesh / CCD / FEM or native contact callback'),indent=2))


if __name__=='__main__':
    main()
