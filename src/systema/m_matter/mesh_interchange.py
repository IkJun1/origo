"""Engine-neutral re-mesh/export boundary.

Emits triangle collision candidates and physically annotated metadata for
reconstruction in a professional rigid/FEA backend on a separate machine.
The exported mesh is NOT already a validated collision shape: the destination
engine must check watertightness, orientation, scale, inertia, friction and the
support for concave/dynamic geometry. No external backend is invoked here.
"""
from __future__ import annotations
from pathlib import Path
import hashlib,json
import numpy as np
from systema.w_world.world import World


def _obj(vertices,triangles):
    lines=['# System A local-frame mesh; meters; world quaternion in manifest']
    lines.extend(f'v {x:.10g} {y:.10g} {z:.10g}' for x,y,z in vertices)
    lines.extend(f'f {a+1} {b+1} {c+1}' for a,b,c in triangles)
    return '\n'.join(lines)+'\n'


def export_engine_scene(world:World,folder):
    destination=Path(folder);destination.mkdir(parents=True,exist_ok=True)
    result=[]
    for body_id,b in sorted(world.mechanics.bodies.items()):
        rec=dict(id=body_id,position_m=b.position.tolist(),velocity_m_s=b.velocity.tolist(),
                 orientation_wxyz=b.orientation.tolist(),angular_velocity_rad_s=b.angular_velocity.tolist(),
                 radius_m=b.radius,mass_kg=b.mass,material=b.material,static=b.static,
                 charge_c=b.charge,temperature_k=b.temperature,
                 geometry_revision=b.geometry_revision)
        if body_id in world.geometry:
            solid=world.geometry[body_id]
            verts,faces,face_materials=solid.to_surface_mesh(with_materials=True)
            if len(faces):
                # Names must not permit pathname injection through entity IDs.
                safe='entity_'+hashlib.blake2b(body_id.encode(),digest_size=8).hexdigest()+'.obj'
                content=_obj(verts,faces)
                (destination/safe).write_text(content,encoding='utf-8')
                mass,com,inertia=solid.mass_properties()
                if not np.isclose(mass,b.mass,rtol=1e-8):
                    raise ValueError(f'body {body_id} mass does not match material geometry')
                if b.inertia_local is not None and not np.allclose(inertia,b.inertia_local,rtol=1e-8,atol=1e-12):
                    raise ValueError(f'body {body_id} inertia is stale relative to geometry')
                # Explicit per-triangle materials for native backends; OBJ vertex
                # positions alone cannot reconstruct heterogeneous contact laws.
                palette=sorted(set(face_materials))
                material_payload=dict(schema=1,palette=palette,
                                      face_material_ids=[palette.index(name) for name in face_materials])
                label_name=safe.replace('.obj','.faces.json')
                payload=json.dumps(material_payload,separators=(',',':'))
                (destination/label_name).write_text(payload,encoding='utf-8')
                rec.update(material_mass_kg=solid.mass_by_material(),
                           face_materials_file=label_name,
                           face_materials_sha256=hashlib.sha256(payload.encode()).hexdigest(),
                           geometry_type='triangle_mesh',mesh_file=safe,
                           local_com_m=com.tolist(),local_inertia_kg_m2=inertia.tolist(),
                           mesh_sha256=hashlib.sha256(content.encode()).hexdigest(),
                           mesh_vertices=len(verts),mesh_triangles=len(faces),
                           voxel_pitch_m=solid.pitch)
            else:
                rec.update(geometry_type='empty',mesh_vertices=0,mesh_triangles=0)
        else:
            rec['geometry_type']='sphere_collision_proxy'
        result.append(rec)
    manifest=dict(schema=1,coordinate_system='right-handed,z-up',units='SI',
                  time_s=world.time,seed=world.seed,entities=result,
                  warning='Meshes include per-face materials but must be validated and dynamically registered by destination engine')
    path=destination/'engine_scene.json'
    path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return path
