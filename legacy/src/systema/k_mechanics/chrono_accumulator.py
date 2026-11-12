"""ctypes loader for the C++ Chrono helpers (`chrono_accumulator.cpp`): contact accumulator, mesh fill.

The library is compiled once against the active environment's Chrono headers and cached by a
hash of the source, compiler and Chrono version. Without a C++17 compiler or Chrono headers it
raises MissingBackend; nothing falls back to a Python per-contact loop.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from systema.k_mechanics.engines import MissingBackend

SOURCE = Path(__file__).with_name('chrono_accumulator.cpp')
_LIB = None


def _compiler():
    cxx = os.environ.get('CXX') or shutil.which('c++') or shutil.which('g++')
    if not cxx:
        raise MissingBackend('Chrono contact records need a C++17 compiler (conda install cxx-compiler)')
    return cxx


def _build():
    prefix = Path(sys.prefix)
    version = prefix/'include'/'chrono'/'ChVersion.h'
    if not version.exists():
        raise MissingBackend(f'Chrono headers not found under {prefix}/include')
    cxx = _compiler()
    key = hashlib.sha256(SOURCE.read_bytes() + version.read_bytes() + cxx.encode()).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME', Path.home()/'.cache'))/'systema'
    target = cache/f'chrono_accumulator_{key}.so'
    if target.exists():
        return target
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        out = Path(tmp)/target.name
        command = [cxx, '-std=c++17', '-O2', '-fPIC', '-shared', f'-I{prefix}/include',
                   f'-I{prefix}/include/eigen3', str(SOURCE), f'-L{prefix}/lib', '-lChrono_core',
                   f'-Wl,-rpath,{prefix}/lib', '-o', str(out)]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            raise MissingBackend('building the Chrono contact accumulator failed:\n' + done.stderr[-2000:])
        os.replace(out, target)  # atomic, so a concurrent build never loads a partial file
    return target


def library():
    global _LIB
    if _LIB is None:
        lib = ctypes.CDLL(str(_build()))
        lib.acc_new.restype = ctypes.c_void_p
        lib.acc_free.argtypes = lib.acc_clear.argtypes = lib.acc_size.argtypes = [ctypes.c_void_p]
        lib.acc_report.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_double, ctypes.c_int]
        lib.acc_values.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.acc_name.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        lib.acc_name.restype = ctypes.c_char_p
        lib.acc_slept_count.argtypes = [ctypes.c_void_p]
        lib.acc_slept_name.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.acc_slept_name.restype = ctypes.c_char_p
        lib.mesh_fill.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        _LIB = lib
    return _LIB


def fill_mesh(mesh, vertices, triangles):
    """Load (n,3) float vertices and (m,3) int triangles into a pychrono ChTriangleMeshConnected."""
    v = np.ascontiguousarray(vertices, dtype=np.float64)
    f = np.ascontiguousarray(triangles, dtype=np.int32)
    if v.ndim != 2 or v.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3 or len(f) and (f.min() < 0 or f.max() >= len(v)):
        raise ValueError('mesh needs (n,3) vertices and (m,3) in-range triangle indices')
    if library().mesh_fill(int(mesh.this), v.ctypes.data, len(v), f.ctypes.data, len(f)) != len(f):
        raise RuntimeError('filling the Chrono triangle mesh failed')
    return mesh


class ContactAccumulator:
    """One accumulator per Chrono system; `report` once per substep, `fetch` once per call."""
    WIDTH = 29

    def __init__(self, system):
        self.lib = library()
        if self.lib.acc_width() != self.WIDTH:
            raise MissingBackend('Chrono contact accumulator layout mismatch; rebuild')
        self.handle = self.lib.acc_new()
        self.system = system                  # keeps the SWIG holder alive while we hold its address
        self.holder = int(system.this)

    def clear(self):
        self.lib.acc_clear(self.handle)

    def report(self, h, substep):
        if self.lib.acc_report(self.handle, self.holder, h, substep) < 0:
            raise RuntimeError('Chrono contact accumulator failed')

    def fetch(self):
        """[(name_a, name_b, values[29])] with Chrono physics-item names ('' = none)."""
        n = self.lib.acc_size(self.handle)
        values = np.zeros((n, self.WIDTH))
        if n:
            self.lib.acc_values(self.handle, values.ctypes.data)
        return [(self.lib.acc_name(self.handle, k, 0).decode(), self.lib.acc_name(self.handle, k, 1).decode(),
                 values[k]) for k in range(n)]

    def slept(self):
        """Names of bodies that slept at any substep of the call."""
        return frozenset(self.lib.acc_slept_name(self.handle, k).decode()
                         for k in range(self.lib.acc_slept_count(self.handle)))

    def __del__(self):
        handle = getattr(self, 'handle', None)
        if handle:
            self.lib.acc_free(handle)
            self.handle = None
