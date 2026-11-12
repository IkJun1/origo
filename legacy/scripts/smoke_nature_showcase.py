#!/usr/bin/env python3
"""One physical ecosystem with multiple actual plants, animals and objects."""
import json
from systema.i_integration.demos.nature_showcase import create_nature_showcase
from systema.i_integration.observer_scene import observer_scene
from systema.connections.transaction import closed_budgets,check_closed_budgets
sim=create_nature_showcase(42)
before=closed_budgets(sim)
frame=observer_scene(sim)
assert len(frame['plants'])>=10 and len(frame['animals'])==2
assert any(b['id']=='fallen_log_west' and 'mesh' in b for b in frame['bodies'])
for _ in range(3):
    sim=sim.transactional_step(.02)
    check_closed_budgets(before,closed_budgets(sim))
frame=observer_scene(sim)
assert frame['time_s']>0
print(json.dumps({'physical_bodies':len(frame['bodies']),'plants':len(frame['plants']),
                  'animals':len(frame['animals']),'time_s':frame['time_s'],
                  'passed':True},indent=2))
