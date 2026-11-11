"""Reference impulse-to-grid energy closure and physical contact cell locality."""
from __future__ import annotations
import json
import numpy as np
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def run():
    w=World(988)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=0.
    w.add_body(Body('impact',(64.,64.,.105),
                    velocity=(0.,0.,-3.),mass=2.,radius=.1,material='iron'))
    sim=CoupledSimulator(w)
    field=HeatField3D(np.full((3,3,3),300.),np.ones((3,3,3)),
                      np.full((3,3,3),1000.),np.full((3,3,3),1e-9),1.)
    sim.heat_fields['soil_heat']=field
    sim.register_contact_grid_heat('impact','soil_heat',(63.,63.,-1.),.75)
    before_k=w.mechanics.kinetic_energy()
    before_grid=field.energy_j
    sim.step(.01,mechanics_substeps=1)
    heat_added=field.energy_j-before_grid
    unresolved=w.mechanics.unresolved_contact_dissipation_j
    err=abs(w.mechanics.kinetic_energy()+heat_added+unresolved-before_k)
    mask=np.abs(field.temperature-300.)>1e-10
    if not (w.mechanics.contact_dissipation_j>0 and
            heat_added>0 and int(mask.sum())==1 and mask[1,1,1] and err<1e-7):
        raise AssertionError('contact heat not conserved at physical 3D contact cell')
    print(json.dumps(dict(
        case='measured_discrete_impact_to_collocated_3d_thermal_cell',
        kinetic_initial_j=before_k,
        measured_contact_loss_j=w.mechanics.contact_dissipation_j,
        heat_to_actual_cell_j=heat_added,
        unresolved_contact_j=unresolved,
        energy_residual_j=err,
        impacted_cell=[1,1,1],
        passed=True),indent=2))


if __name__=='__main__':
    run()
