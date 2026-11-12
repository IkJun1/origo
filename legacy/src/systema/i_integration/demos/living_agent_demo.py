"""Actual out-of-process System C probe inside the integrated living World.

An untrained zero-action baseline is deliberately used to test the protocol,
the physical body and sensory boundary. This does NOT train developmental
intelligence or claim an autonomous civilization is present.
"""
from __future__ import annotations

from pathlib import Path
import json
import math
import sys
import numpy as np

from systema.i_integration.prototype import create_living_prototype
from systema.k_mechanics.mechanics import Body
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.body_sensors import mounted_camera
from systema.i_integration.agent_boundary import AgentProcess, apply_action
from systema.connections.transaction import closed_budgets,check_closed_budgets
from systema.connections.coupling import CoupledSimulator


def create_agent_prototype(seed=42):
    sim=create_living_prototype(seed)
    world=sim.world
    pos=np.array((63.,59.,world.terrain.height(63.,59.)+.35))
    world.add_body(Body('agent_body',pos,radius=.25,mass=70.,material='flesh'))
    return sim


def run_agent_probe(out,*,seed=42,steps=8,dt=.02,agent_script=None):
    if type(steps) is not int or not 1<=steps<=100:
        raise ValueError('agent probe must have 1..100 steps')
    if not math.isfinite(float(dt)) or not 0<float(dt)<=.05:
        raise ValueError('agent probe must use a finite, stable dt')
    script=(Path(agent_script) if agent_script is not None else
            Path(__file__).resolve().parents[4]/'examples'/'agent_zero.py')
    if not script.is_file():
        raise FileNotFoundError(f'agent script not found: {script}')
    sim=create_agent_prototype(seed)
    budgets=closed_budgets(sim)
    start_position=sim.world.mechanics.bodies['agent_body'].position.copy()
    actions=[]
    colors=[]
    with AgentProcess([sys.executable,str(script)],timeout_s=12.) as agent:
        for _ in range(steps):
            port=BodyPort(sim.world,'agent_body')
            camera=mounted_camera(sim.world,'agent_body',width=32,height=24)
            frame=port.observe(camera,audio_duration=.006,
                               audio_sample_rate=2000,
                               include_proprioception=True)
            # The zero-agent sees only the PROTOCOL's data, not world truth.
            action=agent.act(frame)
            version=(4 if 'grip' in action else
                     3 if 'force_n_local' in action else
                     2 if 'force_point_local_m' in action else 1)
            apply_action(port,{'protocol':version,'kind':'action',**action})
            actions.append(action)
            colors.append(int(len(np.unique(frame.rgb.reshape(-1,3),axis=0))))
            sim=sim.transactional_step(dt)
            check_closed_budgets(budgets,closed_budgets(sim))
    output=Path(out)
    output.parent.mkdir(parents=True,exist_ok=True)
    sim.save(output.with_suffix('.checkpoint.json'))
    result=dict(kind='living_agent_probe',
                steps=steps,physical_time_s=sim.world.time,
                seed=seed,
                process_protocol=(4 if all('grip' in a for a in actions)
                                  else 3 if all('force_n_local' in a for a in actions)
                                  else 1),
                zero_action_baseline=all(
                    not any(a.get('force_n_local',a.get('force_n',[])))
                    and a['sound'] is None for a in actions),
                agent_body_initial_m=start_position.tolist(),
                agent_body_final_m=sim.world.mechanics.bodies['agent_body'].position.tolist(),
                rgb_unique_colors_per_frame=colors,
                budgets=dict(closed_budgets(sim)),
                security='separate process, strict sensory schema; not OS sandbox',
                limitation='zero-action agent is NOT developmental intelligence')
    output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    return result
