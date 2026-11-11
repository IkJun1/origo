import numpy as np
import pytest
from systema.connections.external_coupling import CouplingMesh,PreciceCoupler,CanteraClosedGas

class MockParticipant:
    def __init__(self,once_reject=False):
        self.once_reject=once_reject;self.sent=[];self.iterations=0;self.reject=False
        self.complete=False;self.wrote_checkpoint=False
    def set_mesh_vertices(self,name,coordinates):
        assert name=='interface';return np.arange(len(coordinates))
    def initialize(self):pass
    def is_coupling_ongoing(self):return not self.complete
    def get_max_time_step_size(self):return .1
    def requires_writing_checkpoint(self):
        return self.once_reject and self.iterations==0
    def read_data(self,m,k,ids,dt):return np.ones(len(ids))*2
    def write_data(self,m,k,ids,values):self.sent.append(np.asarray(values).copy())
    def advance(self,dt):
        self.iterations+=1
        self.reject=self.once_reject and self.iterations==1
        self.complete=not self.reject
    def requires_reading_checkpoint(self):return self.reject
    def finalize(self):self.complete=True

def test_precice_api_works_with_mock_no_native_engine():
    mock=MockParticipant()
    mesh=CouplingMesh('interface',np.array([[0.,0,0],[1,0,0]]))
    port=PreciceCoupler('A','config.xml',mesh,('in',),('out',),participant=mock)
    port.initialize()
    local={'time':0.}
    def advance(dt,read):
        local['time']+=dt
        return {'out':2*read['in']}
    result=port.step_window(.1,advance,lambda:dict(local),lambda snapshot:local.update(snapshot))
    assert result['accepted_seconds']==pytest.approx(.1)
    assert local['time']==pytest.approx(.1)
    assert np.array_equal(mock.sent[0],[4.,4.])
    port.close()

def test_precice_checkpoint_rejected_iteration_rewinds():
    mock=MockParticipant(once_reject=True)
    mesh=CouplingMesh('interface',np.array([[0.,0,0],[1.,0,0]]))
    port=PreciceCoupler('A','config.xml',mesh,('in',),('out',),participant=mock)
    port.initialize()
    local={'time':0.,'n':0}
    def advance(dt,read):
        local['time']+=dt;local['n']+=1
        return {'out':read['in']}
    ret=port.step_window(.1,advance,lambda:dict(local),lambda snap:local.update(snap))
    assert ret['iterations']==2
    assert local=={'time':.1,'n':1}

class FakeGas:
    species_names=['A','B']
    X=[.75,.25]
    T=600.;P=101325.
    def __init__(self,*args):self.TPX=None
class FakeReactor:
    mass=1.
    def __init__(self,gas,energy,volume):self.thermo=gas
class FakeNetwork:
    time=0.
    def __init__(self,reactors):pass
    def advance(self,t):self.time=t
class FakeCantera:
    Solution=FakeGas;IdealGasReactor=FakeReactor;ReactorNet=FakeNetwork

def test_cantera_adapter_contract_with_mock_module():
    adapter=CanteraClosedGas(ct_module=FakeCantera)
    result=adapter.advance(.3)
    assert result['time_s']==pytest.approx(.3)
    assert result['relative_mass_error']==0
    assert result['species_mole_fractions']=={'A':.75,'B':.25}

def test_external_mesh_rejects_invalid_geometry():
    with pytest.raises(ValueError):CouplingMesh('foo',np.ones((2,4)))
