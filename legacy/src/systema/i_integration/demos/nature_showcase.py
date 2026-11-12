"""Natural-world exhibit with many *registered* living and inanimate owners.

This extends but does not modify the small numerical living-prototype.
Leaves and animal detailed shapes remain viewer-only approximations.
"""
from systema.i_integration.prototype import create_living_prototype
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid

PLANTS=(
    ('oak_north','tree',(2,9),1.10),
    ('oak_east','tree',(9,9),1.25),
    ('oak_west','tree',(1,6),1.30),
    ('shrub_south','shrub',(3,1),.45),
    ('shrub_middle','shrub',(7,7),.45),
    ('shrub_east','shrub',(10,4),.45),
    ('meadow_grass','grass',(6,6),.18),
    ('grass_east','grass',(9,3),.20),
    ('grass_north','grass',(5,10),.22),
    ('wild_grain','grain',(4,7),.25),
)

def create_nature_showcase(seed=42):
    sim=create_living_prototype(seed)
    w=sim.world
    for name,species,cell,carbon in PLANTS:
        sim.add_local_plant(name,species,cell,carbon)
        sim.bind_plant_collider(name,pitch_m=.15 if species=='tree' else .12)
    sim.register_physical_animal('deer_2',species='deer',
                                 position=(69.,66.),stored_energy_j=7e5)
    sim.set_physical_animal_goal('deer_2',(65.5,65.5))
    sim.register_grazing_link('deer_2','meadow_grass',
                              carbon_rate_kg_s=.0006,reach_m=2.5)
    for ident,x,y,radius in (
        ('ridge_rock',60.3,62.5,.32),
        ('river_rock',67.5,60.3,.27),
        ('field_rock',68.4,68.3,.30),
    ):
        z=w.terrain.height(x,y)+radius
        w.add_body(Body(ident,(x,y,z),radius=radius,
                        material='granite',mass=8.,static=True))
    for ident,x,y in (
        ('fallen_log_west',62.5,67.5),
        ('fallen_log_east',68.1,62.4),
    ):
        z=w.terrain.height(x,y)+.12
        w.add_body(Body(ident,(x,y,z),material='wood',static=True),
                   VoxelSolid.block((.85,.24,.20),.08,'wood'))
    return sim
