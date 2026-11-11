import pytest
import numpy as np
from systema.t_thermal.thermal import ThermalNode,conduct,PhaseWater,convection
from systema.c_chemistry.chemistry import Mixture,Reaction,Reactor,REACTIONS

def test_heat_conservation():
    a=ThermalNode('a',2.,3000.,800.)
    b=ThermalNode('b',3.,1000.,290.)
    before=a.energy_j+b.energy_j
    conduct(a,b,1000.,1000.)
    assert a.energy_j+b.energy_j==pytest.approx(before,rel=1e-12)
    assert a.temp_k==pytest.approx(b.temp_k,abs=1e-4)

def test_water_phase_plateau():
    w=PhaseWater(1.,-21000.)
    assert w.temp_k==pytest.approx(263.15)
    w.add_energy(21000+100000)
    assert w.temp_k==pytest.approx(273.15)
    assert 0<w.ice_fraction<1
    w.add_energy(234000+41860)
    assert w.temp_k==pytest.approx(283.15)

def test_reactions_balanced():
    assert len(REACTIONS)>=4
    with pytest.raises(ValueError):Reaction('bad',{'CH4':1,'O2':1},{'CO2':1},500,.1)

def test_mixture_mass_and_elements_conserved():
    m=Mixture({'C':1.,'O2':1.})
    before_mass=m.mass_kg;before_elem=m.elemental_moles()
    events=Reactor().step(m,800.,1000.)
    assert events and m.moles['CO2']>.99
    assert m.mass_kg==pytest.approx(before_mass,rel=1e-4)
    for k,n in before_elem.items():assert m.elemental_moles()[k]==pytest.approx(n)

def test_copper_reduction():
    m=Mixture({'CuO':2.,'C':1.})
    Reactor().step(m,1200.,1000.)
    assert m.moles['Cu']>1.9
    assert m.moles['CO2']>.95

def test_no_chemical_reaction_cold():
    m=Mixture({'CH4':1.,'O2':2.})
    assert Reactor().step(m,290.,100.)==[]
