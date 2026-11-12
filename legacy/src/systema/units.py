"""SI unit constants and numeric guards."""
from __future__ import annotations
import math
import numpy as np
G = 9.80665
R = 8.31446261815324
STEFAN_BOLTZMANN = 5.670374419e-8
COULOMB_CONSTANT = 8.9875517923e9
MU0 = 1.25663706212e-6
EPS = 1e-12

def nonnegative(x:float, name:str='value')->float:
    x=float(x)
    if not math.isfinite(x) or x < 0: raise ValueError(f'{name} must be finite and nonnegative')
    return x

def positive(x:float, name:str='value')->float:
    x=nonnegative(x,name)
    if x<=0:raise ValueError(f'{name} must be positive')
    return x


def _array3(a, name, positive=False):
    x=np.asarray(a,dtype=np.float64)
    if x.ndim!=3 or not np.all(np.isfinite(x)) or (positive and np.any(x<=0)):
        raise ValueError(f'invalid {name}: expected finite 3D array' + (' >0' if positive else ''))
    return x.copy()
