"""Two separately running System C processes can carry one physical object.

The CPU World owns one material-bearing solid and two independent
gripper-to-solid constraints. Each agent sees ONLY its own body camera,
contact, audio, gravitational direction and grip tension, never shared
semantic object IDs or global coordinates.
"""
from __future__ import annotations
from pathlib import Path
import json
import sys
import math
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.body_sensors import mounted_camera
from systema.i_integration.agent_boundary import AgentProcess,apply_action


def create_cooperative_world():
    w=World(88)
    w.mechanics.ground_z=-100.
    w.mechanics.gravity[:]=0.
    stone=VoxelSolid.block((.2,.2,.2),.1,'wood')
    w.add_body(Body('shared_tool',(64.,64.,4.),material='wood'),stone)
    w.add_body(Body('actor_left',(64.,63.64,4.),
                    material='flesh',mass=12.,radius=.2))
    # A pi-yaw orientation makes local "forward" point toward world -Y.
    w.add_body(Body('actor_right',(64.,64.36,4.),
                    orientation=(0.,0.,0.,1.),
                    material='flesh',mass=12.,radius=.2))
    return CoupledSimulator(w)


def run_cooperative_grip(*,steps=30,dt=.01,left_script=None,right_script=None):
    if type(steps) is not int or not 1<=steps<=120:
        raise ValueError('cooperative steps must be 1..120')
    if not math.isfinite(float(dt)) or not 0<float(dt)<=.025:
        raise ValueError('cooperative dt must be a safe finite value')
    examples=Path(__file__).resolve().parents[4]/'examples'
    left=Path(left_script) if left_script is not None else examples/'agent_grip.py'
    right=Path(right_script) if right_script is not None else examples/'agent_grip_reverse.py'
    if not left.is_file() or not right.is_file():
        raise FileNotFoundError('cooperative agent subprocess script missing')
    sim=create_cooperative_world()
    original_position=sim.world.mechanics.bodies['shared_tool'].position.copy()
    original_total_p=sim.world.mechanics.momentum().copy()
    impulses=np.zeros(3)
    both_attached=0
    perceived_loads=[[],[]]
    with AgentProcess([sys.executable,str(left)],timeout_s=10.) as ag1, \
         AgentProcess([sys.executable,str(right)],timeout_s=10.) as ag2:
        for i in range(steps):
            for idx,(actor,ag) in enumerate((('actor_left',ag1),('actor_right',ag2))):
                port=BodyPort(sim.world,actor)
                camera=mounted_camera(sim.world,actor,width=24,height=16,
                                      offset_local_m=(0,0,.15))
                sensed=port.observe(camera,audio_duration=.002,
                                    audio_sample_rate=2000,include_proprioception=True)
                perceived_loads[idx].append(sensed.grip_load_n)
                action=ag.act(sensed)
                if 'grip' not in action:
                    raise ValueError('cooperative actors must emit v4 grip commands')
                apply_action(port,dict(protocol=4,kind='action',**action))
                local=np.asarray(action['force_n_local'],dtype=float)
                from systema.k_mechanics.voxel_contacts import rotation_matrix
                world_force=rotation_matrix(
                    sim.world.mechanics.bodies[actor].orientation)@local
                impulses+=world_force*dt
            both_attached+=len(sim.world.mechanics.grasps)==2
            sim=sim.transactional_step(dt,mechanics_substeps=4)
    tool=sim.world.mechanics.bodies['shared_tool']
    residual=float(np.linalg.norm(
        sim.world.mechanics.momentum()-original_total_p-impulses))
    if both_attached<steps-2 or len(sim.world.mechanics.grasps)!=2:
        raise AssertionError('two independent physical attachments did not persist')
    if not tool.position[1]>original_position[1]+1e-4:
        raise AssertionError('cooperative tool had no forward physical displacement')
    if residual>1e-6:
        raise AssertionError('internal shared-object constraint created linear momentum')
    twin=CoupledSimulator.from_dict(sim.to_dict())
    if twin.to_dict()!=sim.to_dict():
        raise AssertionError('multiagent checkpoint did not roundtrip')
    return dict(kind='cooperative_grip_reference',steps=steps,dt_s=dt,
                body_count=len(sim.world.mechanics.bodies),
                process_count=2,
                grasp_count=len(sim.world.mechanics.grasps),
                two_grip_steps=both_attached,
                object_displacement_m=(tool.position-original_position).tolist(),
                external_impulse_kg_m_s=impulses.tolist(),
                total_momentum_error_kg_m_s=residual,
                max_left_sensor_load_n=max(perceived_loads[0]),
                max_right_sensor_load_n=max(perceived_loads[1]),
                independent_agent_processes=True,
                caveat='Two untrained reflexes and a rigid compliant gripper; no collective intelligence',
                passed=True)


if __name__=='__main__':
    print(json.dumps(run_cooperative_grip(),indent=2))
