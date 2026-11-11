from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

def test_world_load_previous_version_without_new_fields():
    w=World(100)
    d=w.to_dict();d['version']=1;d.pop('regional_flux')
    restored=World.from_dict(d)
    assert restored.model_version==3
    assert restored.regional_flux.total('water_m3')==0

def test_coupling_load_previous_version_without_new_fields():
    sim=CoupledSimulator(World(4))
    d=sim.to_dict();d['version']=1;d['world']['version']=1
    for k in ['heat_fields','electro_fields','fluid_fields','heat_field_links','reactive_objects','gas_fields','gas_source_links']:
        d.pop(k)
    restored=CoupledSimulator.from_dict(d)
    assert not restored.heat_fields and not restored.fluid_fields
    assert restored.to_dict()['version']==11
