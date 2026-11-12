"""S01 numerical benchmark: exact 3D nu=0 pure bending, not EXP04 signoff.

Conditions and thresholds were fixed before the first run; see the B1/B2 rows
in docs/NUMERICS.md section 7. No experimental material calibration is implied.
"""
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np

from systema.s_solids.fem import TetModel


def end_loads(model, bending):
    """Integrate linear traction exactly over each exposed end triangle."""
    faces=Counter(tuple(sorted(tet[list(face)])) for tet in model.tets
                  for face in ((0,1,2),(0,1,3),(0,2,3),(1,2,3)))
    loads=np.zeros_like(model.xyz)
    inertia=.2*.2**3/12.
    for ids,count in faces.items():
        xyz=model.xyz[list(ids)]
        if count!=1 or not np.allclose(xyz[:,0],1.,rtol=0.,atol=1e-12):
            continue
        area=np.linalg.norm(np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]))/2.
        traction=np.zeros((3,3))
        traction[:,0]=(-xyz[:,2]/inertia if bending else 100./.2**2)
        # Consistent linear-triangle load: integral(N_i*t) = A/12*(sum(t)+t_i).
        loads[list(ids)]+=area/12.*(traction.sum(axis=0)+traction)
    return loads


def solve_case(cells, bending):
    pitch=.2/cells
    model=TetModel.cube(5*cells,cells,cells,pitch)
    model.xyz[:,1:]-=.1
    original=model.xyz.copy()
    forces=end_loads(model,bending)
    result=model.solve(1e9,0.,np.flatnonzero(model.xyz[:,0]==0.),forces)
    if not np.array_equal(original,model.xyz):
        raise AssertionError('static solve mutated reference geometry')
    end=np.isclose(model.xyz[:,0],1.)
    inertia=.2*.2**3/12.
    exact_displacement=(1./(2.*1e9*inertia) if bending else 100./(1e9*.2**2))
    exact_energy=(1./(2.*1e9*inertia) if bending else 100.**2/(2.*1e9*.2**2))
    displacement=float(result.displacement[end,2 if bending else 0].mean())
    force=forces.sum(axis=0)
    moment=np.cross(model.xyz,forces).sum(axis=0)
    target_force=np.array([0. if bending else 100.,0.,0.])
    target_moment=np.array([0.,-1. if bending else 0.,0.])
    force_error=float(np.linalg.norm(force-target_force))
    moment_error=float(np.linalg.norm(moment-target_moment))
    work_error=abs(float(np.sum(forces*result.displacement))/2.-result.strain_energy_j)
    balance=forces+result.reaction_forces
    support_force_error=float(np.linalg.norm(balance.sum(axis=0)))
    support_moment_error=float(np.linalg.norm(np.cross(model.xyz,balance).sum(axis=0)))
    record=dict(cell_m=pitch,elements=len(model.tets),nodes=len(model.xyz),
                displacement_m=displacement,reference_displacement_m=exact_displacement,
                displacement_relative_error=abs(displacement/exact_displacement-1.),
                strain_energy_j=result.strain_energy_j,reference_energy_j=exact_energy,
                energy_relative_error=abs(result.strain_energy_j/exact_energy-1.),
                force_residual_n=force_error,moment_residual_n_m=moment_error,
                support_force_residual_n=support_force_error,
                support_moment_residual_n_m=support_moment_error,
                work_energy_residual_j=work_error)
    if (not all(math.isfinite(v) for v in record.values()) or
        force_error>1e-12 or moment_error>1e-12 or work_error>1e-10 or
        support_force_error>1e-10 or support_moment_error>1e-10):
        raise AssertionError(f'load/work balance failed: {record}')
    if not bending and max(record['displacement_relative_error'],record['energy_relative_error'])>1e-10:
        raise AssertionError(f'axial analytical patch failed: {record}')
    return record


def run():
    bending=[solve_case(n,True) for n in (1,2,4,8)]
    axial=solve_case(2,False)
    passed=True
    for metric in ('displacement_relative_error','energy_relative_error'):
        errors=[r[metric] for r in bending]
        passed=passed and errors[-1]<=.10 and all(a>b for a,b in zip(errors,errors[1:]))
    coarse_passed=all(bending[2][key]<=.10 for key in
                      ('displacement_relative_error','energy_relative_error'))
    report=dict(benchmark='S01-pure-bending-v2',passed=bool(passed),
                coarse_target_passed=coarse_passed,
                conditions=dict(length_m=1.,width_m=.2,height_m=.2,
                                young_pa=1e9,poisson=0.,moment_n_m=1.),
                thresholds=dict(finest_relative_error=.10,force_residual_n=1e-12,
                                moment_residual_n_m=1e-12,work_energy_residual_j=1e-10,
                                support_force_residual_n=1e-10,support_moment_residual_n_m=1e-10,
                                axial_relative_error=1e-10),
                bending=bending,axial=axial,
                scope='Synthetic homogeneous linear elasticity; no contact, fracture, '
                      'experimental calibration, native solver or EXP04 acceptance.')
    output=Path('output/structural_validation.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    if not passed:
        raise AssertionError('bending failed predeclared accuracy/convergence thresholds')


if __name__=='__main__':
    run()
