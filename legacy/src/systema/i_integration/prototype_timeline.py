"""Tamper-evident, deterministic, observer-only action journal.

Every command first mutates an ISOLATED candidate. The externally owned
World is replaced only after finite closed budgets and stage checks pass.
This is an application-level reproducibility layer, not an OS sandbox
or a journal of real-world effects outside World.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import numpy as np

from systema.connections.coupling import CoupledSimulator
from systema.i_integration.prototype import create_living_prototype
from systema.connections.transaction import closed_budgets,check_closed_budgets
from systema.connections.stage_diagnostics import capture_stage_metrics


def fingerprint(snapshot):
    raw=json.dumps(snapshot,sort_keys=True,separators=(',',':'),
                   ensure_ascii=False,allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


class PrototypeTimeline:
    def __init__(self,sim=None,*,max_actions=128):
        if type(max_actions) is not int or not 1<=max_actions<=10000:
            raise ValueError('timeline action budget is invalid')
        self.sim=create_living_prototype() if sim is None else sim
        native=self.sim.world._native_runtime
        if native is not None and not getattr(native,'_default_chrono',False):
            raise RuntimeError('timeline supports CPU and default Chrono state only')
        self.initial=copy.deepcopy(self.sim.to_dict())
        self.initial_hash=fingerprint(self.initial)
        self.history=[]
        self.max_actions=max_actions
        self.last_failure=None
        # Candidates continue the live Chrono engine (sleep state, contact history; rebuilding it per
        # action cost hundreds of ms). A replay starts from a fresh engine, so the first action and
        # any action after a failure (which may have advanced the engine) rebuild it, and the receipt
        # says so; replay rebuilds at exactly those receipts.
        self._engine_dirty=True

    def _perform(self,sim,action,payload):
        if not isinstance(payload,dict):
            raise ValueError('timeline command must be a JSON object')
        allowed={
            'step':{'seconds'},
            'goal':{'animal_id','target_xy'},
            'force':{'id','force'},
            'local-force':{'id','force_n_local'},
            'grip':{'actor_id','command'},
            'engrave':{'id','energy_j','tool'},
            'sound':{'frequency'},
            'drive':{'move','seconds','jump'},
            'interact':{'target_id','direction'}}
        if action not in allowed or not set(payload).issubset(allowed[action]):
            raise ValueError('unknown action or extra command fields')
        required={
            'step':{'seconds'},'goal':{'animal_id','target_xy'},
            'force':{'id','force'},
            'local-force':{'id','force_n_local'},
            'grip':{'actor_id','command'},
            'engrave':{'id','energy_j'},
            'sound':set(),
            'drive':{'move','seconds','jump'},
            'interact':{'target_id','direction'}}
        if not required[action].issubset(payload):
            raise ValueError('missing mandatory action fields')
        w=sim.world
        if action=='step':
            dt=float(payload['seconds'])
            if not math.isfinite(dt) or not 1e-5<=dt<=2.:
                raise ValueError('step duration outside safe bounds')
            # Every substep is auditable and closed budgets are checked.
            return sim.transactional_advance(dt,dt=min(.02,dt),
                                             max_steps=100,trace_entries=96)
        if action=='drive':
            from systema.i_integration.explorer import drive_explorer
            return drive_explorer(sim,payload)
        if action=='interact':
            from systema.i_integration.explorer import push_nearby
            return push_nearby(sim,payload)
        if action=='goal':
            sim.set_physical_animal_goal(payload['animal_id'],payload['target_xy'])
        elif action=='force':
            body=w.mechanics.bodies[payload['id']]
            if body.static:
                raise ValueError('cannot force a static body')
            force=np.asarray(payload['force'],dtype=float)
            if (force.shape!=(3,) or not np.isfinite(force).all() or
                np.linalg.norm(force)>50000.):
                raise ValueError('force exceeds allowed finite range')
            body.force+=force
        elif action=='local-force':
            from systema.i_integration.interfaces import BodyPort
            force=np.asarray(payload['force_n_local'],dtype=float)
            if (force.shape!=(3,) or not np.isfinite(force).all()
                or np.linalg.norm(force)>5000.):
                raise ValueError('invalid finite local body force')
            BodyPort(w,payload['id']).apply_local_force(force)
        elif action=='grip':
            from systema.i_integration.interfaces import BodyPort
            BodyPort(w,payload['actor_id']).command_gripper(payload['command'])
        elif action=='engrave':
            from systema.i_integration.demos.tool_work_prototype import workpiece_face_point
            if payload['id'] not in w.geometry:
                raise ValueError('unknown editable voxel')
            energy=float(payload['energy_j'])
            if not math.isfinite(energy) or not 0<energy<=1e8:
                raise ValueError('work exceeds finite demo budget')
            point=workpiece_face_point(w.geometry[payload['id']])
            w.engrave(payload['id'],point,.095,energy,payload.get('tool','flint'))
        elif action=='sound':
            freq=float(payload.get('frequency',440))
            if not math.isfinite(freq) or not 20<=freq<=20000:
                raise ValueError('sound frequency outside allowed range')
            w.emit((64.,64.,1.),freq,.1,.3)
        return sim

    def apply(self,action,payload):
        """Commit one validated action, returning a replay-verifiable receipt."""
        if len(self.history)>=self.max_actions:
            raise RuntimeError('timeline action history is full')
        before_snapshot=self.sim.to_dict()
        before=fingerprint(before_snapshot)
        candidate=CoupledSimulator.from_dict(copy.deepcopy(before_snapshot))
        native=self.sim.world._native_runtime
        rebuild=native is not None and self._engine_dirty
        if native is not None:
            candidate.world.adopt_native_runtime(native)
            if rebuild:
                native._invalidate()
        try:
            budgets=closed_budgets(candidate)
            candidate=self._perform(candidate,action,payload)
            capture_stage_metrics(candidate)
            check_closed_budgets(budgets,closed_budgets(candidate))
            after=fingerprint(candidate.to_dict())
        except Exception as exc:
            self.last_failure=dict(action=action,before=before,
                                   type=type(exc).__name__,
                                   stage=getattr(exc,'stage',None),
                                   message=str(exc)[:500])
            self._engine_dirty=True
            raise
        receipt=dict(index=len(self.history),action=action,
                     payload=copy.deepcopy(payload),
                     before_hash=before,after_hash=after,
                     time_s=candidate.world.time)
        if native is not None:
            receipt['engine_rebuild']=rebuild
        self._engine_dirty=False
        self.sim=candidate
        self.history.append(receipt)
        self.last_failure=None
        return copy.deepcopy(receipt)

    def replay(self):
        """Re-run all actions in a fresh World and compare every before/after."""
        sim=CoupledSimulator.from_dict(copy.deepcopy(self.initial))
        if fingerprint(sim.to_dict())!=self.initial_hash:
            raise AssertionError('prototype initial checkpoint digest mismatch')
        other=PrototypeTimeline(sim,max_actions=max(self.max_actions,len(self.history)))
        for event in self.history:
            other._engine_dirty=event.get('engine_rebuild',False)
            fresh=other.apply(event['action'],event['payload'])
            if fresh!=event:
                raise AssertionError(f"deterministic action divergence at index {event['index']}")
        if fingerprint(other.sim.to_dict())!=fingerprint(self.sim.to_dict()):
            raise AssertionError('timeline final world state diverged')
        return dict(ok=True,steps=len(self.history),
                    initial_hash=self.initial_hash,
                    final_hash=fingerprint(self.sim.to_dict()))

    def export(self,*,include_initial=False):
        out=dict(schema=1,initial_hash=self.initial_hash,
                 current_hash=fingerprint(self.sim.to_dict()),
                 entries=copy.deepcopy(self.history),
                 last_failure=copy.deepcopy(self.last_failure))
        if include_initial:out['initial_snapshot']=copy.deepcopy(self.initial)
        return out
