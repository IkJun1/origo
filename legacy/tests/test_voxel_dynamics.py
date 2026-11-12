"""v0.7 geometry-aware contact, mass/inertia updates and legacy fallback."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body, Mechanics
from systema.m_matter.geometry import VoxelSolid
from systema.vec import v3
from systema.k_mechanics.voxel_contacts import world_centers
from systema.connections.coupling import CoupledSimulator
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.c_chemistry.chemistry import Mixture


def test_voxel_ground_uses_real_floor_not_bounding_sphere():
    w=World()
    w.mechanics.gravity=v3()
    solid=VoxelSolid.block([1.,.2,.2],.1,'wood')
    body=w.add_body(Body('plank',position=v3(2,2,.3),material='wood'),solid=solid)
    assert body.radius > body.position[2] # bounding-sphere proxy would incorrectly touch ground
    w.mechanics.step(.01)
    assert not w.mechanics.last_contacts
    assert body.position[2]==pytest.approx(.3)
    body.position[2]=.08
    body.velocity[2]=-.5
    w.mechanics.step(.01)
    assert any(c.b is None for c in w.mechanics.last_contacts)
    assert body.position[2]>=.1-1e-4


def test_voxel_sphere_in_gap_is_not_false_contact():
    w=World()
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    cells=np.zeros((5,1,1),bool)
    cells[0,0,0]=True
    cells[4,0,0]=True
    solid=VoxelSolid(cells,.2,np.array([-.5,-.1,-.1]),'wood')
    w.add_body(Body('gap',v3(2,2,2),static=True,material='wood'),solid)
    sphere=w.add_body(Body('sphere',v3(2,2,2),radius=.15,mass=1,material='iron'))
    w.mechanics.step(.01)
    assert not w.mechanics.last_contacts
    assert np.allclose(sphere.position,v3(2,2,2))


def test_voxel_sphere_contact_generates_impulse_and_angular_response():
    w=World()
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    w.add_body(Body('cube',v3(2,2,2),material='wood',static=True),VoxelSolid.block([.4,.4,.4],.1,'wood'))
    b=w.add_body(Body('projectile',v3(2.26,2.08,2),v3(-1,0,0),.15,1.,'iron'))
    w.mechanics.step(.001)
    assert any(c.a=='cube' or c.b=='cube' for c in w.mechanics.last_contacts)
    assert b.velocity[0]>-1
    assert b.position[0]>2.26-0.001


def test_nonoverlapping_voxel_voxel_do_not_collide_inside_bounding_spheres():
    w=World()
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    a=w.add_body(Body('a',v3(2,2,2),material='wood',static=True),VoxelSolid.block([1.,.1,.1],.1,'wood'))
    b=w.add_body(Body('b',v3(2,2.3,2),material='wood'),VoxelSolid.block([1.,.1,.1],.1,'wood'))
    assert abs(a.position[1]-b.position[1]) < a.radius+b.radius
    w.mechanics.step(.01)
    assert not w.mechanics.last_contacts


def test_colliding_voxel_voxel_exchange_momentum():
    w=World()
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    a=w.add_body(Body('a',v3(2,2,2),v3(1,0,0),material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    b=w.add_body(Body('b',v3(2.17,2,2),v3(-1,0,0),material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    before=w.mechanics.momentum().copy()
    w.mechanics.step(.001)
    assert any(c.a=='a' and c.b=='b' and c.impulse>0 for c in w.mechanics.last_contacts)
    assert np.allclose(w.mechanics.momentum(),before,atol=1e-9)


def test_box_inertia_tensor_is_anisotropic_and_affects_angular_acceleration():
    w=World()
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    b=w.add_body(Body('beam',v3(2,2,2),material='wood'),VoxelSolid.block([.8,.2,.2],.1,'wood'))
    assert b.inertia_local[0,0] < b.inertia_local[1,1]
    energy_before=w.mechanics.kinetic_energy()
    assert energy_before==pytest.approx(0)
    b.torque+=v3(0,0,2.)
    w.mechanics.step(.01)
    assert b.angular_velocity[2]==pytest.approx(.02/b.inertia_local[2,2],rel=5e-4)


def test_engraving_recomputes_com_and_inertia_without_teleporting_cells():
    w=World()
    s=VoxelSolid.block([.4,.2,.2],.1,'wood')
    b=w.add_body(Body('log',v3(2,2,2),material='wood'),s)
    before=world_centers(b,s).copy()
    old_mass=b.mass
    old_inertia=b.inertia_local.copy()
    removed=w.engrave('log',(.15,0,0),.11,1e12,'iron')
    assert removed>0
    assert b.mass==pytest.approx(old_mass-removed)
    assert b.geometry_revision==s.revision
    assert not np.allclose(old_inertia,b.inertia_local)
    after=world_centers(b,s)
    assert all(any(np.allclose(p,q,atol=1e-10) for q in before) for p in after)


def test_voxel_state_and_contact_survive_snapshot_round_trip():
    w=World()
    w.mechanics.gravity=v3()
    s=VoxelSolid.block([.5,.2,.2],.1,'wood')
    b=w.add_body(Body('block',v3(2,2,.2),material='wood'),s)
    w.engrave('block',(.2,0,0),.15,1e12,'iron')
    restored=World.from_dict(w.to_dict())
    other=restored.mechanics.bodies['block']
    assert 'block' in restored.mechanics.voxel_shapes
    assert np.allclose(other.inertia_local,b.inertia_local)
    assert np.allclose(other.position,b.position)
    w.mechanics.step(.01)
    restored.mechanics.step(.01)
    assert np.allclose(restored.mechanics.bodies['block'].position,b.position)


def test_legacy_snapshot_without_tensor_is_restored_with_shape_tensor():
    w=World()
    w.add_body(Body('block',v3(2,2,2),material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    old=w.to_dict(); old['version']=1
    old['mechanics']['bodies'][0].pop('inertia_local')
    recovered=World.from_dict(old)
    assert recovered.mechanics.bodies['block'].inertia_local is not None
    assert 'block' in recovered.mechanics.voxel_shapes


def test_fracture_detaches_joints_and_keeps_shape_registered():
    w=World()
    w.add_body(Body('block',v3(2,2,2),material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    w.add_body(Body('fixed',v3(3,2,2),static=True))
    from systema.k_mechanics.mechanics import DistanceJoint
    w.mechanics.joint(DistanceJoint('block','fixed',1.))
    children=w.fracture('block',(0,0,0),(1,0,0),1e12)
    assert len(children)==2
    assert not w.mechanics.joints
    assert 'block' not in w.mechanics.voxel_shapes
    assert all(key in w.mechanics.voxel_shapes for key in children)
    w.mechanics.step(.001)


def test_reactive_geometry_inertia_updates_after_mass_change():
    w=World()
    s=VoxelSolid.block([.4,.2,.2],.1,'wood')
    b=w.add_body(Body('wood',v3(2,2,2),material='wood'),s)
    sim=CoupledSimulator(w)
    sim.register_thermal('wood')
    sim.attach_reactive_object('wood',ReactiveObject(Mixture({'WOOD':10}),Mixture({'O2':60})))
    before=b.inertia_local.copy()
    sim.thermal['wood'].temp_k=900
    sim.step(.1)
    assert np.allclose(b.inertia_local,w.geometry['wood'].mass_properties()[2])
    assert not np.allclose(before,b.inertia_local)
    assert b.mass==pytest.approx(w.geometry['wood'].mass)


def test_rotated_long_voxel_ground_uses_orientation():
    w=World()
    w.mechanics.gravity=v3()
    from math import sqrt
    q=[sqrt(.5),0,sqrt(.5),0] # +90 degrees about Y: long X becomes vertical
    s=VoxelSolid.block([.6,.1,.1],.1,'wood')
    b=w.add_body(Body('rotated',v3(2,2,.29),orientation=q,material='wood'),s)
    w.mechanics.step(.01)
    assert any(c.b is None for c in w.mechanics.last_contacts)
    assert b.position[2] >= .3-2e-5


def test_voxel_buoyancy_displaces_real_volume_not_bounding_sphere():
    from systema.f_fluids.fluids import SurfaceWater
    from systema.units import G
    w=World()
    w.mechanics.gravity=v3()
    s=VoxelSolid.block([1.,.2,.2],.1,'wood')
    b=w.add_body(Body('plank',v3(1.5,1.5,.4),material='wood'),s)
    sim=CoupledSimulator(w)
    sim.water=SurfaceWater.flat(4,4,dx=1.)
    sim.water.depth[:]=2.
    sim._fluid_forces(.01)
    assert b.force[2] == pytest.approx(1000.*G*s.occupied*s.cell_volume,rel=1e-12)
    assert b.force[2] < sim.water.sphere_buoyancy(b.radius,b.position[2],2.)


def test_surface_wear_and_3d_solid_share_same_bulk_mass_ledger():
    w=World()
    s=VoxelSolid.block([.2,.2,.2],.05,'wood')
    b=w.add_body(Body('plate',v3(2,2,2),material='wood'),s)
    original=b.mass
    removed=w.engrave_surface('plate',0,0,.05,1e10,'iron')
    assert removed>0
    assert b.mass==pytest.approx(original-removed,rel=1e-8)
    assert s.mass==pytest.approx(b.mass)
    assert np.allclose(b.inertia_local,s.mass_properties()[2])
    recovered=World.from_dict(w.to_dict())
    assert recovered.mechanics.bodies['plate'].mass==pytest.approx(b.mass)


def test_voxel_pair_response_angular_momentum_about_origin():
    w=World()
    w.mechanics.gravity=v3()
    w.mechanics.ground_z=-100
    shape=VoxelSolid.block([.2,.2,.2],.1,'wood')
    a=w.add_body(Body('a',v3(2,2,2),v3(1,0,0),material='wood'),shape)
    b=w.add_body(Body('b',v3(2.17,2.05,2),v3(-1,0,0),material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    # Contact response is impulse-conservative about a fixed world origin; the
    # one-point correction can introduce a small orbital-angular error due to
    # discrete position correction, so check impulsive momentum separately.
    def angular():
        return sum((np.cross(body.position,body.mass*body.velocity)
                    +body.inertia_world@body.angular_velocity
                    for body in (a,b)),start=v3())
    before=angular().copy()
    w.mechanics.step(1e-5)
    after=angular()
    assert np.linalg.norm(after-before) < 1e-3


def test_shape_demo_exports_physical_mesh_and_diagnostics(tmp_path):
    from systema.i_integration.demos.shape_demo import run
    from pathlib import Path
    rep=run(tmp_path)
    assert rep['mass_balance_error_kg']<1e-9
    # Contact is episodic: last frame can be contact-free after rebound.
    assert rep['accumulated_contacts']>0
    assert (tmp_path/'engine_mesh'/'engine_scene.json').exists()
    assert (tmp_path/'world.json').exists()
    restored=World.load(tmp_path/'world.json')
    assert 'wooden-beam' in restored.mechanics.voxel_shapes


def test_rotating_engraving_conserves_linear_momentum_in_debris_ledger():
    w=World()
    solid=VoxelSolid.block([.4,.2,.2],.1,'wood')
    b=w.add_body(Body('spin',v3(2,2,2),v3(1,2,3),material='wood',
                      angular_velocity=v3(0,0,8)),solid)
    original=b.mass*b.velocity.copy()
    removed=w.engrave('spin',(.15,0,0),.11,1e12,'iron')
    assert removed>0
    remaining=b.mass*b.velocity
    fragment=np.asarray(w.debris['wood']['momentum_kg_m_s'])
    assert np.allclose(original,remaining+fragment,atol=1e-10)
