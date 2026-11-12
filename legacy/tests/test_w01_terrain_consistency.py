"""W01: collision, camera and hydrology read one terrain state (NUMERICS 7, W1-cross)."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    'validate_terrain_consistency', Path(__file__).resolve().parents[1]/'scripts'/'validate_terrain_consistency.py')
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


@pytest.mark.parametrize('group', ['sampling', 'contacts', 'camera', 'reproducibility'])
def test_w01_terrain_readers_agree_within_prefixed_thresholds(group):
    failed = [(c['name'], c['value'], c['limit']) for c in getattr(checks, group)() if not c['passed']]
    assert not failed
