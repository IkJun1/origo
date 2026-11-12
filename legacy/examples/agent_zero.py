"""Minimal System C process: reads sensors, outputs zero-force actions."""
import json
import sys

for line in sys.stdin:
    frame = json.loads(line)
    if frame.get("kind") != "observation" or frame.get("protocol") != 1:
        break
    print(json.dumps({"protocol": 1, "kind": "action", "force_n": [0, 0, 0], "sound": None}), flush=True)
