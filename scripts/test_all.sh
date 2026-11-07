#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p output
PYTHONPATH=src python -m pytest -q tests --junitxml=output/pytest_junit.xml
PYTHONPATH=src python scripts/validate_numeric.py > output/numeric_run_stdout.json
PYTHONPATH=src python scripts/validate_advanced_numeric.py > output/advanced_validation.json
PYTHONPATH=src python -m systema scenarios --out output/scenarios.json > output/scenarios_stdout.json
PYTHONPATH=src python -m systema advanced-demo --out output/advanced_demo > output/advanced_stdout.json
PYTHONPATH=src python -m systema export-engine --out output/engine_scene > output/engine_export_stdout.txt
PYTHONPATH=src python -m systema demo --out output/demo --seconds 2 > output/demo_stdout.json
PYTHONPATH=src python -m systema export-glb --out output/scene.glb
PYTHONPATH=src python -m systema background --days 3650 --out output/background.json > output/background_stdout.json
PYTHONPATH=src python -m systema benchmark --steps 2500 > output/benchmark.json
PYTHONPATH=src python scripts/check_backends.py > output/backends_stdout.json
