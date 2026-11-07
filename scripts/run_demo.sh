#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=src python -m systema demo --out output/demo --seconds "${1:-2}"
