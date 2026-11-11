"""W03: identity-normalized diagnostics, without weakening raw replay hashes."""
from __future__ import annotations

import copy
import json

import pytest

from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World
from systema.w_world.state_digest import canonical_world_state_digest


def make(order):
    w=World(816)
    objects={
        'a':Body('a',(20.,30.,500.),(1.,0.,0.)),
        'z':Body('z',(60.,70.,500.),(-1.,0.,0.)),
    }
    for ident in order:
        w.add_body(objects[ident])
    for region in ([(0,2),(4,1)] if order[0]=='a' else [(4,1),(0,2)]):
        w.get_region(*region)
    return w


def test_diagnostic_digest_ignores_only_identity_order_for_equal_physics():
    a,b=make(('a','z')),make(('z','a'))
    assert json.dumps(a.to_dict(),sort_keys=True)!=json.dumps(b.to_dict(),sort_keys=True)
    assert a.canonical_state_digest()==b.canonical_state_digest()
    for _ in range(5):
        a.advance(.02,physics_step=.01)
        b.advance(.02,physics_step=.01)
        assert a.canonical_state_digest()==b.canonical_state_digest()


def test_mutating_a_physical_state_value_changes_normalized_digest():
    a,b=make(('a','z')),make(('z','a'))
    b.mechanics.bodies['a'].velocity[0]+=.01
    assert a.canonical_state_digest()!=b.canonical_state_digest()


def test_causal_event_order_remains_auditable_and_not_canonicalized():
    a,b=make(('a','z')),make(('z','a'))
    a.log.extend([{'type':'marker','value':'first'},
                  {'type':'marker','value':'second'}])
    b.log.extend([{'type':'marker','value':'second'},
                  {'type':'marker','value':'first'}])
    assert a.canonical_state_digest()!=b.canonical_state_digest()


def test_input_snapshot_is_not_mutated_and_cold_resume_matches_digest():
    world=make(('z','a'))
    source=copy.deepcopy(world.to_dict())
    digest=canonical_world_state_digest(source)
    assert source==world.to_dict()
    assert World.from_dict(source).canonical_state_digest()==digest
    assert world.canonical_state_digest()==digest


def test_invalid_or_duplicate_owner_id_cannot_produce_comparison_digest():
    source=make(('a','z')).to_dict()
    corrupted=copy.deepcopy(source)
    corrupted['mechanics']['bodies'].append(
        copy.deepcopy(corrupted['mechanics']['bodies'][0]))
    with pytest.raises(ValueError,match='duplicate'):
        canonical_world_state_digest(corrupted)
    corrupted=copy.deepcopy(source)
    corrupted['regions'][0]['x']=True
    with pytest.raises(ValueError,match='regional identity'):
        canonical_world_state_digest(corrupted)
