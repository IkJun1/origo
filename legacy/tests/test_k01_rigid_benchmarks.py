"""K01: rigid-body analytic benchmarks and step diagnostics (NUMERICS 7, K1-*)."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    'validate_rigid_contact', Path(__file__).resolve().parents[1]/'scripts'/'validate_rigid_contact.py')
benchmarks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmarks)


@pytest.mark.parametrize('group', ['free_fall', 'incline', 'collisions', 'spin', 'diagnostics'])
def test_k01_benchmark_group_meets_prefixed_thresholds(group):
    failed = [(c['name'], c['value'], c['limit']) for c in getattr(benchmarks, group)() if not c['passed']]
    assert not failed
