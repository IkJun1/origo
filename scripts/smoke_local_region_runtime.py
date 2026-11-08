#!/usr/bin/env python3
"""Two real 128m terrain tiles: local + boundary water/soil/heat/gas + CPU body."""
from pathlib import Path

from smoke_active_region_runtime import demo


if __name__ == '__main__':
    report = demo(Path('output/validation_local_region_world.json'),
                  local_transport=True)
    if not report['local_internal_transport'] or not report['exact_resume']:
        raise AssertionError('local-field integration failed')
