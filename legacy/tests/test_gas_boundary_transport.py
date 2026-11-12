"""Gas species exchange uses actual region fields: per-species/atom closure."""
import math
import random

import numpy as np
import pytest

from systema.c_chemistry.chemistry import SPECIES
from systema.w_world.gas_boundary_transport import exchange_gas_region_boundaries as exchange
from systema.f_fluids.gas_transport import GasSpeciesField3D


def gas(species=None, *, diffusion=.1, shape=(2,2,2), dx=1.):
    concentrations={name:np.full(shape,value,dtype=float)
                    for name,value in (species or {}).items()}
    return GasSpeciesField3D(shape,dx,diffusion,concentrations)


def inventories(fields):
    names=sorted(set().union(*(f.concentrations for f in fields.values())))
    return {name:sum(f.total_moles(name) for f in fields.values()) for name in names}


def elemental(fields):
    atoms={}
    for name,mol in inventories(fields).items():
        for element,count in SPECIES[name][0].items():
            atoms[element]=atoms.get(element,0.)+count*mol
    return atoms


def test_actual_o2_face_exchange_conserves_moles_and_atoms():
    a,b=gas({'O2':1.}),gas({'O2':0.})
    before=elemental({(0,0):a,(1,0):b})
    report=exchange({(0,0):a,(1,0):b},duration_s=.5)
    assert report['active_faces']==4
    assert report['transported_moles']['O2']==pytest.approx(.2)
    assert np.allclose(a.concentrations['O2'][-1],.95)
    assert np.allclose(b.concentrations['O2'][0],.05)
    assert np.allclose(a.concentrations['O2'][0],1.)
    assert np.allclose(b.concentrations['O2'][-1],0.)
    assert report['moles_after']==report['moles_before']
    assert elemental({(0,0):a,(1,0):b})==before


def test_missing_species_is_zero_owner_until_actual_transfer():
    a=gas({'CO2':.3})
    b=gas({'O2':.2})
    exchange({(0,0):a,(1,0):b},duration_s=.1)
    assert 'CO2' in b.concentrations
    assert 'O2' in a.concentrations
    assert a.total_moles('O2')>0.
    assert b.total_moles('CO2')>0.
    assert inventories({(0,0):a,(1,0):b})==pytest.approx(
        {'CO2':.3*8.,'O2':.2*8.})


def test_zero_time_does_not_register_missing_species_or_mutate_fields():
    a,b=gas({'CO2':.3}),gas({'O2':.2})
    before=a.to_dict(),b.to_dict()
    result=exchange({(0,0):a,(1,0):b},duration_s=0.)
    assert result['transported_moles']=={'CO2':0.,'O2':0.}
    assert (a.to_dict(),b.to_dict())==before


def test_harmonic_region_diffusivity_and_zero_diffusivity_closed():
    a,b=gas({'O2':1.},diffusion=.1),gas({'O2':0.},diffusion=.3)
    result=exchange({(0,0):a,(0,1):b},duration_s=.2)
    assert result['transported_moles']['O2']==pytest.approx(.15*.2*4)
    c,d=gas({'O2':1.},diffusion=0.),gas({'O2':0.},diffusion=.3)
    before=c.to_dict(),d.to_dict()
    exchange({(0,0):c,(0,1):d},duration_s=.2)
    assert (c.to_dict(),d.to_dict())==before


def test_three_region_simultaneous_flow_visit_order_independent():
    keys=((1,1),(0,1),(2,1))
    def one(order):
        fields={k:gas({'O2':1. if k==(1,1) else 0.},diffusion=.2)
                for k in order}
        rep=exchange(fields,duration_s=.1)
        return {k:f.to_dict() for k,f in sorted(fields.items())},rep
    assert one(keys)==one(keys[::-1])


def test_nonadjacent_regions_no_transport_or_implicit_species():
    a,b=gas({'CO2':.2}),gas({'O2':.3})
    first=a.to_dict(),b.to_dict()
    report=exchange({(0,0):a,(2,2):b},duration_s=10.)
    assert report['active_faces']==0
    assert (a.to_dict(),b.to_dict())==first


def test_cfl_excess_rolls_back_all_species_before_mutation():
    a,b,c=gas({'O2':1.},diffusion=.5),gas({'O2':0.},diffusion=.5),gas({'O2':0.},diffusion=.5)
    fields={(1,1):a,(0,1):b,(2,1):c}
    original={k:v.to_dict() for k,v in fields.items()}
    with pytest.raises(ValueError,match='CFL'):
        exchange(fields,duration_s=2.)
    assert {k:v.to_dict() for k,v in fields.items()}==original


@pytest.mark.parametrize('duration',[math.nan,math.inf,-1.,True,'invalid'])
def test_invalid_duration_is_atomic(duration):
    a,b=gas({'O2':1.}),gas({'O2':0.})
    original=a.to_dict(),b.to_dict()
    with pytest.raises(ValueError):
        exchange({(0,0):a,(1,0):b},duration_s=duration)
    assert (a.to_dict(),b.to_dict())==original


def test_mismatched_shape_dx_aliased_owners_rejected():
    a=gas({'O2':.2})
    b=gas({'O2':0.},shape=(3,2,2))
    with pytest.raises(ValueError,match='shape'):
        exchange({(0,0):a,(1,0):b},duration_s=.1)
    b=gas({'O2':0.},dx=2.)
    with pytest.raises(ValueError,match='pitch'):
        exchange({(0,0):a,(1,0):b},duration_s=.1)
    with pytest.raises(ValueError,match='duplicate'):
        exchange({(0,0):a,(1,0):a},duration_s=.1)


def test_species_checkpoint_and_120_passive_steps_are_conservative():
    rng=random.Random(92)
    fields={(i,j):gas({'O2':rng.random()*.2,
                       'CO2':rng.random()*.07},diffusion=.12)
            for i in range(3) for j in range(3)}
    baseline=inventories(fields)
    baseline_elements=elemental(fields)
    initial={k:GasSpeciesField3D.from_dict(f.to_dict()) for k,f in fields.items()}
    assert exchange(fields,duration_s=.1)==exchange(initial,duration_s=.1)
    assert all(fields[k].to_dict()==initial[k].to_dict() for k in fields)
    for _ in range(120):
        exchange(fields,duration_s=.1)
        assert inventories(fields)==pytest.approx(baseline,rel=2e-12)
        assert elemental(fields)==pytest.approx(baseline_elements,rel=2e-12)
        assert all(np.isfinite(array).all() and (array>=0).all()
                   for field in fields.values() for array in field.concentrations.values())
