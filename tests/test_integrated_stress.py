"""End-to-end coupled-world benchmark with conservation and replay."""
import importlib.util
from pathlib import Path

def test_integrated_world_benchmark_without_external_native_solver():
    path=Path(__file__).resolve().parents[1]/'scripts'/'benchmark_integrated_world.py'
    spec=importlib.util.spec_from_file_location('integrated_benchmark',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report=module.run(steps=25)
    assert report['passed']
    assert report['max_water_balance_error_m3']<1e-8
    assert report['max_carbon_balance_error_kg']<1e-10
    assert report['replay_position_error_m']<1e-12
