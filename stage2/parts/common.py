import json, os, sys, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'parts')


def save(name, rows, **meta):
    with open(os.path.join(OUT, name + '.json'), 'w') as f:
        json.dump(dict(meta=meta, rows=rows), f, indent=1, default=float)
    for r in rows:
        print(json.dumps(r, default=float))
