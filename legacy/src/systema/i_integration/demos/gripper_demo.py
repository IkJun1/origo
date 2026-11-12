"""Actual out-of-process gripper pulls a nearby 3D solid with reaction."""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np

from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.body_sensors import mounted_camera
from systema.i_integration.agent_boundary import AgentProcess,apply_action


def create_gripper_scene():
    w=World(66);w.mechanics.ground_z=-100.
    w.mechanics.gravity[:]=0
    actor=w.add_body(Body('actor',(64,64,3),mass=12.,radius=.2,
                           material='flesh'))
    solid=VoxelSolid.block((.2,.2,.2),.1,'wood')
    tool=w.add_body(Body('tool',(64,64.37,3),material='wood'),solid)
    return CoupledSimulator(w)


def run_gripper_demo(*,steps=40,dt=.01,agent_script=None):
    if type(steps) is not int or not 1<=steps<=200:
        raise ValueError('gripper step count outside safe bounds')
    if not np.isfinite(dt) or not 0<dt<=.03:
        raise ValueError('gripper timestep outside safe bounds')
    script=Path(agent_script) if agent_script is not None else (
        Path(__file__).resolve().parents[4]/'examples'/'agent_grip.py')
    if not script.is_file():
        raise FileNotFoundError('missing gripper agent process source')
    sim=create_gripper_scene()
    a0=sim.world.mechanics.bodies['actor'].position.copy()
    b0=sim.world.mechanics.bodies['tool'].position.copy()
    grips=0
    tactile_samples=[]
    with AgentProcess([sys.executable,str(script)],timeout_s=10.) as agent:
        for i in range(steps):
            port=BodyPort(sim.world,'actor')
            camera=mounted_camera(sim.world,'actor',width=24,height=16,
                                  offset_local_m=(0,0,.15))
            frame=port.observe(camera,audio_duration=.002,
                               audio_sample_rate=2000,
                               include_proprioception=True)
            tactile_samples.append(frame.grip_load_n)
            action=agent.act(frame)
            apply_action(port,dict(protocol=4,kind='action',**action))
            grips+=bool(sim.world.mechanics.grasps)
            sim=sim.transactional_step(dt,mechanics_substeps=4)
    a=sim.world.mechanics.bodies['actor']
    b=sim.world.mechanics.bodies['tool']
    assert grips>=steps-2, 'identity-free surface contact failed'
    assert a.position[1]>a0[1] and b.position[1]>b0[1]
    assert len(sim.world.mechanics.grasps)==1
    restored=CoupledSimulator.from_dict(sim.to_dict())
    assert restored.to_dict()==sim.to_dict()
    return dict(kind='gripper_agent_reflex',steps=steps,dt_s=dt,
                actor_displacement_m=(a.position-a0).tolist(),
                tool_displacement_m=(b.position-b0).tolist(),
                linked_steps=grips,
                max_body_gripper_load_n=float(max(tactile_samples)),
                grasped_body_count=len(sim.world.mechanics.grasps),
                restarts_identically=True,
                caveat='gripper uses a compliant spring and no anatomical hand',
                passed=True)


if __name__=='__main__':
    print(json.dumps(run_gripper_demo(),indent=2))
