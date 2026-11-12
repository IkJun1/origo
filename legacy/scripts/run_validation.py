#!/usr/bin/env python3
"""Run System A verification and produce a shareable diagnostic ZIP.

Usage: python scripts/run_validation.py [--profile quick|full] [--output PATH]
No third-party dependencies required for the runner itself.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ('numpy', 'scipy', 'pytest', 'Pillow', 'trimesh', 'cantera', 'precice', 'pychrono', 'newton', 'warp-lang')
OPTIONAL = {'chrono': 'pychrono', 'newton': 'newton', 'cantera': 'cantera', 'precice': 'precice'}


def package_versions():
    out = {}
    for name in PACKAGES:
        try:
            out[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            out[name] = None
    return out


def git_revision():
    try:
        r = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def run_case(name, argv, folder, timeout, env):
    start = time.monotonic()
    logfile = folder / f'{name}.log'
    status = 'error'
    code = None
    try:
        with logfile.open('w', encoding='utf-8', errors='replace') as log:
            log.write('Command: ' + json.dumps(argv, ensure_ascii=False) + '\n\n')
            log.flush()
            result = subprocess.run(argv, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=timeout, check=False)
            code = result.returncode
            status = 'pass' if code == 0 else 'fail'
    except subprocess.TimeoutExpired:
        status = 'timeout'
        with logfile.open('a', encoding='utf-8') as log:
            log.write(f'\nTIMEOUT after {timeout} seconds\n')
    except Exception:
        with logfile.open('a', encoding='utf-8') as log:
            log.write(traceback.format_exc())
    return {'name': name, 'status': status, 'exit_code': code, 'elapsed_s': round(time.monotonic()-start, 3),
            'timeout_s': timeout, 'log': f'logs/{name}.log'}


def parse_pytest_report(path: Path):
    """Return per-test outcomes from a pytest JUnit XML report, if available.

    An executed pytest command can exit successfully even when some tests were
    skipped. Preserve those counts separately from the runner's command status.
    """
    try:
        cases = ET.parse(path).getroot().findall('.//testcase')
    except (ET.ParseError, OSError):
        return None
    counts = {'passed': 0, 'failed': 0, 'errors': 0, 'skipped': 0}
    skipped = []
    for case in cases:
        if case.find('error') is not None:
            counts['errors'] += 1
        elif case.find('failure') is not None:
            counts['failed'] += 1
        elif (node := case.find('skipped')) is not None:
            counts['skipped'] += 1
            skipped.append({'test': f"{case.get('classname', '')}::{case.get('name', '')}",
                            'reason': (node.get('message') or node.text or '').strip()[:600]})
        else:
            counts['passed'] += 1
    return {'counts': counts, 'skipped': skipped, 'report': 'pytest-junit.xml'}


def main():
    parser = argparse.ArgumentParser(description='System A one-command diagnostic ZIP generator')
    parser.add_argument('--profile', choices=['quick', 'full'], default='full')
    parser.add_argument('--output', type=Path, default=None, help='Output ZIP file path')
    parser.add_argument('--skip-native', action='store_true', help='Skip optional native backend smoke tests')
    args = parser.parse_args()
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = (args.output or ROOT / 'verification_results' / f'verification_results_{stamp}.zip').resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT / 'src') + os.pathsep + env.get('PYTHONPATH', '')
    # Don't export user environment variables or command-line secrets into the report.
    cases = [
        ('pytest', [sys.executable, '-m', 'pytest', '-q', 'tests'], 300),
        ('numeric', [sys.executable, 'scripts/validate_numeric.py'], 180),
        ('advanced_numeric', [sys.executable, 'scripts/validate_advanced_numeric.py'], 180),
        ('structural', [sys.executable, 'scripts/validate_structural.py'], 180),
        ('dynamic_fem', [sys.executable, 'scripts/validate_dynamic_fem.py'], 180),
        ('world_deformable', [sys.executable, 'scripts/validate_world_deformable.py'], 180),
        ('contact_structure', [sys.executable, 'scripts/validate_contact_structure.py'], 180),
        ('rigid_contact', [sys.executable, 'scripts/validate_rigid_contact.py'], 300),
        ('terrain_consistency', [sys.executable, 'scripts/validate_terrain_consistency.py'], 180),
        ('regional_boundaries', [sys.executable, 'scripts/validate_region_boundaries.py'], 180),
        ('region_residency', [sys.executable, 'scripts/validate_region_residency.py'], 180),
        ('local_region_fields', [sys.executable, 'scripts/validate_local_region_fields.py'], 180),
        ('disk_region_store', [sys.executable, 'scripts/validate_disk_region_store.py'], 180),
        ('observer_interface', [sys.executable, 'scripts/validate_observer_interface.py'], 180),
        ('adaptive_boundary', [sys.executable, 'scripts/validate_adaptive_boundary.py'], 180),
        ('region_flux_journal', [sys.executable, 'scripts/validate_region_flux_journal.py'], 180),
        ('gas_mac_local', [sys.executable, 'scripts/validate_gas_mac_local.py'], 180),
        ('gas_heat_advection', [sys.executable, 'scripts/validate_gas_heat_advection.py'], 180),
        ('thermal_buoyancy', [sys.executable, 'scripts/validate_thermal_buoyancy.py'], 180),
        ('inter_region_wind', [sys.executable, 'scripts/validate_inter_region_wind.py'], 180),
        ('wind_heat_exchange', [sys.executable, 'scripts/validate_wind_heat_exchange.py'], 180),
        ('phase_change', [sys.executable, 'scripts/validate_phase_change.py'], 180),
        ('scenarios', [sys.executable, '-m', 'systema', 'scenarios'], 180),
        ('agent', [sys.executable, '-m', 'systema', 'agent-demo', '--steps', '100'], 120),
    ]
    if args.profile == 'full':
        cases += [
            ('advanced_demo', [sys.executable, '-m', 'systema', 'advanced-demo', '--out', 'output/validation_advanced'], 240),
            ('shape_demo', [sys.executable, '-m', 'systema', 'shape-demo', '--out', 'output/validation_shape'], 240),
            ('surface_demo', [sys.executable, '-m', 'systema', 'surface-demo', '--out', 'output/validation_surface'], 240),
            ('mixture_demo', [sys.executable, '-m', 'systema', 'mixture-demo', '--out', 'output/validation_mixture'], 240),
            ('reactive_energy_demo', [sys.executable, '-m', 'systema', 'reactive-energy-demo', '--out', 'output/validation_reactive_energy'], 240),
            ('thermochemical_demo', [sys.executable, '-m', 'systema', 'thermochemical-demo', '--out', 'output/validation_thermochemical'], 240),
            ('retirement_demo', [sys.executable, '-m', 'systema', 'retirement-demo', '--out', 'output/validation_retirement'], 240),
            ('retired_gas_demo', [sys.executable, '-m', 'systema', 'retired-gas-demo', '--out', 'output/validation_retired_gas'], 240),
            ('composite_demo', [sys.executable, '-m', 'systema', 'composite-demo', '--out', 'output/validation_composite'], 240),
            ('terrain_world', [sys.executable, 'scripts/smoke_terrain_world.py'], 180),
            ('active_region_runtime', [sys.executable, 'scripts/smoke_active_region_runtime.py'], 180),
            ('active_region_local', [sys.executable, 'scripts/smoke_local_region_runtime.py'], 180),
            ('ecohydrology', [sys.executable, 'scripts/smoke_ecohydrology.py'], 180),
            ('thermal_topology', [sys.executable, 'scripts/smoke_thermal_topology.py'], 180),
            ('stage_diagnostics', [sys.executable, 'scripts/smoke_stage_diagnostics.py'], 180),
            ('atomic_candidate', [sys.executable, 'scripts/smoke_transactional_step.py'], 180),
            ('water_cycle', [sys.executable, 'scripts/smoke_water_cycle.py'], 180),
            ('animal_physics', [sys.executable, 'scripts/smoke_animal_physics.py'], 180),
            ('contact_energy', [sys.executable, 'scripts/smoke_contact_energy.py'], 180),
            ('integrated_stress', [sys.executable, 'scripts/benchmark_integrated_world.py', '--steps', '400'], 180),
            ('grazing_chain', [sys.executable, 'scripts/smoke_grazing_chain.py'], 180),
            ('maxwell_wave', [sys.executable, 'scripts/smoke_maxwell.py'], 180),
            ('acoustic_wave', [sys.executable, 'scripts/smoke_acoustic_wave.py'], 180),
            ('acoustic_sources', [sys.executable, 'scripts/smoke_acoustic_sources.py'], 180),
            ('terrain_vision', [sys.executable, 'scripts/smoke_terrain_vision.py'], 180),
            ('voxel_vision', [sys.executable, 'scripts/smoke_voxel_vision.py'], 180),
            ('terrain_glb', [sys.executable, 'scripts/smoke_terrain_glb.py'], 180),
            ('plant_colliders', [sys.executable, 'scripts/smoke_plant_colliders.py'], 180),
            ('regional_climate', [sys.executable, 'scripts/smoke_regional_climate.py'], 180),
            ('soil_transport', [sys.executable, 'scripts/smoke_soil_transport.py'], 180),
            ('living_world_stress', [sys.executable, 'scripts/benchmark_living_world.py', '--steps', '300'], 180),
            ('living_prototype', [sys.executable, '-m', 'systema', 'living-demo',
                                  '--out', 'output/validation_living_prototype',
                                  '--steps', '25'], 180),
            ('living_agent', [sys.executable, '-m', 'systema', 'living-agent-demo',
                              '--out', 'output/validation_living_agent.json',
                              '--steps', '10'], 180),
            ('living_agent_motor', [sys.executable, '-m', 'systema', 'living-agent-demo',
                                    '--agent-script', 'examples/agent_forward.py',
                                    '--out', 'output/validation_living_agent_motor.json',
                                    '--steps', '10'], 180),
            ('tool_work_prototype', [sys.executable, '-m', 'systema', 'tool-demo',
                                      '--out', 'output/validation_tool_work',
                                      '--steps', '8'], 180),
            ('prototype_timeline', [sys.executable, '-m', 'systema', 'timeline-demo',
                                    '--out', 'output/validation_prototype_timeline.json'], 180),
            ('physical_grasp', [sys.executable, 'scripts/smoke_physical_grasp.py'], 180),
            ('embodied_gripper', [sys.executable, 'scripts/smoke_gripper.py'], 180),
            ('living_gripper', [sys.executable, '-m', 'systema', 'living-gripper-demo',
                                '--out', 'output/validation_living_gripper.json',
                                '--steps', '20'], 180),
            ('gripper_observer', [sys.executable, 'scripts/smoke_gripper_observer.py'], 180),
            ('nature_observer', [sys.executable, 'scripts/smoke_nature_observer.py'], 180),
            ('nature_showcase', [sys.executable, 'scripts/smoke_nature_showcase.py'], 180),
            ('grasp_momentum', [sys.executable, 'scripts/smoke_grasp_momentum.py'], 180),
            ('gyro_spin', [sys.executable, 'scripts/smoke_gyro_spin.py'], 180),
            ('grasp_energy', [sys.executable, 'scripts/smoke_grasp_energy.py'], 180),
            ('motor_work', [sys.executable, 'scripts/smoke_motor_work.py'], 180),
            ('contact_energy', [sys.executable, 'scripts/smoke_contact_energy.py'], 180),
            ('physics_audit', [sys.executable, '-m', 'systema', 'physics-audit',
                               '--out', 'output/validation_physics_audit.json'], 180),
            ('gripper_tactile', [sys.executable, 'scripts/smoke_gripper_tactile.py'], 180),
            ('cooperative_grip', [sys.executable, '-m', 'systema', 'cooperative-grip-demo',
                                  '--steps', '30'], 180),
            ('voxel_audio', [sys.executable, 'scripts/smoke_voxel_audio.py'], 180),
            ('sediment_terrain', [sys.executable, 'scripts/smoke_sediment_terrain.py'], 180),
            ('soil_excavation', [sys.executable, 'scripts/smoke_soil_excavation.py'], 180),
            ('snow_melt', [sys.executable, 'scripts/smoke_snow_melt.py'], 180),
            ('proprioception', [sys.executable, 'scripts/smoke_proprioception.py'], 180),
            ('ballistic_ccd', [sys.executable, 'scripts/smoke_ballistic_ccd.py'], 180),
            ('contact_soil', [sys.executable, 'scripts/smoke_contact_soil.py'], 180),
            ('transaction_batch', [sys.executable, 'scripts/smoke_transaction_batch.py'], 180),
            ('snow_thermal', [sys.executable, 'scripts/smoke_snow_thermal.py'], 180),
            ('voxel_dda', [sys.executable, 'scripts/smoke_voxel_dda.py'], 180),
            ('plant_shadow', [sys.executable, 'scripts/smoke_plant_shadow.py'], 180),
            ('backends', [sys.executable, 'scripts/check_backends.py'], 120),
        ]
        if not args.skip_native:
            for backend in ('chrono', 'newton', 'cantera'):
                cases.append((f'native_{backend}', [sys.executable, 'scripts/smoke_optional_backends.py', '--backend', backend], 180))
            cases.append(('native_world_chrono', [sys.executable, 'scripts/smoke_native_world.py'], 180))
            cases.append(('native_voxel_chrono', [sys.executable, 'scripts/smoke_native_voxels.py'], 180))
            cases.append(('native_contact_chrono', [sys.executable, 'scripts/smoke_native_contacts.py'], 180))
            cases.append(('native_joint_chrono', [sys.executable, 'scripts/smoke_native_joints.py'], 180))
            cases.append(('native_terrain_chrono', [sys.executable, 'scripts/smoke_native_terrain.py'], 180))
            cases.append(('native_transaction_chrono', [sys.executable, 'scripts/smoke_native_transaction.py'], 180))
            cases.append(('native_baseline_chrono', [sys.executable, 'scripts/validate_engine_baseline.py'], 300))
    with tempfile.TemporaryDirectory(prefix='systema_validation_') as temp:
        base = Path(temp)
        logs = base / 'logs'
        logs.mkdir()
        meta = {'schema': 1, 'timestamp_utc': stamp, 'profile': args.profile, 'python': sys.version.splitlines()[0],
                'platform': platform.platform(), 'machine': platform.machine(), 'cpu_count': os.cpu_count(),
                'packages': package_versions(), 'git_commit': git_revision(),
                'note': 'No environment variables, user directories, or hostnames intentionally collected.'}
        (base / 'environment.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
        results = []
        for name, command, timeout in cases:
            if name == 'pytest' and meta['packages']['pytest'] is None and importlib.util.find_spec('pytest') is None:
                message = ('pytest is not installed in this Python environment. '
                           'Run `conda activate world-simulator` (create it with '
                           '`conda env create -f environment.yml`) and rerun from the repository root.')
                (logs / 'pytest.log').write_text(message + '\n', encoding='utf-8')
                results.append({'name': name, 'status': 'error', 'reason': message, 'log': 'logs/pytest.log'})
                print(f'[ERROR] {name}: {message}', flush=True)
                continue
            if name.startswith('native_'):
                backend = 'chrono' if name in ('native_world_chrono','native_voxel_chrono','native_contact_chrono','native_joint_chrono','native_terrain_chrono','native_transaction_chrono','native_baseline_chrono') else name.removeprefix('native_')
                if meta['packages'].get(OPTIONAL[backend]) is None and importlib.util.find_spec(OPTIONAL[backend]) is None:
                    results.append({'name': name, 'status': 'skipped', 'reason': 'optional package not installed'})
                    print(f'[SKIP] {name}: optional package not installed', flush=True)
                    continue
            print(f'[RUN] {name}', flush=True)
            if name == 'pytest':
                command = [*command, '--junitxml', str(base / 'pytest-junit.xml')]
            result = run_case(name, command, logs, timeout, env)
            if name == 'pytest':
                details = parse_pytest_report(base / 'pytest-junit.xml')
                if details is not None:
                    result['testcases'] = details
            results.append(result)
            print(f"[{result['status'].upper()}] {name} ({result['elapsed_s']}s)", flush=True)
            if result['status']!='pass':
                # Surface the traceback in Actions logs as well as the ZIP;
                # failures must be diagnosable without manual artifact upload.
                try:
                    tail=(logs/f'{name}.log').read_text(encoding='utf-8',errors='replace')[-7000:]
                    print(f'----- {name}: failing case log tail -----',tail,'----- end -----',sep='\n',flush=True)
                except OSError:
                    pass
        summary = {'schema': 1, 'environment': 'environment.json', 'results': results,
                   'counts': {status: sum(r['status'] == status for r in results)
                              for status in ('pass', 'fail', 'timeout', 'error', 'skipped')}}
        (base / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
        with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for f in sorted(base.rglob('*')):
                if f.is_file():
                    archive.write(f, f.relative_to(base).as_posix())
        print(f'\nZIP: {output}', flush=True)
        print('Upload this ZIP to the ChatGPT conversation.', flush=True)
    return 0 if not any(r['status'] in ('fail', 'timeout', 'error') for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())
