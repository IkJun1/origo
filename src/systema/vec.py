"""Coordinate system: SI units, right-handed, Z up."""
from __future__ import annotations
import numpy as np

def v3(x=0., y=0., z=0.): return np.array([x,y,z],dtype=np.float64)

def normalized(v):
    v=np.asarray(v,dtype=float); s=np.linalg.norm(v)
    return v / s if s>1e-12 else np.zeros_like(v)

def serial(v):return [float(x) for x in v]
