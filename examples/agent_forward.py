"""Strict sensory-only body-local motor baseline for the System C protocol.

This is intentionally NOT learned intelligence. It never sees absolute
coordinates, entity IDs, biome ground truth or the simulator's Python state.
"""
import json
import sys

for line in sys.stdin:
    frame=json.loads(line)
    if frame.get('protocol')!=1 or frame.get('kind')!='observation':
        break
    # A bounded, repeatable motor command in the physical BODY frame.
    # The host converts this to world coordinates using the current body
    # orientation, which is not disclosed to this process.
    action=dict(protocol=3,kind='action',
                force_n_local=[0,220,0],
                force_point_local_m=None,
                sound=None)
    print(json.dumps(action),flush=True)
