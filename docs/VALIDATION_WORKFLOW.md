# System A: one-command PC verification

From the repository root, run:

```bash
python scripts/run_validation.py
```

The script executes the project's available Python tests, numeric checks, scenarios, agent process demo, advanced demo, and optional native backend smoke checks. Each command has a timeout. Missing optional backends are marked `skipped`, not failed. By default, it creates `verification_results/verification_results_YYYYMMDDTHHMMSSZ.zip` under the repository root. The `verification_results/` directory is created automatically and excluded from Git by `.gitignore`. The ZIP contains:

- `summary.json`: machine-readable pass/fail/timeout/skipped and duration per test
- `environment.json`: Python, platform, CPU count, dependency versions, git commit
- `logs/*.log`: per-command stdout and stderr, including errors

Upload the generated ZIP from `verification_results/` in the conversation. Previous ZIP files are retained there for comparison. You can override the destination with `--output path/to/result.zip`. Existing ZIP files saved directly in the repository root are not moved automatically. The script uses only the Python standard library itself; project tests still need their normal dependencies.

For a short run:

```bash
python scripts/run_validation.py --profile quick
```

To skip optional native checks:

```bash
python scripts/run_validation.py --skip-native
```

The runner returns nonzero when any executed test fails or times out, **but still produces a ZIP**. Inspect the ZIP before sharing: test output can include local file paths, exception messages, and other diagnostic details. The runner does not intentionally include environment variables, usernames, hostnames, or project source files. This is a diagnostic collector, not a security sanitizer.

New functionality should add its automated verification to the existing test suite or extend this runner with a bounded test command. Do not treat test success as proof that all physics are correct.
