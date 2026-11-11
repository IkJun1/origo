#!/usr/bin/env python3
"""Separate process changes body-local motor based on physical spring tension."""
import json
from pathlib import Path
from systema.i_integration.demos.gripper_demo import run_gripper_demo

script=Path('examples/agent_grip_feedback.py')
result=run_gripper_demo(steps=35,dt=.01,agent_script=script)
assert result['passed'] and result['max_body_gripper_load_n']>0
print(json.dumps(result,indent=2))
