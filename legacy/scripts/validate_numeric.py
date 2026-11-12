#!/usr/bin/env python3
"""Reproducible numerical reference tests; script creates JSON evidence."""
import sys,json,time,platform,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from systema.k_mechanics.mechanics import Mechanics,Body
from systema.m_matter.geometry import VoxelSolid
from systema.vec import v3
from systema.s_solids.fem import TetModel
from systema.f_fluids.fluids import SurfaceWater
from systema.t_thermal.thermal import ThermalNode,conduct
from systema.c_chemistry.chemistry import Mixture,Reactor
from systema.w_world.world import World
from systema.e_electromagnetism.electromagnetism import DCCircuit,electric_force
from systema.a_acoustics.acoustics import Acoustics,Sound
from systema.k_mechanics.engines import backend_status

result={'platform':platform.platform(),'python':platform.python_version(),'components':{},'backends':backend_status()}

def record(name,data,pass_condition):
    result['components'][name]={'values':data,'pass':bool(pass_condition)}

def fall(n):
    m=Mechanics(ground_z=-10000);b=m.add(Body('x',v3(0,0,20)))
    for _ in range(n):m.step(1/n)
    return abs(b.position[2]-(20-9.80665/2))
err=[fall(n) for n in (30,60,120,240)]
record('free_fall_convergence',{'dt_s':[1/n for n in (30,60,120,240)],'position_abs_error_m':err},err[-1]<.025 and all(err[i+1]<err[i] for i in range(3)))

mat=VoxelSolid.block((.2,.2,.2),.02,'granite');old=mat.mass
p=mat.slice_plane((0,0,0),(1,0,0),1e5)
record('fracture_mass',{'before_kg':old,'after_kg':sum(x.mass for x in p)},len(p)==2 and abs(old-sum(x.mass for x in p))<1e-9)

w=SurfaceWater.flat(32,32,dx=.5);rng=np.random.default_rng(42);w.depth[:]=rng.uniform(0,.5,size=w.depth.shape)
old=w.volume_m3
for _ in range(300):w.step(.01)
record('surface_water_closed_mass',{'initial_m3':old,'final_m3':w.volume_m3,'min_depth_m':float(w.depth.min())},abs(old-w.volume_m3)<1e-8 and w.depth.min()>=0)

a=ThermalNode('a',5,2200,1100);b=ThermalNode('b',2,450,280);energy0=a.energy_j+b.energy_j
for _ in range(50):conduct(a,b,800,.2)
record('two_body_conduction',{'energy_relative_error':abs(a.energy_j+b.energy_j-energy0)/energy0,'hot_final_k':a.temp_k,'cold_final_k':b.temp_k},abs(a.energy_j+b.energy_j-energy0)<1e-6)

mixture=Mixture({'WOOD':1.,'O2':6.});mass0=mixture.mass_kg;elem0=mixture.elemental_moles()
for _ in range(100):Reactor().step(mixture,950,.5)
elem1=mixture.elemental_moles()
record('reactor_atom_mass',{'mass_delta_kg':mixture.mass_kg-mass0,'element_delta_mol':{k:elem1[k]-v for k,v in elem0.items()}},abs(mixture.mass_kg-mass0)<1e-10 and all(abs(elem1[k]-v)<1e-9 for k,v in elem0.items()))

fem=TetModel.cube(2,2,2,.05);fixed=np.where(fem.xyz[:,2]==0)[0];top=np.where(fem.xyz[:,2]==.1)[0]
F=np.zeros_like(fem.xyz);F[top,2]=100/len(top)
res=fem.solve(1e9,.25,fixed,F)
record('fem_symmetric_positive',{'strain_energy_j':res.strain_energy_j,'max_stress_pa':float(res.max_principal_stress().max())},res.strain_energy_j>0 and np.all(np.isfinite(res.stress)))

c=DCCircuit();c.fix_voltage('plus',12);c.fix_voltage('ground',0)
c.add_resistor('plus','node',100);c.add_resistor('node','ground',200)
volts,amps,heat=c.solve()
record('dc_ohm',{'middle_voltage_v':volts['node'],'power_w':sum(heat.values())},abs(volts['node']-8)<1e-12 and abs(sum(heat.values())-.48)<1e-10)

ac=Acoustics(speed=340);s=Sound(v3(0,0,0),0,500,1.,.2)
ac.emit(s)
record('sound_travel',{'delay_s':ac.delay(s,(34,0,0))},abs(ac.delay(s,(34,0,0))-.1)<1e-14)

x=World(100);x.advance_calendar(365*10);r=x.get_region(10,11)
y=World(100);y.advance_calendar(200);y.get_region(10,11);y.advance_calendar(365*10-200);rr=y.get_region(10,11)
record('lazy_revisit_invariance',{'days':3650,'plant_biomass_path_A_kg':r.ecology.vegetation_kg,'plant_biomass_path_B_kg':rr.ecology.vegetation_kg},abs(r.ecology.vegetation_kg-rr.ecology.vegetation_kg)<1e-10)

w1=World();w1.add_body(Body('stone',v3(50,50,20)))
w1.advance(.5,physics_step=.01)
world_copy=World.from_dict(w1.to_dict())
w1.advance(.5,physics_step=.01);world_copy.advance(.5,physics_step=.01)
diff=float(np.linalg.norm(w1.mechanics.bodies['stone'].position-world_copy.mechanics.bodies['stone'].position))
record('snapshot_restart',{'position_difference_m':diff},diff<1e-14)

# simple scaling probe; not indicative of GPU/full multiphysics
perf={}
for count in (1,25,100):
    eng=Mechanics()
    for i in range(count):
        eng.add(Body(str(i),v3(2.5*(i%10),2.5*(i//10),2.+(i%3)*1.2)))
    st=time.perf_counter()
    for _ in range(60):eng.step(1/120)
    perf[count]=round(time.perf_counter()-st,6)
record('reference_cpu_throughput',{'wall_seconds_for_60_steps_by_body_count':perf},True)

result['all_passed']=all(x['pass'] for x in result['components'].values())
result['scope_notice']='These checks validate reduced-order numerical kernels, not absolute real-world fidelity or external engine compatibility.'
out=Path('output/numeric_validation.json');out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
if not result['all_passed']:raise SystemExit(1)
