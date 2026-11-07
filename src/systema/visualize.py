"""Optional physical-scene export to glTF Binary (GLB) through trimesh.
Low-poly meshes are for inspection. Render detail is deliberately minimal.
"""
from __future__ import annotations
from pathlib import Path
import math
import numpy as np
from .materials import get_material
from .world import stable_uniform,World


def color_mesh(mesh,rgb):
    mesh.visual.face_colors=np.array([*rgb,255],dtype=np.uint8)
    return mesh

def export_glb(world:World,path,focus=(64,64),radius=14,include_region_vegetation=True):
    """Generates an inspectable 3D GLB. The trees are representative ecology
    visualization, not yet registered as fully deformable physical bodies.
    """
    import trimesh
    scene=trimesh.Scene()
    cx,cy=focus
    ground=trimesh.creation.box(extents=[radius*2,radius*2,.12])
    ground.apply_translation([cx,cy,-.06])
    scene.add_geometry(color_mesh(ground,(107,119,77)),node_name='terrain')
    for b in world.mechanics.bodies.values():
        solid=world.geometry.get(b.id)
        if solid and solid.occupied:
            vertices,faces=solid.to_surface_mesh()
            mesh=trimesh.Trimesh(vertices=vertices,faces=faces,process=False)
        else:
            mesh=trimesh.creation.icosphere(subdivisions=1,radius=b.radius)
        pose=trimesh.transformations.quaternion_matrix(b.orientation)
        pose[:3,3]=b.position
        mesh.apply_transform(pose)
        scene.add_geometry(color_mesh(mesh,get_material(b.material).rgb),node_name=b.id)
    if include_region_vegetation:
        rx,ry=world.chunk_of([cx,cy,0.])
        region=world.get_region(rx,ry)
        health=np.clip(region.ecology.vegetation_kg/5000.,.1,2.)
        for i in range(18):
            xx=cx+(stable_uniform(world.seed,rx,ry,i,'tree_x')*2-1)*radius*.85
            yy=cy+(stable_uniform(world.seed,rx,ry,i,'tree_y')*2-1)*radius*.85
            if abs(xx-cx)<2 and abs(yy-cy)<2:continue
            height=(1.5+4*stable_uniform(world.seed,rx,ry,i,'height'))*math.sqrt(health)
            trunk_r=.12+.10*stable_uniform(world.seed,rx,ry,i,'thick')
            trunk=trimesh.creation.cylinder(radius=trunk_r,height=height,sections=6)
            trunk.apply_translation([xx,yy,height/2])
            scene.add_geometry(color_mesh(trunk,(117,75,41)),node_name=f'ecological_tree_trunk_{i}')
            canopy=trimesh.creation.cone(radius=height*.25,height=height*.65,sections=7)
            canopy.apply_translation([xx,yy,height*.58])
            scene.add_geometry(color_mesh(canopy,(45+int(i%4)*8,100+int(i%3)*10,52)),node_name=f'ecological_tree_canopy_{i}')
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    scene.export(p,file_type='glb')
    return str(p)
