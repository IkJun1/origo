"""Executable v0.7 checkpoint: mutable voxel geometry -> mechanics -> export."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.vec import v3
from systema.m_matter.mesh_interchange import export_engine_scene


def run(folder='output/shape_demo'):
    path=Path(folder)
    path.mkdir(parents=True,exist_ok=True)
    world=World(seed=31)
    world.mechanics.gravity=v3()
    solid=VoxelSolid.block((.6,.2,.2),.05,'wood')
    body=world.add_body(Body('wooden-beam',position=v3(2,2,.3),material='wood'),solid)
    before_mass=body.mass
    before_inertia=body.inertia_local.copy()
    removed=world.engrave('wooden-beam',(.25,0,0),.085,1e12,'iron')
    body.velocity[2]=-1.
    # The actual bottom of this plank is at z = COM_z - 0.1m, not z = COM_z - bounding radius.
    world.mechanics.step(.05,substeps=5)
    first_contact_count=len(world.mechanics.last_contacts)
    accumulated_contacts=first_contact_count
    for _ in range(8):
        world.mechanics.step(.05,substeps=5)
        accumulated_contacts+=len(world.mechanics.last_contacts)
    report={
        'kind':'shape_aware_mechanics_demo',
        'geometry_revision':solid.revision,
        'mass_before_kg':before_mass,
        'mass_after_kg':body.mass,
        'removed_mass_kg':removed,
        'mass_balance_error_kg':abs(before_mass-body.mass-removed),
        'local_inertia_before_kg_m2':before_inertia.tolist(),
        'local_inertia_after_kg_m2':body.inertia_local.tolist(),
        'reference_bound_radius_m':body.radius,
        'first_step_contact_count':first_contact_count,
        'total_contacts_last_step':len(world.mechanics.last_contacts),
        'accumulated_contacts':accumulated_contacts,
        'body_position_m':body.position.tolist(),
        'mesh_revision':body.geometry_revision,
        'notice':'Discretized oriented-voxel CPU contact, not CCD or a professional rigid mesh solver.',
    }
    if report['mass_balance_error_kg']>1e-8 or removed<=0 or body.geometry_revision!=solid.revision:
        raise ArithmeticError('shape/collision mass or revision bookkeeping failed')
    world.save(path/'world.json')
    export_engine_scene(world,path/'engine_mesh')
    (path/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report
