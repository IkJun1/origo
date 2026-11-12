"""Optional physical-scene export to glTF Binary (GLB) through trimesh.
Low-poly meshes are for inspection. Render detail is deliberately minimal.
"""
from __future__ import annotations
from pathlib import Path
import math
import numpy as np
from systema.m_matter.materials import get_material
from systema.w_world.world import stable_uniform,World


def color_mesh(mesh,rgb):
    mesh.visual.face_colors=np.array([*rgb,255],dtype=np.uint8)
    return mesh

def build_terrain_visual_mesh(terrain,focus,radius,*,resolution_m=1.):
    """Sample the authoritative continuous World terrain into a finite GLB mesh.

    This is a visual triangulation and is not a collision collider. The
    sampling never mutates or loads a World region. Winding points upward.
    """
    import trimesh
    radius=float(radius)
    resolution_m=float(resolution_m)
    center=np.asarray(focus,dtype=float)
    if (center.shape!=(2,) or not np.isfinite(center).all()
        or not math.isfinite(radius) or radius<=0 or
        not math.isfinite(resolution_m) or resolution_m<=0):
        raise ValueError('invalid finite terrain visualization footprint')
    segments=int(math.ceil(2.*radius/resolution_m))
    if segments<1 or segments>128:
        raise ValueError('visual terrain patch exceeds 128x128 cells; coarsen resolution')
    grid=np.linspace(-radius,radius,segments+1)
    x,y=np.meshgrid(center[0]+grid,center[1]+grid,indexing='ij')
    z=terrain.height_many(x,y)
    vertices=np.stack((x,y,z),axis=-1).reshape(-1,3)
    width=segments+1
    ii,jj=np.meshgrid(np.arange(segments),np.arange(segments),indexing='ij')
    a=(ii*width+jj).ravel()
    b=a+width
    c=b+1
    d=a+1
    triangles=np.stack((np.stack((a,b,c),axis=1),
                        np.stack((a,c,d),axis=1)),axis=1).reshape(-1,3)
    mesh=trimesh.Trimesh(vertices=vertices,faces=triangles,process=False)
    # Distinct soil/stone colors are derived from the same terrain slope,
    # never from an unrelated texture or decorative random heights.
    grad_x,grad_y=np.gradient(z,2.*radius/segments,edge_order=1)
    slope=np.hypot(grad_x,grad_y)[:-1,:-1].reshape(-1)
    soil=np.array([*get_material('soil').rgb,255],dtype=np.uint8)
    stone=np.array([*get_material('granite').rgb,255],dtype=np.uint8)
    colors=np.where(np.repeat(slope>.38,2)[:,None],stone,soil)
    if terrain.snowpack is not None:
        snow_depth=terrain.snowpack.height_many(x,y)
        snow_face=(snow_depth[:-1,:-1]>.003).reshape(-1)
        colors[np.repeat(snow_face,2)]=np.array([*get_material('snow').rgb,255],dtype=np.uint8)
    mesh.visual.face_colors=colors
    return mesh


def export_glb(world:World,path,focus=(64,64),radius=14,include_region_vegetation=True,*,terrain_resolution_m=1.):
    """Generates an inspectable 3D GLB. The trees are representative ecology
    visualization, not yet registered as fully deformable physical bodies.
    """
    import trimesh
    scene=trimesh.Scene()
    cx,cy=focus
    if world.terrain is None:
        ground=trimesh.creation.box(extents=[radius*2,radius*2,.12])
        ground.apply_translation([cx,cy,-.06])
        ground=color_mesh(ground,(107,119,77))
    else:
        ground=build_terrain_visual_mesh(world.terrain,(cx,cy),radius,
                                         resolution_m=terrain_resolution_m)
    scene.add_geometry(ground,node_name='terrain')
    for b in world.mechanics.bodies.values():
        solid=world.geometry.get(b.id)
        if solid and solid.occupied:
            vertices,faces,triangle_materials=solid.to_surface_mesh(with_materials=True)
            mesh=trimesh.Trimesh(vertices=vertices,faces=faces,process=False)
            mesh.visual.face_colors=np.asarray(
                [[*get_material(material).rgb,255] for material in triangle_materials],
                dtype=np.uint8)
        else:
            mesh=trimesh.creation.icosphere(subdivisions=1,radius=b.radius)
            color_mesh(mesh,get_material(b.material).rgb)
        pose=trimesh.transformations.quaternion_matrix(b.orientation)
        pose[:3,3]=b.position
        mesh.apply_transform(pose)
        scene.add_geometry(mesh,node_name=b.id)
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
            ground_height=(world.terrain.height(xx,yy) if world.terrain is not None else 0.)
            trunk.apply_translation([xx,yy,ground_height+height/2])
            scene.add_geometry(color_mesh(trunk,(117,75,41)),node_name=f'ecological_tree_trunk_{i}')
            canopy=trimesh.creation.cone(radius=height*.25,height=height*.65,sections=7)
            canopy.apply_translation([xx,yy,ground_height+height*.58])
            scene.add_geometry(color_mesh(canopy,(45+int(i%4)*8,100+int(i%3)*10,52)),node_name=f'ecological_tree_canopy_{i}')
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    scene.export(p,file_type='glb')
    return str(p)
