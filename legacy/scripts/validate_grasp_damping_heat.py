"""Independent reference: actual spring damping heat is not counted twice."""
import json
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def main():
    w=World(998)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=-100.
    w.add_body(Body('actor',(64,64,4),mass=10.,radius=.2))
    movable=w.add_body(Body('target',(64,64.4,4),mass=2.,radius=.15))
    w.attach_grasp('actor','target',
        actor_anchor_local=(0,.2,0),target_anchor_local=(0,-.15,0),
        stiffness_n_m=100.,damping_n_s_m=15.,
        maximum_force_n=300.,release_force_n=500.,
        release_gap_m=.3,initial_gap_m=.1)
    movable.velocity[1]=.25
    sim=CoupledSimulator(w)
    sim.register_thermal('actor',area=0.)
    sim.register_thermal('target',area=0.)
    sim.register_grasp_heat('grasp:actor',.4,.4)
    energy0={name:sim.thermal[name].energy_j for name in ('actor','target')}
    physical0=w.mechanics.kinetic_energy()+w.mechanics.grasp_potential_energy()
    sim.step(.001,mechanics_substeps=2)
    m=w.mechanics
    gained=sum(sim.thermal[name].energy_j-energy0[name] for name in energy0)
    unresolved=m.unresolved_grasp_damping_j
    source=m.grasp_damping_heat_j
    transfer_err=abs(gained-m.grasp_thermalized_j)
    accounting_err=abs(gained+unresolved-source)
    physical1=m.kinetic_energy()+m.grasp_potential_energy()
    global_error=abs(physical1+gained+unresolved-physical0)
    if not (source>0 and gained>0 and transfer_err<1e-7 and
            accounting_err<1e-7 and global_error<max(5e-4,.02*physical0)):
        raise AssertionError('finite gripper damping-thermal energy transfer failed')
    print(json.dumps(dict(
        physical_case='two_body_spring_dashpot_true_body_heat',
        measured_damping_j=source,real_body_heat_increase_j=gained,
        unresolved_dashpot_j=unresolved,
        transfer_error_j=transfer_err,
        accounting_error_j=accounting_err,
        approximate_full_mechanical_error_j=global_error,
        approximate_full_tolerance_j=max(5e-4,.02*physical0),
        passed=True),indent=2))


if __name__=='__main__':
    main()
