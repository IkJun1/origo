import numpy as np
import pytest
from systema.f_fluids.fluids import SurfaceWater
from systema.e_electromagnetism.electromagnetism import DCCircuit,electric_force,induced_emf,dipole_field

def test_water_mass_and_positivity():
    w=SurfaceWater.flat(8,8,.25)
    w.depth[3,3]=1.
    initial=w.volume_m3
    for _ in range(100):w.step(.01)
    assert w.depth.min()>=0
    assert w.volume_m3==pytest.approx(initial,rel=1e-9)
    assert w.depth[3,3]<1.

def test_water_rain_volume():
    w=SurfaceWater.flat(5,5,2.)
    w.rain(.001,10.)
    assert w.volume_m3==pytest.approx(1.)

def test_buoyancy_full_sphere():
    w=SurfaceWater.flat(2,2)
    b=w.sphere_buoyancy(.5,1.,3.)
    assert b==pytest.approx(1000*9.80665*4/3*np.pi*.5**3)

def test_dc_network_kcl():
    c=DCCircuit();c.fix_voltage('a',10);c.fix_voltage('g',0)
    c.add_resistor('a','mid',100);c.add_resistor('mid','g',100)
    voltage,current,joule=c.solve()
    assert voltage['mid']==pytest.approx(5.)
    assert sum(joule.values())==pytest.approx(.5)
    assert sum(current.values())==pytest.approx(.1)

def test_circuit_disconnected():
    c=DCCircuit();c.fix_voltage('ground',0)
    c.add_resistor('floatingA','floatingB',10)
    with pytest.raises(ValueError):c.solve()

def test_electromagnetism_basics():
    f=electric_force(1e-6,1e-6,(1,0,0))
    assert f[0]==pytest.approx(.0089875517923)
    assert induced_emf(10,.5,.1,.2)==pytest.approx(-20)
    assert np.isfinite(dipole_field((0,0,1),(0,0,1))).all()
