"""World-level F1a analytical translation, mass/energy and restart validation.

Only independent deformable material ownership is exercised. This explicitly
does not validate deformable-rigid collision or rendering/sensor geometry.
"""
import json
from pathlib import Path
import numpy as np

from systema.w_world.world import World
from systema.s_solids.fem import TetModel
from systema.s_solids.dynamic_fem import DynamicTetSolid


def run():
    mesh=TetModel.cube(1,1,1,.1)
    solid=DynamicTetSolid(mesh,1e6,.2,1000.)
    velocity=np.array([.003,-.002,.001])
    solid.set_initial_state(velocity_m_s=velocity)
    origin=np.array([64.,64.,2.])
    world=World(19,mechanics='cpu')   # CPU explicit deformable owner (F1); Chrono FEA: K3-fea
    world.add_deformable('elastic_test',solid,origin)
    initial_mass=float(solid.node_mass_kg.sum())
    initial_energy=solid.total_energy_j
    initial_momentum=solid.linear_momentum_n_s.copy()
    duration=.004
    world.advance(duration,physics_step=.001)
    reference=origin+mesh.xyz+velocity*duration
    error=float(np.max(np.abs(world.deformable_world_vertices('elastic_test')-reference)))
    energy_error=float(abs(solid.total_energy_j-initial_energy))
    momentum_error=float(np.linalg.norm(solid.linear_momentum_n_s-initial_momentum))
    same_owner=world.deformables['elastic_test'] is solid
    snapshot=json.loads(json.dumps(world.to_dict()))
    replay=World.from_dict(snapshot)
    exact_checkpoint=replay.to_dict()==snapshot
    for _ in range(4):
        world.advance(.0005,physics_step=.0005)
        replay.advance(.0005,physics_step=.0005)
    exact_replay=world.to_dict()==replay.to_dict()
    passed=bool(initial_mass>0 and error<1e-11 and energy_error<1e-10
                and momentum_error<1e-10 and same_owner and exact_checkpoint
                and exact_replay and not world.mechanics.bodies
                and not world.geometry)
    result=dict(passed=passed,scope='F1a standalone deformable in persistent World, no rigid contact',
                duration_s=duration, initial_mass_kg=initial_mass,
                max_vertex_translation_error_m=error,kinetic_energy_error_j=energy_error,
                momentum_error_n_s=momentum_error,
                owner_identity_preserved=same_owner,
                checkpoint_exact=exact_checkpoint,continuation_exact=exact_replay,
                accepted_S01=False, accepted_EXP04=False)
    path=Path('output/world_deformable_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    if not passed:raise AssertionError('F1a World deformable reference invariants failed')


if __name__=='__main__':
    run()
