"""Privilege-only WebGL scene feed from *actual* System A World state.

Live rigid bodies, voxel surface triangles, water depths and terrain samples
come from their canonical solvers. Leaf crowns, animal anatomy and grass
blades remain explicitly labeled non-physical visual proxies. The observer
endpoint must NEVER be used to train System C: it contains world truth.
"""
from __future__ import annotations

import math
import numpy as np

from systema.i_integration.scenery_stations import experiment_stations, STATUS as STATIONS_STATUS
from systema.m_matter.materials import get_material


def observer_scene(sim, *, center=(64., 64.), extent_m=14., grid_size=41,
                   max_mesh_triangles=16000, showcase=False,
                   include_terrain=True):
    """Bounded geometry+pose snapshot in Z-up world coordinates (metres).

    Geometry is read-only: querying the scene does not create regions,
    advance time, alter RNG state or modify any world inventory.
    """
    if (type(grid_size) is not int or not 8 <= grid_size <= 65
            or not math.isfinite(float(extent_m)) or not 2 <= extent_m <= 75 or type(showcase) is not bool or
            type(include_terrain) is not bool):
        raise ValueError("invalid visualization sampling budget")
    focus = np.asarray(center, dtype=float)
    if focus.shape != (2,) or not np.isfinite(focus).all():
        raise ValueError("invalid visualization center")
    w = sim.world
    terrain_record=None
    if include_terrain:
        edge = np.linspace(-extent_m, extent_m, grid_size)
        xx, yy = np.meshgrid(focus[0] + edge, focus[1] + edge, indexing="ij")
        if w.terrain is not None:
            height = w.terrain.height_many(xx, yy)
        else:
            height = np.full(xx.shape, w.mechanics.ground_z, dtype=float)
        pitch = float(2 * extent_m / (grid_size - 1))
        terrain_record=dict(
            origin=[float(xx[0, 0]),float(yy[0, 0])],
            pitch_m=pitch,heights_m=height.tolist(),physical=True)
    color_by_material = {}
    def material_rgb(name):
        if name not in color_by_material:
            color_by_material[name] = list(map(int, get_material(name).rgb))
        return color_by_material[name]

    bodies = []
    for body in sorted(w.mechanics.bodies.values(), key=lambda b: b.id):
        solid = w.geometry.get(body.id)
        info = {
            "id": body.id,
            "position": [float(x) for x in body.position],
            "velocity_m_s": [float(x) for x in body.velocity],
            "quaternion_wxyz": [float(x) for x in body.orientation],
            "radius_m": float(body.radius),
            "static": bool(body.static),
            "material": body.material,
            "color": material_rgb(body.material),
            "kind": ("plant" if body.id.startswith("plant:") else
                     "animal" if body.id.startswith("animal:") else "body"),
        }
        if solid is not None and solid.occupied:
            solid.require_current(body)
            vertices, triangles, materials = solid.to_surface_mesh(with_materials=True)
            if len(triangles) > max_mesh_triangles:
                raise RuntimeError("viewer voxel mesh exceeds finite triangle budget")
            info["mesh"] = {
                "vertices": vertices.tolist(),
                "triangles": triangles.tolist(),
                "triangle_colors": [material_rgb(m) for m in materials],
                "revision": int(solid.revision),
            }
        bodies.append(info)

    plants = []
    if sim.local_plants is not None:
        for p in sorted(sim.local_plants.plants.values(), key=lambda x: x.id):
            # This is actual carbon and root position; leaves are explicitly
            # visual-only until anatomical plant physics has been implemented.
            link = sim.plant_colliders.get(p.id)
            physical_height = 0.
            if link is not None and link.body_id in w.geometry:
                solid = w.geometry[link.body_id]
                if solid.occupied:
                    physical_height = float(np.max(solid.positions()[:, 2])
                                            + solid.pitch * .5)
            plants.append({
                "id": p.id,
                "species": p.species,
                "carbon_kg": float(p.carbon_kg),
                "position": [float(x) for x in p.position_m],
                "physical_stem_height_m": physical_height,
                "visual_only_foliage": True,
            })

    animals = []
    for name, state in sorted(sim.physical_animals.items()):
        animal = w.animals[name]
        animals.append({
            "id": name,
            "body_id": state.body_id,
            "species": animal.species,
            "action": animal.action,
            "visual_only_anatomy": True,
        })

    water = None
    if sim.water is not None:
        surface = sim.water
        water = {
            "origin": [float(x) for x in sim.water_origin_xy],
            "pitch_m": float(surface.dx),
            "depth_m": surface.depth.tolist(),
            "bed_height_m": surface.terrain.tolist(),
            "volume_m3": float(surface.volume_m3),
            "geometry": "reference surface-water grid",
        }

    # Host-only World truth: exact current physical surface attachments.
    # The external System C agent never receives this privileged feed.
    grasps=[]
    if w.mechanics.grasps:
        from systema.k_mechanics.voxel_contacts import rotation_matrix
        for link in w.mechanics.grasps:
            actor=w.mechanics.bodies[link.a]
            target=w.mechanics.bodies[link.b]
            actor_point=(actor.position+
                rotation_matrix(actor.orientation)@link.anchor_a_local)
            target_point=(target.position+
                rotation_matrix(target.orientation)@link.anchor_b_local)
            grasps.append({
                "id":link.id,"actor_id":link.a,"target_id":link.b,
                "anchor_a_world_m":actor_point.tolist(),
                "anchor_b_world_m":target_point.tolist(),
                "load_n":float(w.mechanics.grasp_load_n(link.a)),
                "physical":True,
            })

    landscape=None
    if showcase and include_terrain:
        # Reproducible *render-only* world dressing. None of these landscape
        # meshes has a registered collision, water, climate or ecology owner.
        # Real plants, bodies, surface water and heightfield are separately
        # exported and remain authoritative.
        mountains=[
            dict(x=23.,y=98.,radius_m=17.,height_m=15.),
            dict(x=46.,y=108.,radius_m=21.,height_m=20.),
            dict(x=91.,y=105.,radius_m=19.,height_m=17.),
            dict(x=109.,y=88.,radius_m=12.,height_m=10.),
        ]
        river=[]
        for index in range(33):
            x=7.+index*3.5
            y=37.+6.*math.sin(x/14.)+2.*math.sin(x/5.)
            z=float(w.terrain.height(x,y)) if w.terrain else float(w.mechanics.ground_z)
            river.append([round(x,4),round(y,4),z])
        trees=[]
        stones=[]
        for index in range(165):
            def random_at(salt):
                value=math.sin((index+1)*23.17+salt*71.31+
                               (w.seed%100000)*.131)*43758.5453
                return value-math.floor(value)
            x=9.+109.*random_at(1)
            y=9.+109.*random_at(2)
            river_y=37.+6.*math.sin(x/14.)+2.*math.sin(x/5.)
            if abs(y-river_y)<7. or (52.<x<77. and 51.<y<76.):
                continue
            if any((x-m['x'])**2+(y-m['y'])**2 <
                   (m['radius_m']*.78)**2 for m in mountains):
                continue
            ground=float(w.terrain.height(x,y)) if w.terrain else float(w.mechanics.ground_z)
            tree=dict(position=[round(x,3),round(y,3),ground],
                      scale=.74+random_at(3)*.92,
                      tone=int(random_at(4)*3))
            if index%7==0:
                stones.append(tree)
            else:
                trees.append(tree)
        nearest=min(river,key=lambda p:(p[0]-64.)**2+(p[1]-59.5)**2)
        landmarks=[dict(id='river',code='F01·F02',title='강 (유동·유체–고체)',status=STATIONS_STATUS,
                        label_position=[nearest[0],nearest[1],nearest[2]+2.2]),
                   dict(id='cave',code='W01',title='동굴 입구',status=STATIONS_STATUS,
                        label_position=[28.,96.,(float(w.terrain.height(28.,96.)) if w.terrain else 0.)+5.5])]
        landscape=dict(
            physical=False,
            stations=experiment_stations(w),
            landmarks=landmarks,
            terrain_note='authoritative terrain remains unchanged beneath visual dressing',
            extent_m=116.,
            mountains=mountains,
            forest=trees,
            boulders=stones,
            cave=dict(position=[28.,96.,
                          float(w.terrain.height(28.,96.)) if w.terrain else 0.],
                      opening_width_m=5.4,opening_height_m=4.5),
            river=dict(centerline=river,width_m=5.2),
            visual_only_features=['distant mountain formations','cave facade',
                                  'broad river ribbon','background forest',
                                  'background boulders','EXP01-EXP10 placeholder stations'],
        )

    return {
        "schema": 1,
        "time_s": float(w.time),
        "seed": w.seed,
        "center": focus.tolist(),
        "terrain": terrain_record,
        "water": water,
        "landscape": landscape,
        "explorer_id": "explorer_avatar" if "explorer_avatar" in w.mechanics.bodies else None,
        "mechanics_backend": w.mechanics_backend,
        "bodies": bodies,
        # FEM boundaries: the same revisioned triangles cameras, sensors and contacts use.
        "deformables": [dict(id=name, revision=int(s.revision), vertices=s.vertices_m.tolist(),
                             triangles=s.triangles.tolist())
                        for name, s in zip(sorted(w.deformables), w.deformable_surfaces())],
        "plants": plants,
        "animals": animals,
        "grasps": grasps,
        "metadata": {
            "physical_voxel_meshes": True,
            "visual_only_details": ["plant foliage", "animal silhouette", "ground grass",
                                    "explorer humanoid appearance", "showcase scenery"],
            "note": "World coordinates/material labels are privileged observer data, not System C sensors.",
        },
    }
