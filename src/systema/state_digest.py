"""Identity-aware diagnostic SHA-256 for comparing saved physical World states.

This does NOT replace the raw checkpoint/replay fingerprint: ordering of
actions, contacts, joints and event logs may affect dynamics. Only two
unordered, identity-keyed collections are canonicalized for diagnostics:
rigid body records and lazily created region records. No physical fields
or event order are discarded.
"""
from __future__ import annotations

import copy
import hashlib
import json


def canonical_world_state_digest(snapshot: dict) -> str:
    """Hash a valid World.to_dict() independent of body/region insertion order.

    This identifies equal *serialized physical states*, not identical future
    integration order for coupled contact systems or platform-level numerics.
    """
    if not isinstance(snapshot,dict):
        raise ValueError('World checkpoint must be a mapping')
    data=copy.deepcopy(snapshot)
    try:
        mechanics=data['mechanics']
        bodies=mechanics['bodies']
        regions=data['regions']
    except (KeyError,TypeError) as exc:
        raise ValueError('World checkpoint missing physical owners') from exc
    if not isinstance(bodies,list) or not isinstance(regions,list):
        raise ValueError('World physical owner collections must be lists')
    body_ids=[]
    for row in bodies:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id']:
            raise ValueError('invalid body identity in diagnostic snapshot')
        body_ids.append(row['id'])
    region_ids=[]
    for row in regions:
        if not isinstance(row,dict):
            raise ValueError('invalid regional identity in diagnostic snapshot')
        x,y=row.get('x'),row.get('y')
        if type(x) is not int or type(y) is not int or not 0<=x<64 or not 0<=y<64:
            raise ValueError('invalid regional identity in diagnostic snapshot')
        region_ids.append((x,y))
    if len(set(body_ids))!=len(body_ids) or len(set(region_ids))!=len(region_ids):
        raise ValueError('duplicate physical owner identity in diagnostic snapshot')
    mechanics['bodies']=[
        row for _,row in sorted(zip(body_ids,bodies),key=lambda pair:pair[0])]
    data['regions']=[
        row for _,row in sorted(zip(region_ids,regions),key=lambda pair:pair[0])]
    # Deliberately leave joint, grasp, event and acoustic history order intact.
    raw=json.dumps(data,sort_keys=True,separators=(',',':'),
                   ensure_ascii=False,allow_nan=False).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()
