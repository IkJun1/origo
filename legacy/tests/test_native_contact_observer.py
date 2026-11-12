"""Native contact sampling: Python fake binding, NOT an actual Chrono test."""
from __future__ import annotations
import sys
import math
import numpy as np
import pytest
from systema.k_mechanics.native_contacts import NativeContactObservation,decode_contact,create_reporter
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from test_chrono_world_contract import fake_chrono, SystemStub, BodyStub, Vec


class ContactFrame:
    def GetAxisX(self):return Vec(0,0,1)


class BodyNamed(BodyStub):
    def SetName(self,name):self.name=name
    def GetName(self):return self.name


class ContactContainer:
    def __init__(self,system):self.system=system;self.calls=0;self.identify='good';self.bad_normal=False
    def GetNumContacts(self):return 1
    def ReportAllContacts(self,callback):
        self.calls+=1
        floor=self.system.parts[0];body=self.system.parts[1]
        if self.identify=='missing':
            body=BodyNamed();body.SetName('unknown')
        point=Vec(3,3,0);point2=Vec(3,3,.001)
        class Frame:
            def GetAxisX(self):return Vec(float('nan'),0,1) if self_outer.bad_normal else Vec(0,0,1)
        self_outer=self
        callback.OnReportContact(point,point2,Frame(),-.001,.01,Vec(4,1,0),Vec(0,0,0),floor,body)


class ContactSystem(SystemStub):
    def __init__(self):
        super().__init__();self.container=ContactContainer(self)
    def GetContactContainer(self):return self.container


def contact_chrono():
    api=fake_chrono()
    api.ChSystemSMC=ContactSystem
    api.ChBodyEasySphere=BodyNamed
    api.ChBodyEasyBox=BodyNamed
    api.ChBody=BodyNamed
    api.ReportContactCallback=type('ReportContactCallback',(object,),{})
    api.CastContactableToChBody=lambda b: b
    return api


def make_world(monkeypatch):
    monkeypatch.setitem(sys.modules,'pychrono',contact_chrono())
    world=World(mechanics='cpu');world.mechanics.gravity=np.zeros(3)
    world.add_body(Body('sphere',[3.,3.,.5],mass=1.,radius=.1))
    world.use_native_mechanics('chrono')
    return world


def test_pychrono_contact_reporter_snapshots_the_last_substep_unless_asked_for_all(monkeypatch):
    world=make_world(monkeypatch)
    world.step_mechanics(.02,substeps=2)
    (last,)=world.native_contact_observations()
    assert last.substep_index==1 and world._native_runtime.backend.contact_container.calls==1
    world._native_runtime.backend.report_every_substep=True     # impulse calibration only
    world.step_mechanics(.02,substeps=2)
    observed=world.native_contact_observations()
    assert len(observed)==2
    assert all(isinstance(v,NativeContactObservation) for v in observed)
    assert [v.substep_index for v in observed]==[0,1]
    assert all(v.substep_dt_s==pytest.approx(.01) for v in observed)
    assert all((v.body_a,v.body_b)==(None,'sphere') for v in observed)
    assert all(v.normal_a_to_b==(0.,0.,1.) for v in observed)
    assert all(v.reaction_local==(4.,1.,0.) for v in observed)
    assert all(v.has_calibrated_impulse is False for v in observed)
    assert all(v.to_dict()['has_calibrated_impulse'] is False for v in observed)
    assert world.mechanics.last_contacts==[]  # never re-label reaction forces as CPU impulse
    assert world._native_runtime.backend.contact_container.calls==3


def test_native_contact_observation_transient_and_snapshot_restores_the_default_engine(monkeypatch):
    world=make_world(monkeypatch)
    world.step_mechanics(.01)
    saved=world.to_dict()
    assert 'contact_observations' not in str(saved) and saved['mechanics_engine']=='chrono'
    restored=World.from_dict(saved)
    assert restored.native_contact_observations()==()
    assert restored.mechanics_backend=='chrono'      # the recorded default engine, rebuilt from World state


def test_coupled_native_observe_only_runs_without_wear_or_sound(monkeypatch):
    world=make_world(monkeypatch)
    sim=CoupledSimulator(world)
    with pytest.raises(RuntimeError,match='calibrated per-contact impulse'):
        sim.step(.01)
    assert sim.diagnostics.steps==0 and world.time==0
    sim.step(.02,mechanics_substeps=2,native_contact_mode='observe_only')
    assert sim.diagnostics.mechanics_contacts==1     # end-of-call snapshot
    assert sim.diagnostics.steps==1
    assert world.time==pytest.approx(.02)
    assert sim.diagnostics.eroded_mass_kg==0
    assert not world.acoustics.events
    assert len(world.native_contact_observations())==1


