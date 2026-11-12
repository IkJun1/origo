"""Independent, inspectable numerical invariants for the executable System A.

Each scenario owns a fresh authoritative World. Measurements are written
with their SI units and explicit acceptance threshold; this is NOT a
laboratory measurement of real materials or ecological plausibility.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.i_integration.prototype import create_living_prototype
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import closed_budgets,check_closed_budgets


def _check(label,value,max_error,units,**detail):
    measured=float(value)
    if not math.isfinite(measured) or measured<0 or measured>max_error:
        raise AssertionError(f'{label}: {measured} {units} exceeds {max_error}')
    return dict(name=label,measured=measured,maximum=float(max_error),
                units=units,passed=True,**detail)


def run_physics_audit(out,*,seed=42,include_subprocess=True):
    if type(seed) is not int or not 0<=seed<2**32:
        raise ValueError('audit seed must be a 32-bit unsigned integer')
    if type(include_subprocess) is not bool:
        raise ValueError('include_subprocess must be boolean')
    measured=[]

    # 1: genuine off-axis 3D voxel gyroscope; no external world torque.
    w=World(seed)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=-100.
    b=w.add_body(Body('asymmetric',(64.,64.,4.),material='wood'),
                 VoxelSolid.block((.5,.3,.2),.1,'wood'))
    b.angular_velocity[:]=[2.,3.,6.]
    l0=w.mechanics.angular_momentum().copy()
    k0=w.mechanics.kinetic_energy()
    for _ in range(600):w.step_mechanics(.0002)
    relative_l=float(np.linalg.norm(w.mechanics.angular_momentum()-l0)/
                     max(np.linalg.norm(l0),1e-15))
    relative_k=float(abs(w.mechanics.kinetic_energy()-k0)/k0)
    measured.append(_check('free_rotor_angular_momentum',relative_l,.002,'fraction'))
    measured.append(_check('free_rotor_kinetic_energy',relative_k,.002,'fraction'))

    # 2: actor work must be accounted separately from internal spring forces.
    w=World(seed+1)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=-100.
    w.add_body(Body('actor',(64.,64.,4.),mass=10.,radius=.2))
    object_body=w.add_body(Body('object',(64.,64.38,4.),mass=2.,radius=.15))
    w.attach_grasp('actor','object',
                   actor_anchor_local=(0,.2,0),
                   target_anchor_local=(0,-.15,0),
                   stiffness_n_m=100.,damping_n_s_m=15.,
                   maximum_force_n=500.,release_force_n=800.)
    object_body.velocity[1]=.2
    m=w.mechanics
    p0=m.momentum().copy()
    initial=m.kinetic_energy()+m.grasp_potential_energy()
    for _ in range(400):
        m.bodies['actor'].force[:]=[0.,25.,0.]
        w.step_mechanics(.0002,substeps=2)
    stored=m.kinetic_energy()+m.grasp_potential_energy()+m.grasp_damping_heat_j
    mechanical_error=abs(stored-initial-m.external_load_work_j)
    measured.append(_check('actuator_spring_damping_energy',mechanical_error,
                           max(1e-6,.02*abs(m.external_load_work_j)),'J',
                           applied_work_j=m.external_load_work_j,
                           dashpot_reservoir_j=m.grasp_damping_heat_j))
    measured.append(_check('grasp_linear_momentum',
                           np.linalg.norm(m.momentum()-p0-np.array([0.,2.,0.])),
                           1e-8,'kg*m/s'))

    # 3: true inelastic contact K loss, separately from numerical kinetic gains.
    w=World(seed+2)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=0.
    w.add_body(Body('impact',(64.,64.,.105),mass=2.,radius=.1,
                    velocity=(0.,0.,-3.)))
    m=w.mechanics
    initial=m.kinetic_energy()
    w.step_mechanics(.01)
    if not m.contact_dissipation_j>0:
        raise AssertionError('impact did not dissipate energy')
    residual=abs(m.kinetic_energy()+m.contact_dissipation_j-
                 m.contact_numerical_gain_j-initial)
    measured.append(_check('collision_kinetic_energy',residual,1e-9,'J',
                           contact_dissipation_j=m.contact_dissipation_j))

    # 4: living world with finite atmospheric/soil/surface water and plants.
    living=create_living_prototype(seed)
    budget0=closed_budgets(living)
    source=living.to_dict()
    evolved=living.transactional_advance(.08,dt=.02,max_steps=4)
    check_closed_budgets(budget0,closed_budgets(evolved))
    if living.to_dict()!=source:
        raise AssertionError('living audit source mutated')
    if CoupledSimulator.from_dict(evolved.to_dict()).to_dict()!=evolved.to_dict():
        raise AssertionError('living checkpoint diverged')
    budget1=closed_budgets(evolved)
    measured.append(_check('closed_water_inventory',
                           abs(budget1['water_m3']-budget0['water_m3']),
                           1e-8,'m3'))
    measured.append(_check('closed_carbon_inventory',
                           abs(budget1['carbon_kg']-budget0['carbon_kg']),
                           1e-8,'kg'))

    cooperation=None
    if include_subprocess:
        from systema.i_integration.demos.cooperative_gripper import run_cooperative_grip
        cooperation=run_cooperative_grip(steps=25,dt=.01)
        measured.append(_check('two_agent_world_impulse',
                               cooperation['total_momentum_error_kg_m_s'],
                               1e-6,'kg*m/s',
                               physical_links=cooperation['grasp_count'],
                               agent_processes=cooperation['process_count']))

    report=dict(schema=1,kind='system_a_physics_reference_audit',
                seed=seed,scenario_count=len(measured),passed=True,
                measurements=measured,
                living=dict(plants=len(evolved.local_plants.plants),
                            animals=len(evolved.physical_animals),
                            water_m3=budget1['water_m3'],
                            carbon_kg=budget1['carbon_kg']),
                caveat='Model internal numerical consistency; NOT calibrated physical fidelity')
    if cooperation is not None:report['cooperative_grip']=cooperation
    output=Path(out)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    return report
