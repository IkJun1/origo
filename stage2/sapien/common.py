import json, os, sys, time
import numpy as np, sapien
from sapien import physx
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'sapien')
Dyn = physx.PhysxRigidDynamicComponent


def save(name, rows, **meta):
    meta.update(engine='sapien', version=sapien.__version__, physx=physx.version())
    with open(os.path.join(OUT, name + '.json'), 'w') as f:
        json.dump(dict(meta=meta, rows=rows), f, indent=1, default=float)
    for r in rows:
        print(json.dumps(r, default=float))


def make(dt, gravity=(0, 0, -9.81), ccd=False, tgs=True, pcm=True, workers=0, bounce=2.0, det=False,
         contact_offset=0.01, pos_iters=10, vel_iters=1, sleep=0.0):
    """물리만 있는 장면(렌더 없음). sleep=0이면 잠들지 않는다."""
    physx.set_scene_config(gravity=np.array(gravity, np.float32), bounce_threshold=bounce, enable_pcm=pcm, enable_tgs=tgs,
                           enable_ccd=ccd, enable_enhanced_determinism=det, enable_friction_every_iteration=True, cpu_workers=workers)
    physx.set_shape_config(contact_offset=contact_offset, rest_offset=0.0)
    physx.set_body_config(solver_position_iterations=pos_iters, solver_velocity_iterations=vel_iters, sleep_threshold=sleep)
    px = physx.PhysxCpuSystem()
    px.set_timestep(dt)
    return sapien.Scene([px]), px


def mat(mu=0.5, e=0.0):
    return physx.PhysxMaterial(mu, mu, e)


def box(scene, half, pos, m, rho, static=False, quat=(1, 0, 0, 0)):
    b = scene.create_actor_builder()
    b.add_box_collision(half_size=half, material=m, density=rho)
    b.set_initial_pose(sapien.Pose(pos, quat))
    a = b.build_static() if static else b.build()
    return a, (None if static else a.find_component_by_type(Dyn))


def sphere(scene, r, pos, m, rho):
    b = scene.create_actor_builder()
    b.add_sphere_collision(radius=r, material=m, density=rho)
    b.set_initial_pose(sapien.Pose(pos))
    a = b.build()
    return a, a.find_component_by_type(Dyn)


# 접촉 설정 변형
VARIANTS = {
    'default': dict(),                       # TGS, PCM, 위치 반복 10
    'pgs': dict(tgs=False),
    'iters4': dict(pos_iters=4),
    'offset2mm': dict(contact_offset=0.002),
}
