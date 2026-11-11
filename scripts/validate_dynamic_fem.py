"""Independent modal elastodynamic baseline: actual nodal state vs analytic oscillator.

Run: python scripts/validate_dynamic_fem.py
Uses a tiny clamped 3D tetra mesh and one computed generalized eigenmode.
The exact reference is u(t)=A sin(omega*t)*mode for the same linear FEM M/K.
This tests the time integrator, NOT physical material calibration.
"""
from __future__ import annotations
import json
import math
from pathlib import Path

import numpy as np
from scipy.linalg import eigh
from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.s_solids.fem import TetModel


def create():
    mesh=TetModel.cube(1,1,1,.1)
    fixed=np.flatnonzero(np.isclose(mesh.xyz[:,0],0.))
    return DynamicTetSolid(mesh,1e6,.2,1000.,fixed)


def run():
    baseline=create()
    free=baseline._free
    masses=baseline._mass_dofs[free]
    lambdas, eigenvectors=eigh(baseline._kff.toarray(),np.diag(masses))
    positive=np.flatnonzero(lambdas>1.)
    assert positive.size
    index=int(positive[0])
    omega=math.sqrt(float(lambdas[index]))
    mode=eigenvectors[:,index]
    mode/=np.max(np.abs(mode))
    A=2e-5
    duration=math.pi/(2*omega)
    cases=[]
    for factor in (.32,.16,.08):
        body=create()
        count=math.ceil(duration/(factor*body.max_dt_s))
        dt=duration/count
        initial=np.zeros(body.velocity_m_s.size)
        initial[body._free]=A*omega*mode
        body.set_initial_state(velocity_m_s=initial.reshape((-1,3)))
        energy_start=body.total_energy_j
        for _ in range(count):body.step(dt)
        expected=A*mode
        actual=body.displacement_m.ravel()[body._free]
        error=float(np.linalg.norm(actual-expected)/np.linalg.norm(expected))
        drift=float(abs(body.total_energy_j-energy_start)/energy_start)
        replay=DynamicTetSolid.from_dict(body.to_dict())
        cases.append(dict(steps=count,dt_s=dt,relative_displacement_error=error,
                          relative_energy_drift=drift,checkpoint_exact=replay.to_dict()==body.to_dict(),
                          spectral_bound_s=body.max_dt_s))
    passed=bool(all(c['checkpoint_exact'] and c['relative_energy_drift']<.01 for c in cases)
                and cases[2]['relative_displacement_error']<.003
                and cases[0]['relative_displacement_error']>cases[1]['relative_displacement_error']>cases[2]['relative_displacement_error'])
    report=dict(passed=passed,model='linear_elastic_lumped_mass_velocity_verlet',
                fixed_face='x=0',poisson=.2,young_pa=1e6,density_kg_m3=1000.,
                exact='first discrete normal mode, u=A*sin(omega*t)*mode',
                angular_frequency_rad_s=omega,amplitude_m=A,
                reference_duration_s=duration,cases=cases,
                scope='standalone deformable solid; not coupled to World contact, mesh collider or whole-world energy ledger')
    path=Path('output/dynamic_fem_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    if not passed:raise AssertionError('dynamic FEM modal convergence/energy validation failed')


if __name__=='__main__':run()
