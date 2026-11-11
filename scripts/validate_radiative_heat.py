"""Standalone T01 radiative pair analytical-rate and temporal-convergence audit."""
from __future__ import annotations

import json
import math

import numpy as np

from systema.t_thermal.heat_field import HeatField3D
from systema.t_thermal.radiative_heat import (
    RadiativePatchLink,STEFAN_BOLTZMANN_W_M2_K4,
    exchange_radiative_patch_heat)


def reference_pair(dt,number,epsilon=.8):
    heat={}
    for i,temp in enumerate((350.,280.)):
        array=np.full((2,2,2),300.,dtype=float)
        array[0,0,0]=temp
        heat[(i,0)]=HeatField3D(
            array,np.ones((2,2,2)),np.full((2,2,2),1000.),
            np.full((2,2,2),1e-9),1.)
    link=RadiativePatchLink((0,0),(0,0,0),(1,0),(0,0,0),
                           1.,.8,epsilon,epsilon)
    total_initial=sum(h.energy_j for h in heat.values())
    for _ in range(number):
        exchange_radiative_patch_heat(heat,[link],duration_s=dt)
    total_after=sum(h.energy_j for h in heat.values())
    return (
        (float(heat[(0,0)].temperature[0,0,0]),
         float(heat[(1,0)].temperature[0,0,0])),
        total_initial,total_after)


def run():
    # Independent RK4 reference for two equal 1000 J/K heat stores.
    sigma=STEFAN_BOLTZMANN_W_M2_K4
    conductance=sigma/(1/.8+1/.8-2+1/.8)
    def rhs(a,b):
        q=conductance*(a**4-b**4)/1000.
        return (-q,q)
    a,b=350.,280.
    dt=.1/2048.
    for _ in range(2048):
        k1=rhs(a,b)
        k2=rhs(a+dt*k1[0]/2,b+dt*k1[1]/2)
        k3=rhs(a+dt*k2[0]/2,b+dt*k2[1]/2)
        k4=rhs(a+dt*k3[0],b+dt*k3[1])
        a+=dt*(k1[0]+2*k2[0]+2*k3[0]+k4[0])/6
        b+=dt*(k1[1]+2*k2[1]+2*k3[1]+k4[1])/6
    error=[]
    for n in (1,2,4,8,16):
        (x,y),initial,final=reference_pair(.1/n,n)
        error.append(max(abs(x-a),abs(y-b)))
        if not math.isclose(initial,final,rel_tol=2e-12,abs_tol=1e-8):
            raise AssertionError('radiative heat inventory not conserved')
    if not (error[-1]<error[0] and
            all(x>=y*.99 for x,y in zip(error,error[1:]))):
        raise AssertionError('radiation explicit integration failed convergence')
    print(json.dumps(dict(
        case='two_equal_capacity_diffuse_gray_radiative_patches',
        time_s=.1,rk4_temperature_k=[a,b],
        explicit_error_k=error,
        converges=True,closed_energy=True),indent=2))


if __name__=='__main__':
    run()
