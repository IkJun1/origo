"""Regression tests for the PC diagnostics collector."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def load_runner():
    path = ROOT / 'scripts' / 'run_validation.py'
    spec = importlib.util.spec_from_file_location('systema_validation_runner_test', path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_conda_environment_installs_tests_visualization_and_chrono():
    entries = [line.strip().removeprefix('- ').strip()
               for line in (ROOT / 'environment.yml').read_text(encoding='utf-8').splitlines()
               if line.strip().startswith('- ')]
    for package in ('pytest', 'trimesh', 'pychrono=10.0.0', 'nodejs'):
        assert any(entry.lower().startswith(package) for entry in entries), package
    assert '-e .' in entries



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
        assert summary['counts']['pass'] == 24
        assert summary['counts']['error'] == 0
        assert 'logs/pytest.log' in z.namelist()
        assert 'logs/structural.log' in z.namelist()
        assert 'logs/dynamic_fem.log' in z.namelist()
        assert 'logs/world_deformable.log' in z.namelist()
        assert 'logs/contact_structure.log' in z.namelist()
        assert 'logs/rigid_contact.log' in z.namelist()
        assert 'logs/terrain_consistency.log' in z.namelist()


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
        assert summary['counts']['pass'] == 23
        pytest_case = next(r for r in summary['results'] if r['name'] == 'pytest')
        assert pytest_case['status'] == 'error'
        assert 'conda activate world-simulator' in pytest_case['reason']
        assert 'conda env create -f environment.yml' in z.read('logs/pytest.log').decode('utf-8')


def test_parse_pytest_report_distinguishes_skips_from_passes(tmp_path):
    runner = load_runner()
    path = tmp_path / 'pytest-junit.xml'
    path.write_text('''''''''<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="4">
  <testcase classname="a.Test" name="ok"/>
  <testcase classname="a.Test" name="missing_lib"><skipped message="missing trimesh"/></testcase>
  <testcase classname="a.Test" name="broken"><failure message="assertion"/></testcase>
  <testcase classname="a.Test" name="errored"><error message="import error"/></testcase>
</testsuite></testsuites>''''''''' , encoding='utf-8')
    details = runner.parse_pytest_report(path)
    assert details['counts'] == {'passed': 1, 'failed': 1, 'errors': 1, 'skipped': 1}
    assert details['skipped'][0]['test'] == 'a.Test::missing_lib'
    assert details['skipped'][0]['reason'] == 'missing trimesh'
    assert details['report'] == 'pytest-junit.xml'


def test_parse_pytest_report_missing_or_invalid_returns_none(tmp_path):
    runner = load_runner()
    path = tmp_path / 'missing.xml'
    assert runner.parse_pytest_report(path) is None
    path.write_text('<invalid', encoding='utf-8')
    assert runner.parse_pytest_report(path) is None


def test_runner_bundles_pytest_report_and_counts(tmp_path, monkeypatch):
    runner = load_runner()
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'git_revision', lambda: None)
    monkeypatch.setattr(runner, 'package_versions', lambda: {'pytest': '9.0.0'})
    monkeypatch.setattr(sys, 'argv', ['run_validation.py', '--profile', 'quick'])

    def fake_run_case(name, argv, folder, timeout, env):
        (folder / f'{name}.log').write_text('stubbed run\n', encoding='utf-8')
        if name == 'pytest':
            assert '--junitxml' in argv
            report_path = Path(argv[argv.index('--junitxml') + 1])
            report_path.write_text('<testsuites><testsuite><testcase classname="test_viz" name="optional">'
                                   '<skipped message="optional library unavailable"/>'
                                   '</testcase><testcase classname="test_world" name="works"/>'
                                   '</testsuite></testsuites>', encoding='utf-8')
        return {'name': name, 'status': 'pass', 'exit_code': 0, 'elapsed_s': 0.0,
                'timeout_s': timeout, 'log': f'logs/{name}.log'}

    monkeypatch.setattr(runner, 'run_case', fake_run_case)
    assert runner.main() == 0
    zip_path, = (tmp_path / 'verification_results').glob('verification_results_*.zip')
    with zipfile.ZipFile(zip_path) as z:
        assert 'pytest-junit.xml' in z.namelist()
        summary = json.loads(z.read('summary.json'))
        result = next(r for r in summary['results'] if r['name'] == 'pytest')
        assert result['status'] == 'pass'
        assert result['testcases']['counts']['skipped'] == 1
        assert result['testcases']['counts']['passed'] == 1
