"""An untrained force-feedback grasp reflex, using only sensory protocol."""
import json
import sys

for line in sys.stdin:
    frame=json.loads(line)
    if frame.get('kind')!='observation':
        break
    load=float(frame.get('grip_load_n') or 0.)
    # A reference rule, not a learned policy. Do not add privileged
    # object ID, global coordinates or internal World state to the agent.
    motor=0. if load>100. else 45.
    print(json.dumps(dict(protocol=4,kind='action',
                          force_n_local=[0.,motor,0.],
                          force_point_local_m=None,
                          grip='close',sound=None)),flush=True)
