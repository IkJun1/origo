"""Explicit, fail-closed geometry revision transaction boundary for external solvers.

This protocol prepares deterministic add/update/delete intents and refuses to
acknowledge them if the World changes before an external backend confirms the
update. It DOES NOT claim a native Chrono/Newton mesh backend has consumed the
intents. The CPU reference receives geometry changes directly through World.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json


def _collision_shape_state(world):
    records={}
    for key,body in sorted(world.mechanics.bodies.items()):
        shape=world.geometry.get(key)
        # The collision state fingerprint excludes the continually changing
        # rigid transform. A backend will receive transforms through step I/O.
        solid=None if shape is None else shape.to_dict()
        payload=dict(body_id=key,static=body.static,material=body.material,radius=body.radius,solid=solid)
        if body.static:
            # A fixed body's mass and inertia do not enter the engine: a mass-only edit (a growing
            # plant) must not rebuild it, which would also reset every body's sleep timer.
            if solid is not None:
                solid.pop('revision'); solid.pop('effective_mass_kg')
        else:
            payload.update(mass=body.mass,geometry_revision=body.geometry_revision,
                           inertia_local=None if body.inertia_local is None else body.inertia_local.tolist())
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        records[key]=(digest,dict(payload,geometry_revision=body.geometry_revision))   # revision reported, not hashed
    return records


@dataclass(frozen=True)
class GeometryChange:
    kind:str  # add, update, remove
    entity_id:str
    shape_digest:str|None
    revision:int|None


class GeometrySync:
    """One outstanding transaction; native consumers must acknowledge success.

    Pending changes do not advance the watermark. A failed native registration
    is retried on the next `prepare()`; an intervening shape edit invalidates
    the old transaction and makes `acknowledge()` raise instead of dropping it.
    """
    def __init__(self):
        self._accepted={}
        self._pending=None

    def prepare(self,world):
        if self._pending is not None:
            raise RuntimeError('previous geometry sync has not been acknowledged or cancelled')
        candidate=_collision_shape_state(world)
        changes=[]
        for key in sorted(set(candidate)|set(self._accepted)):
            if key not in candidate:
                changes.append(GeometryChange('remove',key,None,None))
            elif key not in self._accepted:
                changes.append(GeometryChange('add',key,candidate[key][0],candidate[key][1]['geometry_revision']))
            elif candidate[key][0] != self._accepted[key][0]:
                changes.append(GeometryChange('update',key,candidate[key][0],candidate[key][1]['geometry_revision']))
        self._pending=candidate
        return changes

    def acknowledge(self,world):
        if self._pending is None:
            raise RuntimeError('no prepared geometry transaction')
        if _collision_shape_state(world)!=self._pending:
            raise RuntimeError('geometry changed during backend handoff; cancel and prepare again')
        self._accepted=self._pending
        self._pending=None

    def cancel(self):
        self._pending=None

    @property
    def accepted_ids(self):
        return tuple(sorted(self._accepted))
