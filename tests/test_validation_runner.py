"""Regression tests for the PC diagnostics collector."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tomllib
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def load_runner():
    path = ROOT / 'scripts' / 'run_validation.py'
    spec = importlib.util.spec_from_file_location('systema_validation_runner_test', path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_uv_default_dev_group_installs_pytest():
    config = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    assert any(dep.lower().startswith('pytest') for dep in config['dependency-groups']['dev'])


def test_validation_runner_writes_zip_inside_results_directory(tmp_path, monkeypatch):
    runner = load_runner()
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'git_revision', lambda: None)
    monkeypatch.setattr(runner, 'package_versions', lambda: {'pytest': '9.0.0'})
    monkeypatch.setattr(sys, 'argv', ['run_validation.py', '--profile', 'quick'])

    def fake_run_case(name, argv, folder, timeout, env):
        (folder / f'{name}.log').write_text('stubbed successful command\n', encoding='utf-8')
        return {'name': name, 'status': 'pass', 'exit_code': 0,
                'elapsed_s': 0.0, 'timeout_s': timeout, 'log': f'logs/{name}.log'}

    monkeypatch.setattr(runner, 'run_case', fake_run_case)
    assert runner.main() == 0
    files = list((tmp_path / 'verification_results').glob('verification_results_*.zip'))
    assert len(files) == 1
    assert list(tmp_path.glob('verification_results_*.zip')) == []
    with zipfile.ZipFile(files[0]) as z:
        summary = json.loads(z.read('summary.json'))
        assert summary['counts']['pass'] == 5
        assert summary['counts']['error'] == 0
        assert 'logs/pytest.log' in z.namelist()


def test_missing_pytest_has_actionable_zip_error(tmp_path, monkeypatch):
    runner = load_runner()
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'git_revision', lambda: None)
    monkeypatch.setattr(runner, 'package_versions', lambda: {'pytest': None})
    monkeypatch.setattr(sys, 'argv', ['run_validation.py', '--profile', 'quick'])
    original_find_spec = runner.importlib.util.find_spec
    monkeypatch.setattr(runner.importlib.util, 'find_spec',
                        lambda name: None if name == 'pytest' else original_find_spec(name))

    def fake_run_case(name, argv, folder, timeout, env):
        (folder / f'{name}.log').write_text('stubbed successful command\n', encoding='utf-8')
        return {'name': name, 'status': 'pass', 'exit_code': 0,
                'elapsed_s': 0.0, 'timeout_s': timeout, 'log': f'logs/{name}.log'}

    monkeypatch.setattr(runner, 'run_case', fake_run_case)
    assert runner.main() == 1
    files = list((tmp_path / 'verification_results').glob('verification_results_*.zip'))
    assert len(files) == 1
    with zipfile.ZipFile(files[0]) as z:
        summary = json.loads(z.read('summary.json'))
        assert summary['counts']['error'] == 1
        assert summary['counts']['pass'] == 4
        pytest_case = next(r for r in summary['results'] if r['name'] == 'pytest')
        assert pytest_case['status'] == 'error'
        assert 'uv run python scripts/run_validation.py' in pytest_case['reason']
        assert 'uv sync' in z.read('logs/pytest.log').decode('utf-8')
