"""Copy-on-write CPU step validation for multi-domain simulations.

Caller keeps its original simulator unchanged on success *and* failure.
Adopting the returned candidate is the explicit commit operation.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


class TransactionFailure(RuntimeError):
    def __init__(self, cause, trace=(), replay_snapshot=None):
        self.original_error=cause
        self.stage=getattr(cause,'stage',None)
        self.trace=tuple(trace)
        self.replay_snapshot=replay_snapshot
        super().__init__(f'candidate simulation rejected'
                         + (f' at {self.stage}' if self.stage else '')
                         + f': {type(cause).__name__}: {cause}')


def closed_budgets(sim):
    """Only compare inventories belonging to an explicitly closed model."""
    budgets={}
    if sim.water is not None and sim.soil_water is not None:
        snow=(sim.world.terrain.snowpack if sim.world.terrain is not None else None)
        budgets['water_m3']=sim.soil_water.total_water_m3(sim.water,snowpack=snow)
    if sim.local_plants is not None:
        budgets['carbon_kg']=sim.local_plants.total_carbon_kg
    if sim.world.terrain is not None and sim.world.terrain.sediment_layer is not None:
        budgets['sediment_kg']=sim.world.terrain.sediment_layer.total_mass_kg
    for name,value in budgets.items():
        if not math.isfinite(value) or value<0:
            raise FloatingPointError(f'invalid closed {name} budget')
    return budgets


def check_closed_budgets(before, after, *, rel_tolerance=1e-9):
    if before.keys()!=after.keys():
        raise ValueError('candidate altered closed owner inventory schema')
    for name, initial in before.items():
        new=after[name]
        if not math.isclose(initial,new,rel_tol=rel_tolerance,abs_tol=1e-10):
            raise ArithmeticError(f'closed {name} balance violated: '
                                  f'before={initial}, after={new}')
