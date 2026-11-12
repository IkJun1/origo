#!/usr/bin/env python3
"""Run conditional external-engine smoke tests on a configured workstation."""
import json,sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from systema.k_mechanics.engines import backend_status,ChronoSpheres,NewtonSpheres
from systema.k_mechanics.mechanics import Body
from systema.vec import v3
status=backend_status();results={'installed':status,'smoke':{}}
for key,cls in [('chrono',ChronoSpheres),('newton',NewtonSpheres)]:
    if not status['project_chrono_available' if key=='chrono' else 'newton_available']:
        results['smoke'][key]={'status':'not_installed'}
        continue
    try:
        eng=cls([Body('ball',v3(0,0,2),radius=.2)])
        for _ in range(60):eng.step(1/120)
        z=float(eng.states()['ball']['position'][2])
        assert .2<z<2.0,f'implausible z={z}'
        results['smoke'][key]={'status':'passed','final_z_m':z}
    except Exception as e:
        results['smoke'][key]={'status':'failed','error':repr(e),'traceback':traceback.format_exc()}
print(json.dumps(results,indent=2))
Path('output').mkdir(exist_ok=True)
Path('output/backends.json').write_text(json.dumps(results,indent=2))
if any(v['status']=='failed' for v in results['smoke'].values()):sys.exit(1)
