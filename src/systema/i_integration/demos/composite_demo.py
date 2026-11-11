"""End-to-end heterogeneous solid -> carve -> topology -> collision export demo."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.k_mechanics.engine_sync import GeometrySync
from systema.m_matter.mesh_interchange import export_engine_scene
from systema.vec import v3


def run(folder='output/composite_demo'):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    grid=np.empty((9,3,3),dtype=object)
    grid[:]='wood'
    grid[7:,:,:]='iron'
    # A one-cell neck connecting the wood shaft to the iron head.
    grid[4,:,:]=None
    grid[4,1,1]='wood'
    solid=VoxelSolid.from_material_grid(grid,.08)
    w=World(seed=84)
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    body=w.add_body(Body('tool',v3(5.,5.,5.),velocity=v3(.8,.1,.2),
                         angular_velocity=v3(0.,0.,3.),material='wood'),solid)
    before_mass=body.mass
    before_p=body.mass*body.velocity.copy()
    before_materials=solid.mass_by_material()
    sync=GeometrySync()
    first=sync.prepare(w)
    sync.acknowledge(w)
    # Use the registered material/geometry frame (the COM is density-weighted).
    neck=solid.origin+(np.array([4,1,1])+.5)*solid.pitch
    detached=w.engrave('tool',neck,solid.pitch*.45,1e14,'iron',split_disconnected=True)
    fragments=sorted(w.geometry)
    after_p=sum((b.mass*b.velocity for b in w.mechanics.bodies.values()),start=v3())
    debris_p=sum((np.asarray(d['momentum_kg_m_s']) for d in w.debris.values()),start=v3())
    total_mass=sum(s.mass for s in w.geometry.values())+sum(d['mass_kg'] for d in w.debris.values())
    material_mass_after={name:sum(s.mass_by_material().get(name,0.) for s in w.geometry.values())+
                         w.debris.get(name,{}).get('mass_kg',0.) for name in before_materials}
    changes=sync.prepare(w)
    sync.acknowledge(w)
    scene=export_engine_scene(w,folder/'engine_scene')
    w.save(folder/'world.json')
    restored=World.load(folder/'world.json')
    report=dict(kind='heterogeneous_material_topology_demo',
        initial_material_kg=before_materials, final_material_kg=material_mass_after,
        removed_kg=detached,child_ids=fragments,
        all_children_registered=all(key in restored.mechanics.voxel_shapes for key in fragments),
        total_mass_residual_kg=abs(before_mass-total_mass),
        total_linear_momentum_residual_kg_m_s=float(np.linalg.norm(before_p-after_p-debris_p)),
        native_backend_initial_intents=[c.kind for c in first],
        native_backend_topology_intents=[(c.kind,c.entity_id) for c in changes],
        mesh_manifest=str(scene.relative_to(folder)),
        caveat='Native backend registration NOT executed; voxel collision and detached material are reduced-order models.')
    assert len(fragments)==2 and detached>0 and report['all_children_registered']
    assert report['total_mass_residual_kg']<1e-9
    assert report['total_linear_momentum_residual_kg_m_s']<1e-9
    assert all(abs(material_mass_after[name]-before_materials[name])<1e-9 for name in before_materials)
    assert [c.kind for c in changes].count('add')==2 and [c.kind for c in changes].count('remove')==1
    (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    return report
