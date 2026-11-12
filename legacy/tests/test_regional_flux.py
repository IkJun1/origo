import pytest
from systema.w_world.regional_flux import RegionalFluxLedger
from systema.w_world.world import World

def test_conservative_regional_water_and_carbon():
    q=RegionalFluxLedger()
    q.seed((1,1),'water_m3',40.)
    q.seed((1,1),'carbon_kg',10.)
    q.plan((1,1),(1,2),'water_m3',17.,2,'w1')
    q.plan((1,1),(1,2),'carbon_kg',4.,4,'c1')
    q.catch_up(3)
    assert q.balances[(1,1)]['water_m3']==pytest.approx(23.)
    assert q.balances[(1,2)]['water_m3']==pytest.approx(17.)
    assert q.total('water_m3')==pytest.approx(40.)
    assert q.total('carbon_kg')==pytest.approx(10.)
    q.catch_up(6)
    assert q.balances[(1,2)]['carbon_kg']==pytest.approx(4.)
    assert q.total('carbon_kg')==pytest.approx(10.)
    assert q.to_dict()==RegionalFluxLedger.from_dict(q.to_dict()).to_dict()

def test_transfer_rejects_overdraw_and_duplicates():
    q=RegionalFluxLedger();q.seed((1,1),'water_m3',10)
    q.plan((1,1),(1,2),'water_m3',15,0,'t0')
    with pytest.raises(ValueError,match='insufficient'):q.catch_up(1)
    assert q.total('water_m3')==10
    with pytest.raises(ValueError,match='duplicate'):q.plan((1,1),(1,3),'water_m3',1,0,'t0')

def test_transfer_not_observer_order_dependent():
    a=World(5);b=World(5)
    for w in (a,b):
        w.regional_flux.seed((1,1),'water_m3',40.)
        w.regional_flux.plan((1,1),(2,1),'water_m3',12.,2,'downstream')
        w.advance_calendar(100)
    a.get_region(1,1);a.get_region(2,1)
    b.get_region(2,1);b.get_region(1,1)
    assert a.regional_flux.to_dict()==b.regional_flux.to_dict()
    assert a.regional_flux.total('water_m3')==pytest.approx(40.)
    assert World.from_dict(a.to_dict()).regional_flux.to_dict()==a.regional_flux.to_dict()

def test_failed_batch_does_not_commit_any_partial_transfer():
    q=RegionalFluxLedger();q.seed((1,1),'water_m3',10.)
    q.plan((1,1),(1,2),'water_m3',5,0,'one')
    q.plan((1,1),(1,3),'water_m3',9,0,'two')
    saved=q.to_dict()
    with pytest.raises(ValueError):q.catch_up(1)
    assert q.to_dict()==saved
    assert q.total('water_m3')==10
