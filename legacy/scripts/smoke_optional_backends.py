#!/usr/bin/env python3
"""Run ONLY on a machine where optional engines are installed; nonzero on absence."""
import argparse,json
from systema.k_mechanics.mechanics import Body
from systema.vec import v3
from systema.k_mechanics.engines import ChronoSpheres,NewtonSpheres
from systema.connections.external_coupling import CanteraClosedGas

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--backend',choices=['chrono','newton','cantera'],required=True)
    a=ap.parse_args()
    if a.backend=='cantera':
        obj=CanteraClosedGas();r=obj.advance(.00001)
        assert r['relative_mass_error']<1e-8
    else:
        klass={'chrono':ChronoSpheres,'newton':NewtonSpheres}[a.backend]
        b=Body('test_ball',position=v3(1,1,3),velocity=v3(0,0,0),radius=.15,mass=1.)
        eng=klass([b]);eng.step(1/60)
        r={k:dict(position=v['position'].tolist(),velocity=v['velocity'].tolist()) for k,v in eng.states().items()}
        assert 'test_ball' in r
        assert 0<r['test_ball']['position'][2]<3
        if a.backend=='chrono':
            for _ in range(119):eng.step(1/60)
            # A resting body falls asleep (SMC static-friction stand-in) and then reports no contacts.
            assert eng.system.GetNumContacts()>0 or eng.map['test_ball'].IsSleeping()
            assert abs(eng.states()['test_ball']['position'][2]-b.radius)<.01
    print(json.dumps(dict(backend=a.backend,ok=True,result=r),indent=2))
if __name__=='__main__':main()
