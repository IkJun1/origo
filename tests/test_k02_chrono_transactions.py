"""K02: coordinator transactions keep the Chrono engine (progress checklist, criteria fixed before the run)."""
import json
import math

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.connections.coupling import CoupledSimulator
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.connections.transaction import TransactionFailure
from systema.units import G
from systema.w_world.world import World


def slope():
    w = World(3)
    w.mechanics.ground_z = 0.
    w.mechanics.ground_material = 'granite'
    theta = math.radians(15)
    w.mechanics.gravity[:] = [G*math.sin(theta), 0., -G*math.cos(theta)]
    w.add_body(Body('box', (64., 64., .05), material='granite'), VoxelSolid.block((.1,)*3, .1, 'granite'))
    w.use_native_mechanics('chrono')
    return CoupledSimulator(w)


def box(sim):
    return sim.world.mechanics.bodies['box']


def asleep(sim):
    return 'box' in sim.world._native_runtime.backend.sleeping


def test_transaction_chain_continues_the_engine_and_matches_direct_steps():
    direct, chained = slope(), slope()
    for _ in range(2000):
        direct.step(1e-3, mechanics_substeps=1)
        chained = chained.transactional_step(1e-3, mechanics_substeps=1)
    assert np.linalg.norm(box(direct).position - box(chained).position) <= 1e-9
    assert asleep(direct) and asleep(chained)


def test_failed_candidate_leaves_the_original_bitwise_and_steppable(monkeypatch):
    # Fixed after the first run: a NaN force is refused by the snapshot before any candidate exists,
    # so the engine failure is injected inside the candidate's Chrono step instead.
    sim = slope()
    for _ in range(10):
        sim.step(1e-3, mechanics_substeps=1)
    before = json.dumps(sim.to_dict(), sort_keys=True)
    backend = type(sim.world._native_runtime.backend)
    real_step = backend.step

    def fail(self, *args, **kwargs):
        real_step(self, *args, **kwargs)
        raise FloatingPointError('injected Chrono failure after the engine advanced')
    monkeypatch.setattr(backend, 'step', fail)
    with pytest.raises(TransactionFailure):
        sim.transactional_step(1e-3, mechanics_substeps=1)
    monkeypatch.setattr(backend, 'step', real_step)
    assert json.dumps(sim.to_dict(), sort_keys=True) == before
    sim.step(1e-3, mechanics_substeps=1)
    assert np.isfinite(box(sim).position).all()


def test_discarded_candidate_makes_the_original_rebuild_within_a_millimetre():
    sim, reference = slope(), slope()
    for _ in range(100):
        sim.step(1e-3, mechanics_substeps=1)
        reference.step(1e-3, mechanics_substeps=1)
    for _ in range(5):
        sim.transactional_step(1e-3, mechanics_substeps=1)     # thrown away
    rebuilds = sim.world._native_runtime.rebuild_count
    for _ in range(500):
        sim.step(1e-3, mechanics_substeps=1)
        reference.step(1e-3, mechanics_substeps=1)
    assert sim.world._native_runtime.rebuild_count > rebuilds
    assert np.linalg.norm(box(sim).position - box(reference).position) <= 1e-3
