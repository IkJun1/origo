#!/usr/bin/env python3
"""Cross-platform System A verification record collector.

Never reports optional native verification as passed without actually executing
its smoke test in an environment with the installed engine.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def run_capture(command: list[str], *, timeout_s: int = 1200) -> dict:
    start = time.monotonic()
    try:
        completed = subprocess.run(
            command, cwd=ROOT, text=True, capture_output=True,
            errors="replace", timeout=timeout_s,
        )
        return {"command": command, "returncode": completed.returncode,
                "elapsed_s": round(time.monotonic() - start, 5),
                "stdout": completed.stdout, "stderr": completed.stderr,
                "status": "PASS" if completed.returncode == 0 else "FAIL"}
    except subprocess.TimeoutExpired as exc:
        def decode(data):
            if data is None:
                return ""
            return data.decode(errors="replace") if isinstance(data, bytes) else data
        return {"command": command, "returncode": None,
                "elapsed_s": round(time.monotonic() - start, 5),
                "stdout": decode(exc.stdout), "stderr": decode(exc.stderr) + "\nTIMEOUT",
                "status": "FAIL"}
    except OSError as exc:
        return {"command": command, "returncode": None,
                "elapsed_s": round(time.monotonic() - start, 5),
                "stdout": "", "stderr": repr(exc), "status": "BLOCKED"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=["baseline", "native"], default="baseline")
    parser.add_argument("--backend", choices=["chrono", "newton", "cantera"],
                        help="Required with --suite native")
    parser.add_argument("--out", default=None, help="Override verification directory")
    parser.add_argument("--timeout", type=int, default=1200, help="Per-command timeout in seconds")
    args = parser.parse_args()
    if args.suite == "native" and args.backend is None:
        parser.error("--suite native requires --backend {chrono,newton,cantera}")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out) if args.out else ROOT / "verification_results" / (timestamp + "_" + args.suite + ("_" + args.backend if args.backend else ""))
    out.mkdir(parents=True, exist_ok=True)
    try:
        import psutil  # optional
        mem_total = psutil.virtual_memory().total
    except ImportError:
        mem_total = None
    versions = {}
    for name in ("numpy", "scipy", "Pillow", "pytest", "trimesh", "pychrono", "newton", "warp-lang", "cantera", "precice"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    environment = {
        "timestamp_utc": timestamp, "platform": platform.platform(),
        "os": os.name, "python": sys.version, "python_executable": sys.executable,
        "cpu": platform.processor(), "logical_cpus": os.cpu_count(),
        "ram_bytes_psutil_if_available": mem_total,
        "dependency_versions": versions,
    }
    (out / "environment.json").write_text(json.dumps(environment, indent=2, ensure_ascii=False), encoding="utf-8")
    p = sys.executable
    info_commands = {
        "git_status": ["git", "status", "--short", "--branch"],
        "git_head": ["git", "rev-parse", "HEAD"],
        "pip_freeze": [p, "-m", "pip", "freeze"],
    }
    if shutil.which("nvidia-smi"):
        info_commands["nvidia_smi"] = ["nvidia-smi"]
    for name, command in info_commands.items():
        result = run_capture(command, timeout_s=40)
        (out / f"{name}.txt").write_text(result["stdout"] + "\nSTDERR:\n" + result["stderr"], encoding="utf-8")
    if args.suite == "baseline":
        commands = [
            ("pytest", [p, "-m", "pytest", "-q", "tests", "--junitxml=output/pytest_pc.xml"]),
            ("numeric", [p, "scripts/validate_numeric.py"]),
            ("advanced_numeric", [p, "scripts/validate_advanced_numeric.py"]),
            ("scenarios", [p, "-m", "systema", "scenarios", "--out", "output/scenarios.json"]),
            ("demo", [p, "-m", "systema", "demo", "--seconds", "2", "--out", "output/demo"]),
            ("advanced_demo", [p, "-m", "systema", "advanced-demo", "--out", "output/advanced_demo"]),
            ("export_engine", [p, "-m", "systema", "export-engine", "--out", "output/engine_scene"]),
            ("export_glb", [p, "-m", "systema", "export-glb", "--out", "output/scene.glb"]),
            ("background", [p, "-m", "systema", "background", "--days", "3650", "--out", "output/background.json"]),
            ("benchmark", [p, "-m", "systema", "benchmark", "--steps", "2500"]),
            ("backends", [p, "scripts/check_backends.py"]),
        ]
    else:
        commands = [(f"native_{args.backend}", [p, "scripts/smoke_optional_backends.py", "--backend", args.backend])]

    summary = {"suite": args.suite, "backend": args.backend,
               "timestamp_utc": timestamp, "environment_file": "environment.json",
               "tests": {}}
    failures = 0
    for name, command in commands:
        result = run_capture(command, timeout_s=args.timeout)
        (out / f"{name}.stdout.txt").write_text(result.pop("stdout"), encoding="utf-8")
        (out / f"{name}.stderr.txt").write_text(result.pop("stderr"), encoding="utf-8")
        result["stdout_file"] = f"{name}.stdout.txt"
        result["stderr_file"] = f"{name}.stderr.txt"
        summary["tests"][name] = result
        if result["status"] != "PASS":
            failures += 1
        print(f"{name:20s} {result['status']:8s}  {result['elapsed_s']:.2f}s", flush=True)
    summary["pass_count"] = sum(v["status"] == "PASS" for v in summary["tests"].values())
    summary["fail_or_blocked_count"] = failures
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Results: {out.resolve()}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
