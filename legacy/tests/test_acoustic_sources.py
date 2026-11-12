"""World emission -> finite-domain acoustic pressure source exactly once."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.a_acoustics.acoustic_wave import AcousticWaveField3D


def make():
    w=World(22)
    sim=CoupledSimulator(w)
    f=sim.register_acoustic_wavefield('air',AcousticWaveField3D.still((8,8,8),1.))
    link=sim.link_world_audio_to_wavefield('air',(60.,60.,0.),gain_pa_per_pa_m=.8)
    return sim,f,link


def test_world_emit_wave_pulse_once_with_dimensional_energy_ledger():
    sim,f,link=make()
    sim.world.emit((63.2,64.7,2.5),300.,2.,.1)
    assert len(sim.world.acoustics.events)==1
    sim.step(.0001)
    assert link.deposited_events==1 and link.event_cursor==1
    assert sim.diagnostics.acoustic_wave_source_events==1
    assert link.source_energy_j>0
    energy1=link.source_energy_j
    sim.step(.0001)
    assert link.deposited_events==1 and link.source_energy_j==energy1


def test_outside_source_consumed_but_not_injected():
    sim,f,link=make()
    sim.world.emit((20.,20.,2.),400.,3.,.1)
    sim.step(.0001)
    assert link.event_cursor==1 and link.deposited_events==0
    assert f.energy_j==pytest.approx(0.)


def test_snapshot_and_cloned_candidate_preserve_exactly_once():
    sim,f,link=make()
    sim.world.emit((62.,62.,3.),500.,1.,.1)
    sim.step(.0002)
    snap=sim.to_dict()
    from_copy=CoupledSimulator.from_dict(snap)
    assert from_copy.to_dict()==snap
    candidate=sim.transactional_step(.0001)
    assert sim.to_dict()==snap
    assert candidate.acoustic_source_links['air'].deposited_events==1
    assert candidate.acoustic_source_links['air'].event_cursor==1
    assert candidate.acoustic_wavefields['air'].energy_j>0


def test_second_event_only_once_after_restore():
    sim,f,link=make()
    sim.world.emit((63.,63.,2.),300.,1.,.1)
    sim.step(.0001)
    restored=CoupledSimulator.from_dict(sim.to_dict())
    restored.world.emit((63.,63.,2.),300.,1.,.1)
    restored.step(.0001)
    assert restored.acoustic_source_links['air'].deposited_events==2
    restored.step(.0001)
    assert restored.acoustic_source_links['air'].deposited_events==2


def test_duplicate_and_invalid_links_are_rejected_without_mutation():
    sim,f,link=make()
    before=sim.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        sim.link_world_audio_to_wavefield('air',(0.,0.,0.))
    with pytest.raises(ValueError,match='unknown'):
        sim.link_world_audio_to_wavefield('missing',(0.,0.,0.))
    assert before==sim.to_dict()
    damaged=sim.to_dict()
    damaged['acoustic_source_links']['air']['event_cursor']=10
    with pytest.raises(ValueError,match='invalid'):
        CoupledSimulator.from_dict(damaged)


def test_pruned_event_history_rejected_instead_of_double_counting():
    sim,f,link=make()
    sim.world.emit((62.,63.,2.),100.,.4,.01)
    sim.step(.0001)
    sim.world.acoustics.events.clear()
    with pytest.raises(RuntimeError,match='pruned'):
        sim.step(.0001)
