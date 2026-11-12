#!/usr/bin/env bash
set -euo pipefail
# Ubuntu 24.04 NVIDIA workstation. GPU branch is optional, NOT required to run CPU.
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[test,mesh,visualize]'
if [[ "${WITH_NEWTON:-0}" == "1" ]]; then
  python -m pip install 'newton>=1.7,<1.9'
  # Warp >=1.18 requires a recent R580+ driver. Check nvidia-smi beforehand.
fi
if [[ "${WITH_CANTERA:-0}" == "1" ]]; then
  python -m pip install 'cantera>=3.1,<4'
fi
python -m pytest -q tests
python scripts/check_backends.py
# Optional installation verification is strict; do not mark as verified without running.
if [[ "${WITH_NEWTON:-0}" == "1" ]]; then
  python scripts/smoke_optional_backends.py --backend newton
fi
if [[ "${WITH_CANTERA:-0}" == "1" ]]; then
  python scripts/smoke_optional_backends.py --backend cantera
fi
