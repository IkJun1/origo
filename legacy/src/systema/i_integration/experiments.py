"""Ten agreed scenario capability probes. Successful execution means limited
reference mechanics exist; it DOES NOT certify real-world accuracy or full
emergent discovery. These tests run without System C.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import get_material
from systema.w_world.world import World,DAY
from systema.k_mechanics.mechanics import Body,Mechanics,DistanceJoint
from systema.vec import v3
from systema.c_chemistry.chemistry import Mixture,Reactor
from systema.t_thermal.thermal import ThermalNode,conduct
from systema.f_fluids.fluids import SurfaceWater
from systema.g_ecology.ecology import Animal,AnimalController
from systema.g_ecology.biophysics import TissueRegion
from systema.m_matter.material_processes import ClayFiring
from systema.a_acoustics.acoustics import Acoustics,Sound


def stone_knapping():
    w=World();sol=VoxelSolid.block((.12,.12,.12),.01,'flint')
    w.add_body(Body('flint',v3(2,2,2),material='flint'),solid=sol)
    original=w.mechanics.bodies['flint'].mass
    result=w.fracture('flint',(0,0,0),(1,0,0),100.)
    return dict(pieces=len(result),mass_error_kg=abs(sum(w.mechanics.bodies[i].mass for i in result)-original), reduced_order=True)

def wood_work():
    w=World();sol=VoxelSolid.block((.2,.2,.2),.01,'wood')
    w.add_body(Body('log',v3(3,3,1),material='wood'),solid=sol)
    removed=w.engrave('log',(0,.09,0),.03,1e6,'flint')
    return dict(mass_removed_kg=removed,debris_kg=w.debris.get('wood',{}).get('mass_kg',0.))

def fire():
    mix=Mixture({'WOOD':1.,'O2':6.})
    old=mix.mass_kg
    events=Reactor().step(mix,900.,100.)
    return dict(reactions=len(events),heat_j=sum(e.energy_j for e in events),mass_error_kg=abs(mix.mass_kg-old))

def building():
    m=Mechanics(ground_z=-100)
    m.add(Body('base',v3(0,0,2),v3(),.1,1,static=True))
    b=m.add(Body('beam',v3(1.5,0,2),v3(),.1,1))
    m.joint(DistanceJoint('base','beam',1.,80.,16.))
    for _ in range(300):m.step(.002)
    distance=float(np.linalg.norm(m.bodies['base'].position-b.position))
    # The CPU reference joint is a damped spring, not a hard length constraint.
    return dict(distance_m=distance,joint_length_m=1.,joint_extension_m=distance-1.,
                joint_model='compliant_spring')

def pottery():
    p=ClayFiring()
    p.advance(380.,3600.)
    p.advance(1150.,8*3600.)
    return dict(free_water_fraction=p.free_water_fraction,progress=p.ceramic_progress,material=p.effective_material)

def planting():
    w=World();before=w.get_region(2,2).ecology.vegetation_kg
    w.advance_calendar(180)
    after=w.get_region(2,2).ecology.vegetation_kg
    return dict(initial_biomass_kg=before,final_biomass_kg=after,days=180)

def hunting():
    # Energy/impulse transfer to biological tissue, not arbitrary hitpoints.
    tissue=TissueRegion(mass_kg=8,effective_area_m2=.3)
    b=tissue.impact(15.,.008,.005,120.)
    return dict(stress_pa=b['stress_pa'],damage=b['damage_increment'],blood_loss_kg=b['blood_loss_kg'])

def riding():
    c=AnimalController();animal=Animal('horse','horse',v3(3,3,1),familiarity=.8)
    mounted=c.mount(animal,75.,550.)
    m=Mechanics(gravity=v3(),ground_z=-100)
    m.add(Body('horse',v3(0,0,1),v3(),.7,550,'flesh'))
    m.add(Body('rider',v3(0,0,2),v3(),.25,75,'flesh'))
    if mounted:m.joint(DistanceJoint('horse','rider',1.,6000.,300.))
    m.bodies['horse'].force+=v3(1000,0,0)
    for _ in range(200):m.step(.001)
    return dict(mounted=mounted,rider_distance_m=float(np.linalg.norm(m.bodies['horse'].position-m.bodies['rider'].position)))

def vocal_signal():
    a=Acoustics();a.emit(Sound(v3(0,0,0),0,450,1.,.1))
    ear=v3(3,0,0);times=np.arange(0,.15,1/8000)
    wave=a.pressure_at(ear,times)
    return dict(travel_time_s=a.events[0].emit_time+a.delay(a.events[0],ear),heard=bool(np.any(np.abs(wave)>1e-6)),peak_pa=float(np.max(abs(wave))))

def inscription():
    w=World();solid=VoxelSolid.block((.15,.15,.06),.005,'limestone')
    w.add_body(Body('slab',v3(2,2,2),material='limestone'),solid=solid)
    before=solid.occupied
    path=np.linspace(-.045,.045,11)
    total=0.
    for x in path:total+=w.engrave('slab',(x,.05,.027),.012,2e6,'iron')
    return dict(remaining_voxels=solid.occupied,initial_voxels=before,mass_removed_kg=total,revision=solid.revision)

SCENARIOS={'stone_knapping':stone_knapping,'wood_work':wood_work,'fire':fire,
           'building':building,'pottery':pottery,'planting':planting,'hunting':hunting,
           'riding':riding,'vocal_signal':vocal_signal,'inscription':inscription}

def run_all():
    return {name:fn() for name,fn in SCENARIOS.items()}
