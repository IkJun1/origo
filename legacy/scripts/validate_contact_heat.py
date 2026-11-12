"""T03 isolated impact: K + real body heat + unresolved impulse loss is closed."""
import json
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def main():
    w=World(977)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=0.
    w.add_body(Body('iron',(64.,64.,.105),velocity=(0.,0.,-3.),
                    mass=2.,radius=.1,material='iron'))
    s=CoupledSimulator(w)
    node=s.register_thermal('iron',area=0.)
    s.register_contact_heat('iron',.25)
    kinetic_before=w.mechanics.kinetic_energy()
    heat_before=node.energy_j
    s.step(.01,mechanics_substeps=1)
    m=w.mechanics
    heat_gain=s.thermal['iron'].energy_j-heat_before
    leftover=m.unresolved_contact_dissipation_j
    residual=abs(m.kinetic_energy()+heat_gain+leftover-kinetic_before)
    share_error=abs(heat_gain-.25*m.contact_dissipation_j)
    if not (m.contact_dissipation_j>0 and m.contact_thermalized_j>0):
        raise AssertionError('expected positive audited contact and heat')
    if residual>1e-7 or share_error>1e-8:
        raise AssertionError('isolated collision mechanical-thermal budget violated')
    print(json.dumps(dict(
        physical_case='isolated_Cpu_ground_impact',
        kinetic_before_j=kinetic_before,
        kinetic_after_j=m.kinetic_energy(),
        positive_contact_loss_j=m.contact_dissipation_j,
        actual_body_heat_gain_j=heat_gain,
        unresolved_loss_j=leftover,
        closed_energy_error_j=residual,
        share_error_j=share_error,
        passed=True),indent=2))


if __name__=='__main__':
    main()