def test_native_observe_only_requires_actual_contact_reporting_before_fields(monkeypatch):
    api=fake_chrono();monkeypatch.setitem(sys.modules,'pychrono',api)
    world=World(mechanics='cpu');world.add_body(Body('sphere',[3.,3.,.5]))
    world.use_native_mechanics('chrono')
    sim=CoupledSimulator(world)
    with pytest.raises(RuntimeError,match='observer is unavailable'):
        sim.step(.01,native_contact_mode='observe_only')
    assert world.time==0 and sim.diagnostics.steps==0


def test_unmapped_contact_refuses_partial_native_world_commit(monkeypatch):
    world=make_world(monkeypatch)
    world._native_runtime.backend.contact_container.identify='missing'
    original=world.mechanics.bodies['sphere'].position.copy()
    with pytest.raises(RuntimeError,match='unknown Chrono contact body'):
        world.step_mechanics(.01)
    assert np.array_equal(world.mechanics.bodies['sphere'].position,original)
    assert world._native_runtime.backend is None
    assert world.native_contact_observations()==()


def test_nonfinite_contact_refuses_native_world_commit(monkeypatch):
    world=make_world(monkeypatch)
    world._native_runtime.backend.contact_container.bad_normal=True
    with pytest.raises(ValueError,match='nonfinite Chrono contact vector'):
        world.step_mechanics(.01)
    assert world._native_runtime.backend is None


def test_python_callback_accepts_newer_tenth_constraint_offset(monkeypatch):
    world=make_world(monkeypatch)
    cb=world._native_runtime.backend._contact_body_id
    vals=(Vec(0,0,0),Vec(0,0,0),ContactFrame(),-.1,.1,
          Vec(1,0,0),Vec(0,0,0),world._native_runtime.backend.ground,
          world._native_runtime.backend.map['sphere'],123)
    sample=decode_contact(vals,cb,.01,0)
    assert sample.body_a is None and sample.body_b=='sphere'
    assert sample.reaction_local[0]==1 and sample.separation_m==-.1


def test_duplicate_or_unsupported_native_contact_data_rejected(monkeypatch):
    world=make_world(monkeypatch)
    world._native_runtime.backend.max_observations_per_step=1
    world._native_runtime.backend.report_every_substep=True
    with pytest.raises(RuntimeError,match='exceeds configured limit'):
        world.step_mechanics(.02,substeps=2)
    assert world._native_runtime.backend is None
    world=make_world(monkeypatch)
    world._native_runtime.backend.contact_container.GetNumContacts=lambda: 3
    world._native_runtime.backend.contact_container.ReportAllContacts=lambda cb: None
    with pytest.raises(RuntimeError,match='callback returned none'):
        world.step_mechanics(.01)
    assert world._native_runtime.backend is None


def test_invalid_native_mode_is_rejected_before_mutation(monkeypatch):
    world=make_world(monkeypatch);sim=CoupledSimulator(world)
    with pytest.raises(ValueError,match='native_contact_mode'):
        sim.step(.01,native_contact_mode='fake_impact')
    assert world.time==0


def test_coupled_advance_propagates_observe_only_mode(monkeypatch):
    world=make_world(monkeypatch);sim=CoupledSimulator(world)
    sim.advance(.04,dt=.02,native_contact_mode='observe_only')
    assert sim.diagnostics.steps==2
    assert sim.diagnostics.mechanics_contacts==2
    assert world.time==pytest.approx(.04)


def test_swig_reporter_saves_collector_failure_without_throwing_into_cpp():
    api=contact_chrono()
    def broken(*_):
        raise LookupError('collector rejection')
    reporter=create_reporter(api,broken)
    # The SWIG bridge must see False, not an escaping Python exception.
    assert reporter.OnReportContact('sample') is False
    assert isinstance(reporter.callback_error,LookupError)
    assert str(reporter.callback_error)=='collector rejection'
    assert reporter.OnReportContact('another sample') is False


def test_reporter_rethrows_original_failure_after_cpp_callback(monkeypatch):
    world=make_world(monkeypatch)
    container=world._native_runtime.backend.contact_container
    container.bad_normal=True
    original=container.ReportAllContacts
    def assert_safe_bridge(reporter):
        original(reporter)  # must return normally, even on malformed contact
        assert isinstance(reporter.callback_error,ValueError)
    container.ReportAllContacts=assert_safe_bridge
    with pytest.raises(ValueError,match='nonfinite Chrono contact vector'):
        world.step_mechanics(.01)
    assert world._native_runtime.backend is None
    assert world.native_contact_observations()==()


def test_pychrono_cast_to_chbody_supports_proxy_contactables(monkeypatch):
    world=make_world(monkeypatch)
    backend=world._native_runtime.backend
    backend.c.CastContactableToChBody=None  # newer API uses CastToChBody
    backend.c.CastToChBody=lambda obj: obj.actual
    class ContactableProxy:
        def __init__(self,actual):self.actual=actual
    assert backend._contact_body_id(ContactableProxy(backend.ground)) is None
    assert backend._contact_body_id(ContactableProxy(backend.map['sphere']))=='sphere'
