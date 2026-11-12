"""Identity-free second actuator faces -Y but carries object world +Y."""
import json
import sys

for line in sys.stdin:
    frame=json.loads(line)
    if frame.get('kind')!='observation':
        break
    # The actor faces world -Y. Local -Y therefore carries the tool in
    # world +Y while its forward-facing jaw still points toward the tool.
    load=float(frame.get('grip_load_n') or 0.)
    applied=0. if load>150 else -45.
    print(json.dumps(dict(protocol=4,kind='action',
                          force_n_local=[0.,applied,0.],
                          force_point_local_m=None,
                          grip='close',sound=None)),flush=True)
