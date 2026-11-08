"""Acceptance-checklist structure, frozen scope and evidence policy tests."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts" / "check_final_acceptance.py"
spec = importlib.util.spec_from_file_location("systema_acceptance_checker", MODULE)
checker = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(checker)
MARKDOWN = (ROOT / "docs" / "SYSTEM_A_FINAL_ACCEPTANCE.md").read_text(encoding="utf-8")
REGISTRY = json.loads((ROOT / "docs" / "SYSTEM_A_ACCEPTANCE_EVIDENCE.json").read_text(encoding="utf-8"))


def evidence_for(item_id: str) -> dict:
    return {
        "item_id": item_id,
        "spec_version": "SA-1.0",
        "commit_sha": "a" * 40,
        "test_command": ["python -m pytest tests/test_final_acceptance_contract.py"],
        "ci_run_url": "https://github.com/example/simulation/actions/runs/111",
        "report_path": "reports/approved-gate-benchmark.json",
        "environment": {"os": "Linux", "hardware": "CPU reference", "python": "3.13"},
        "reviewed_at_utc": "2026-11-08T12:00:00Z",
        "reviewer": "independent-review",
        "scope_and_limitations": "Representative supported benchmark only",
        "applicability": "Specified benchmark geometry, material, timestep and boundary conditions",
        "metrics": [{"name": "conservation_relative_error", "value": 1e-10,
                     "threshold": "<=1e-8", "units": "dimensionless", "reference": "closed isolated analytic balance"}],
    }


def test_current_canonical_checklist_has_48_distinct_gates_10_experiments_and_valid_graph():
    gates, experiments = checker.read_checklist(MARKDOWN)
    assert len(gates) == 48
    assert len(experiments) == 10
    assert not any(gates.values())
    assert not any(experiments.values())
    assert checker.validate(MARKDOWN, REGISTRY) == (0, 0)


def test_checkbox_toggle_preserves_frozen_acceptance_requirements_hash():
    updated = MARKDOWN.replace("- [ ] **W01", "- [x] **W01", 1)
    assert updated != MARKDOWN
    assert checker.spec_digest(updated) == checker.SPEC_CORE_SHA256
    gates, _ = checker.read_checklist(updated)
    assert gates["W01"]


def test_changed_physical_requirement_cannot_silently_pass():
    corrupted = MARKDOWN.replace("동일한 지형 상태", "각기 다른 지형 상태", 1)
    with pytest.raises(checker.AcceptanceError, match="frozen requirement text"):
        checker.read_checklist(corrupted)


def test_unapproved_checkbox_is_not_accepted_without_registry_evidence():
    updated = MARKDOWN.replace("- [ ] **W01", "- [x] **W01", 1)
    with pytest.raises(checker.AcceptanceError, match="checkbox state"):
        checker.validate(updated, REGISTRY)


def test_valid_record_could_approve_one_gate_without_redefining_goal():
    updated = MARKDOWN.replace("- [ ] **W01", "- [x] **W01", 1)
    evidence = copy.deepcopy(REGISTRY)
    evidence["accepted_gates"]["W01"] = evidence_for("W01")
    assert checker.validate(updated, evidence) == (1, 0)


def test_incomplete_evidence_rejected_even_when_checkbox_is_checked():
    updated = MARKDOWN.replace("- [ ] **W01", "- [x] **W01", 1)
    evidence = copy.deepcopy(REGISTRY)
    record = evidence_for("W01")
    record.pop("metrics")
    evidence["accepted_gates"]["W01"] = record
    with pytest.raises(checker.AcceptanceError, match="quantitative metric"):
        checker.validate(updated, evidence)


def test_scenario_approval_also_requires_independent_proof():
    updated = MARKDOWN.replace("- [ ] **EXP01", "- [x] **EXP01", 1)
    evidence = copy.deepcopy(REGISTRY)
    with pytest.raises(checker.AcceptanceError, match="checkbox state"):
        checker.validate(updated, evidence)
    evidence["accepted_scenarios"]["EXP01"] = evidence_for("EXP01")
    assert checker.validate(updated, evidence) == (0, 1)


def test_missing_requirement_id_rejected_even_if_all_tests_currently_pass():
    corrupted = MARKDOWN.replace("- [ ] **W03", "- [ ] **W13", 1)
    with pytest.raises(checker.AcceptanceError, match="48 gates"):
        checker.read_checklist(corrupted, require_frozen_digest=False)


def test_dependencies_cannot_be_circular():
    # I02 is deliberately an early interface gate. O04 depends on I02.
    corrupted = MARKDOWN.replace("  - **선행 게이트:** W03.\n\n- [ ] **I03", "  - **선행 게이트:** W03, O04.\n\n- [ ] **I03", 1)
    assert corrupted != MARKDOWN
    with pytest.raises(checker.AcceptanceError, match="circular prerequisite"):
        checker.read_checklist(corrupted, require_frozen_digest=False)


def test_metric_evidence_requires_reference_threshold_and_units():
    record = evidence_for("W01")
    record["metrics"][0].pop("reference")
    with pytest.raises(checker.AcceptanceError, match="quantitative metric"):
        checker.validate_evidence_record("W01", record)
