"""Privilege-only WebGL scene feed from *actual* System A World state.

Live rigid bodies, voxel surface triangles, water depths and terrain samples
come from their canonical solvers. Leaf crowns, animal anatomy and grass
blades remain explicitly labeled non-physical visual proxies. The observer
endpoint must NEVER be used to train System C: it contains world truth.
"""
from __future__ import annotations

import math
import numpy as np

from .materials import get_material


def observer_scene(sim, *, center=(64., 64.), extent_m=14., grid_size=41,
                   max_mesh_triangles=16000):
    """Bounded geometry+pose snapshot in Z-up world coordinates (metres).

    Geometry is read-only: querying the scene does not create regions,
    advance time, alter RNG state or modify any world inventory.
    """
    if (type(grid_size) is not int or not 8 <= grid_size <= 65
            or not math.isfinite(float(extent_m)) or not 2 <= extent_m <= 35):
        raise ValueError("invalid visualization sampling budget")
    focus = np.asarray(center, dtype=float)
    if focus.shape != (2,) or not np.isfinite(focus).all():
        raise ValueError("invalid visualization center")
    w = sim.world
    edge = np.linspace(-extent_m, extent_m, grid_size)
    xx, yy = np.meshgrid(focus[0] + edge, focus[1] + edge, indexing="ij")
    if w.terrain is not None:
        height = w.terrain.height_many(xx, yy)
    else:
        height = np.full(xx.shape, w.mechanics.ground_z, dtype=float)
    pitch = float(2 * extent_m / (grid_size - 1))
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
            "quaternion_wxyz": [float(x) for x in body.orientation],
            "radius_m": float(body.radius),
            "static": bool(body.static),
            "material": body.material,
            "color": material_rgb(body.material),
            "kind": ("plant" if body.id.startswith("plant:") else
                     "animal" if body.id.startswith("animal:") else "body"),
        }
        if solid is not None and solid.occupied:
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
        from .voxel_contacts import rotation_matrix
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

    return {
        "schema": 1,
        "time_s": float(w.time),
        "seed": w.seed,
        "center": focus.tolist(),
        "terrain": {
            "origin": [float(xx[0, 0]), float(yy[0, 0])],
            "pitch_m": pitch,
            "heights_m": height.tolist(),
            "physical": True,
        },
        "water": water,
        "bodies": bodies,
        "plants": plants,
        "animals": animals,
        "grasps": grasps,
        "metadata": {
            "physical_voxel_meshes": True,
            "visual_only_details": ["plant foliage", "animal silhouette", "ground grass"],
            "note": "World coordinates/material labels are privileged observer data, not System C sensors.",
        },
    }
