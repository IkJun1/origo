import json, os, sys, time
import numpy as np, mujoco
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'mujoco')


def save(name, rows, **meta):
    meta.update(engine='mujoco', version=mujoco.__version__, threads=1)
    with open(os.path.join(OUT, name + '.json'), 'w') as f:
        json.dump(dict(meta=meta, rows=rows), f, indent=1, default=float)
    for r in rows:
        print(json.dumps(r, default=float))


def load(xml):
    m = mujoco.MjModel.from_xml_string(xml)
    return m, mujoco.MjData(m)


# 접촉 설정 변형: dt -> (option 속성, geom 기본 속성). stiff = MuJoCo가 허용하는 가장 뻣뻣한 접촉(시간 상수 2*dt)
VARIANTS = {
    'default': lambda dt: ('', ''),
    'elliptic10': lambda dt: ('cone="elliptic" impratio="10"', ''),
    'noslip': lambda dt: ('noslip_iterations="5"', ''),
    'stiff': lambda dt: ('', f'solref="{2*dt} 1"'),
    'stiff_ell100': lambda dt: ('cone="elliptic" impratio="100"', f'solref="{2*dt} 1"'),
    'stiff_ell10_noslip': lambda dt: ('cone="elliptic" impratio="10" noslip_iterations="5"', f'solref="{2*dt} 1"'),
    'stiff_solimp': lambda dt: ('cone="elliptic" impratio="10"', f'solref="{2*dt} 1" solimp="0.99 0.999 0.001"'),
}
