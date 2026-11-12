#!/usr/bin/env python3
"""External embodied reflex closes grip on actual voxel and moves it."""
import json
from systema.i_integration.demos.gripper_demo import run_gripper_demo

print(json.dumps(run_gripper_demo(steps=40,dt=.01),indent=2))
