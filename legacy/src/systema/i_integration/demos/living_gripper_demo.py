"""An out-of-process embodied gripper in the FULL finite ecology/physics World.

A dynamic spherical reference actor uses ONLY local RGB, sound, touch and
proprioception. It closes a near-surface grip on a rigid stone, then applies
a bounded body-local motor force. Carbon/water ecology remain running
throughout. No semantic target identity or world position crosses the agent
process boundary.
"""
from __future__ import annotations
from pathlib import Path
import json
import math
import sys
import numpy as np

from systema.i_integration.prototype import create_living_prototype
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.body_sensors import mounted_camera
from systema.i_integration.agent_boundary import AgentProcess,apply_action
from systema.connections.transaction import closed_budgets,check_closed_budgets


def make_living_gripper_world(seed=42):
    sim=create_living_prototype(seed)
    w=sim.world
    stone=w.mechanics.bodies['stone']
    # Camera and gripper face +Y, with an actual 1 mm air gap to the
    # stone's analytic spherical contact surface.
    position=stone.position.copy()
    position[1]-=stone.radius+.201
    w.add_body(Body('actor_body',position,radius=.20,mass=70.,
                    material='flesh'))
    return sim


def run_living_gripper(out,*,seed=42,steps=20,dt=.015,agent_script=None):
    if type(steps) is not int or not 1<=steps<=100:
        raise ValueError('living gripper step count must be 1..100')
    if not math.isfinite(float(dt)) or not 0<float(dt)<=.03:
        raise ValueError('living gripper dt outside stable bounds')
    script=(Path(agent_script) if agent_script is not None else
            Path(__file__).resolve().parents[4]/'examples'/'agent_grip.py')
    if not script.is_file():
        raise FileNotFoundError('gripper agent process file not found')
    sim=make_living_gripper_world(seed)
    initial=closed_budgets(sim)
    origin_actor=sim.world.mechanics.bodies['actor_body'].position.copy()
    origin_stone=sim.world.mechanics.bodies['stone'].position.copy()
    linked_steps=0
    observed_color_counts=[]
    with AgentProcess([sys.executable,str(script)],timeout_s=12.) as agent:
        for i in range(steps):
            port=BodyPort(sim.world,'actor_body')
            camera=mounted_camera(sim.world,'actor_body',
                                  width=32,height=24)
            sensation=port.observe(camera,audio_duration=.004,
                                   audio_sample_rate=2000,
                                   include_proprioception=True)
            # Agent receives no absolute pose, object name or plant state.
            output=agent.act(sensation)
            if 'grip' not in output:
                raise ValueError('living grasp demonstration needs v4 grip action')
            apply_action(port,dict(protocol=4,kind='action',**output))
            linked_steps+=bool(sim.world.mechanics.grasps)
            observed_color_counts.append(
                int(len(np.unique(sensation.rgb.reshape(-1,3),axis=0))))
            sim=sim.transactional_step(dt,mechanics_substeps=4)
            check_closed_budgets(initial,closed_budgets(sim))
    target=sim.world.mechanics.bodies['stone']
    actor=sim.world.mechanics.bodies['actor_body']
    if linked_steps<steps-2 or len(sim.world.mechanics.grasps)!=1:
        raise AssertionError('the finite physical grasp was not maintained')
    if target.position[1]<=origin_stone[1]+1e-5:
        raise AssertionError('stone did not move with body-local motor')
    output=Path(out)
    output.parent.mkdir(parents=True,exist_ok=True)
    sim.save(output.with_suffix('.checkpoint.json'))
    restored=CoupledSimulator.load(output.with_suffix('.checkpoint.json'))
    if restored.to_dict()!=sim.to_dict():
        raise AssertionError('living physical grasp did not checkpoint exactly')
    budgets=closed_budgets(sim)
    report=dict(kind='living_gripper_prototype',
                seed=seed,steps=steps,world_time_s=sim.world.time,
                actor_displacement_m=(actor.position-origin_actor).tolist(),
                carried_stone_displacement_m=(target.position-origin_stone).tolist(),
                linked_steps=linked_steps,
                final_grasp_count=len(sim.world.mechanics.grasps),
                water_balance_error_m3=budgets['water_m3']-initial['water_m3'],
                carbon_balance_error_kg=budgets['carbon_kg']-initial['carbon_kg'],
                terrain_active=sim.world.terrain is not None,
                animal_count=len(sim.physical_animals),
                living_plant_count=len(sim.local_plants.plants),
                rgb_unique_color_counts=observed_color_counts,
                checkpoint_replay=True,
                caveat='compliant abstract gripper and untrained reflex, NOT System B hands/C cognition',
                passed=True)
    output.write_text(json.dumps(report,indent=2,allow_nan=False),
                      encoding='utf-8')
    return report


if __name__=='__main__':
    print(json.dumps(run_living_gripper('output/living_gripper.json'),indent=2))
