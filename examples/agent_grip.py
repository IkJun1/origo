"""Untrained, world-identity-free body gripper reflex subprocess.

Receives only versioned RGB, audio, contact and proprioception observations.
Emits body-relative COM force and an identity-free grasp command.
"""
import json
import sys

for line in sys.stdin:
    frame=json.loads(line)
    if frame.get('kind')!='observation':
        break
    print(json.dumps(dict(protocol=4,kind='action',
                          force_n_local=[0,45,0],
                          force_point_local_m=None,
                          grip='close',sound=None)),flush=True)
