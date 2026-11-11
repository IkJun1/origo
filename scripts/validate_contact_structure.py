"""Actual contact momentum -> local FEM loads -> equivalent static support audit."""
import json
from pathlib import Path

import numpy as np

from systema.connections.coupling import CoupledSimulator
from systema.s_solids.fem import TetModel
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def run():
    world=World(104)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('beam',(64.,64.,3.),static=True),
                   solid=VoxelSolid.block((1.,.2,.2),.1,'iron'))
    tool=world.add_body(Body('tool',(64.4,64.,3.151),velocity=(.8,0.,-1.),radius=.05,mass=1.))
    model=TetModel.cube(10,2,2,.1)
    model.xyz-=np.array([.5,.1,.1])
    fixed=np.flatnonzero(np.isclose(model.xyz[:,0],-.5))
    sim=CoupledSimulator(world)
    momentum_before=tool.mass*tool.velocity.copy()
    sim.step(.01,mechanics_substeps=4)
    before=sim.to_dict()
    response=sim.contact_structure_response('beam',model,fixed,1e9,.2)
    expected=(momentum_before-tool.mass*tool.velocity)/.01
    actual=np.asarray(response['nodal_forces_local_n']).sum(axis=0)
    load_error=float(np.linalg.norm(actual-expected))
    passed=(load_error<=1e-10 and response['force_balance_residual_n']<=1e-8
            and response['moment_balance_residual_n_m']<=1e-8 and sim.to_dict()==before)
    report=dict(passed=bool(passed),window_duration_s=.01,mechanics_substeps=4,
                young_pa=1e9,poisson=.2,source_box_m=[1.,.2,.2],
                expected_average_force_n=expected.tolist(),actual_average_force_n=actual.tolist(),
                load_residual_n=load_error,force_balance_residual_n=response['force_balance_residual_n'],
                moment_balance_residual_n_m=response['moment_balance_residual_n_m'],
                equivalent_strain_energy_j=response['equivalent_strain_energy_j'],
                response_kind=response['response_kind'],physical_deformation_applied=False)
    output=Path('output/contact_structure_validation.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(dict(metrics=report,response=response),indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    if not passed:
        raise AssertionError('observed contact to FEM force/moment audit failed')


if __name__=='__main__':
    run()
