"""Thermal/geometry topology lifecycle: no orphaned energy or identity."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.c_chemistry.chemistry import Mixture
from systema.t_thermal.thermal import PhaseWater
from systema.vec import v3


def make_sim(disconnected=False,mixture=False):
    cells=np.ones((5,1,1),bool)
    if disconnected:cells[2,0,0]=False
    solid=VoxelSolid(cells,.1,v3(-.25,-.05,-.05),'wood')
    world=World(21)
    world.mechanics.ground_z=-100.
    kwargs={'mixture':Mixture({'WOOD':3.,'O2':5.},energy_j=100.)} if mixture else {}
    b=world.add_body(Body('beam',[3.,3.,3.],velocity=v3(.5,.1,0.),
                          angular_velocity=v3(0,0,1),material='wood'),solid,**kwargs)
    sim=CoupledSimulator(world)
    node=sim.register_thermal('beam',area=2.)
    node.temp_k=450.
    return sim


def test_standalone_thermal_split_preserves_energy_mass_and_velocity():
    sim=make_sim(disconnected=True)
    original_energy=sim.thermal['beam'].energy_j
    before_mass=sim.world.mechanics.bodies['beam'].mass
    before_p=sim.world.mechanics.momentum()
    children=sim.split_disconnected_thermal('beam')
    assert len(children)==2
    assert 'beam' not in sim.thermal
    assert 'beam' not in sim.world.geometry
    assert set(sim.thermal)==set(children)
    assert all(sim.thermal[k].temp_k==450. for k in children)
    assert sum(sim.thermal[k].energy_j for k in children)==pytest.approx(original_energy,rel=1e-10)
    assert sum(sim.world.mechanics.bodies[k].mass for k in children)==pytest.approx(before_mass)
    assert sim.world.mechanics.momentum()==pytest.approx(before_p,abs=1e-10)
    assert sum(sim.thermal[k].area for k in children)==pytest.approx(2.)
    sim.step(.001)
    assert set(sim.thermal)==set(children)


def test_plane_cut_reassigns_world_mixture_and_thermal_separately():
    sim=make_sim(mixture=True)
    energy_before=sim.thermal['beam'].energy_j
    chem_before=sim.world.mixture['beam'].energy_j
    original_species=dict(sim.world.mixture['beam'].moles)
    children=sim.fracture_thermal('beam',(0,0,0),(1,0,0),1e15)
    assert len(children)==2
    assert set(sim.world.mixture)==set(children)
    assert sum(sim.world.mixture[k].energy_j for k in children)==pytest.approx(chem_before)
    assert {name:sum(sim.world.mixture[k].moles[name] for k in children) for name in original_species}==pytest.approx(original_species)
    assert sum(sim.thermal[k].energy_j for k in children)==pytest.approx(energy_before)
    restored=CoupledSimulator.from_dict(sim.to_dict())
    assert set(restored.thermal)==set(children)
    assert set(restored.world.mixture)==set(children)


def test_thermal_fracture_noop_does_not_orphan_parent():
    sim=make_sim()
    # No separation when fracture work cannot overcome the sample material.
    assert sim.fracture_thermal('beam',(0,0,0),(1,0,0),0.)==[]
    assert set(sim.thermal)=={'beam'}
    assert 'beam' in sim.world.mechanics.bodies
    assert sim._approved_thermal_split is None


def test_reactive_attached_node_refuses_topology_before_mutating():
    sim=make_sim(disconnected=True)
    sim.reactive_objects['beam']=object()  # ownership sentinel sufficient for guard
    before=sim.world.geometry['beam'].to_dict()
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim.split_disconnected_thermal('beam')
    assert sim.world.geometry['beam'].to_dict()==before
    assert sim._approved_thermal_split is None


def test_thermal_edges_refuse_split_without_explicit_rewire():
    sim=make_sim(disconnected=True)
    sim.thermal_edges.append(('beam','other',30.))
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim.split_disconnected_thermal('beam')
    assert 'beam' in sim.thermal
    assert sim._approved_thermal_split is None


def test_circuit_heat_mapping_blocks_unsafe_thermal_split():
    sim=make_sim(disconnected=True)
    sim.circuit_heat_map[0]='beam'
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim.split_disconnected_thermal('beam')
    assert 'beam' in sim.world.mechanics.bodies


def test_world_raw_fracture_still_fails_closed_if_coupled():
    sim=make_sim(disconnected=True)
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim.world.split_disconnected('beam')
    assert 'beam' in sim.thermal


def test_mismatched_thermal_mass_rejected_before_topology_change():
    sim=make_sim(disconnected=True)
    sim.thermal['beam'].mass*=.5
    with pytest.raises(RuntimeError,match='mass disagree'):
        sim.split_disconnected_thermal('beam')
    assert 'beam' in sim.world.mechanics.bodies
