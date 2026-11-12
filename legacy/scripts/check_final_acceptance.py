#!/usr/bin/env python3
"""Lint the frozen System A acceptance contract and approved-evidence registry.

This checks specification integrity and provenance fields, NOT scientific
validity. It never auto-approves a physical phenomenon because pytest passed.
Run from any directory: python scripts/check_final_acceptance.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SPEC_VERSION = "SA-1.0"
DOMAINS = tuple("WMKSFTCOAEGI")
EXPECTED_GATES = tuple(f"{prefix}{number:02d}" for prefix in DOMAINS for number in range(1, 5))
EXPECTED_SCENARIOS = tuple(f"EXP{number:02d}" for number in range(1, 11))
# A frozen digest of section 2 (48 gates) and section 3 (10 scenarios),
# excluding checkbox state. Any requirement-text change requires an
# explicit spec-version revision and review of the corresponding hash.
SPEC_CORE_SHA256 = "59736a2e6a705238c8554f1d45fad7e642ebc56f7fd837d0429f61e24fd7fe4a"
ITEM_LINE = re.compile(r"^- \[([ x])\] \*\*([A-Z]{1,3}\d{2}) · (.+?)\*\*\s*$", re.MULTILINE)
REQUIRED_GATE_FIELDS = ("구현", "정량·물리검증", "통합·완료", "필수 증거", "선행 게이트")
REQUIRED_SCENARIO_FIELDS = ("완료 행동", "연관 게이트", "필수 결과")
REQUIRED_EVIDENCE_TEXT = (
    "item_id", "spec_version", "commit_sha", "report_path", "environment",
    "reviewed_at_utc", "reviewer", "scope_and_limitations", "applicability",
)
REQUIRED_METRIC_FIELDS = ("name", "value", "threshold", "units", "reference")
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")


class AcceptanceError(ValueError):
    pass


def acceptance_core(markdown: str) -> str:
    match = re.search(r"(?ms)^## 2\. 12개 분야 / 48개 최종 게이트\n(.*?)^## 4\. 반드시 남기는", markdown)
    if match is None:
        raise AcceptanceError("missing or rearranged frozen requirements/scenarios")
    return re.sub(r"(?m)^- \[x\]", "- [ ]", match.group(1))


def spec_digest(markdown: str) -> str:
    return hashlib.sha256(acceptance_core(markdown).encode("utf-8")).hexdigest()


def read_checklist(markdown: str, *, require_frozen_digest: bool = True) -> tuple[dict[str, bool], dict[str, bool]]:
    if f"고정 명세 {SPEC_VERSION}" not in markdown:
        raise AcceptanceError("wrong specification version")
    if require_frozen_digest and spec_digest(markdown) != SPEC_CORE_SHA256:
        raise AcceptanceError("frozen requirement text has changed: review a versioned spec amendment")

    matches = list(ITEM_LINE.finditer(markdown))
    ids = [match.group(2) for match in matches]
    expected = list(EXPECTED_GATES) + list(EXPECTED_SCENARIOS)
    if ids != expected:
        duplicates = [code for code, count in Counter(ids).items() if count != 1]
        raise AcceptanceError(f"expected ordered 48 gates + 10 scenarios; duplicate/missing/changed IDs: {duplicates}, actual count={len(ids)}")

    dependencies: dict[str, tuple[str, ...]] = {}
    for index, match in enumerate(matches):
        gate_id = match.group(2)
        end = matches[index + 1].start() if index + 1 < len(matches) else markdown.find("\n## 4.", match.end())
        body = markdown[match.end():end]
        required_fields = REQUIRED_SCENARIO_FIELDS if gate_id.startswith("EXP") else REQUIRED_GATE_FIELDS
        for field in required_fields:
            if not re.search(rf"(?m)^  - \*\*{re.escape(field)}:\*\*\s+\S", body):
                raise AcceptanceError(f"{gate_id}: required acceptance clause missing: {field}")
        if gate_id.startswith("EXP"):
            ref = re.search(r"(?m)^  - \*\*연관 게이트:\*\* (.+)\.$", body)
            if ref is None:
                raise AcceptanceError(f"{gate_id}: missing scenario-to-gate mapping")
            linked = re.findall(r"\b[A-Z]{1,3}\d{2}\b", ref.group(1))
            if not linked or any(code not in EXPECTED_GATES for code in linked):
                raise AcceptanceError(f"{gate_id}: invalid scenario dependency")
            continue
        ref = re.search(r"(?m)^  - \*\*선행 게이트:\*\* (.+)\.$", body)
        if ref is None:
            raise AcceptanceError(f"{gate_id}: malformed dependency clause")
        linked = tuple(re.findall(r"\b[A-Z]{1,3}\d{2}\b", ref.group(1)))
        if (ref.group(1) != "없음" and not linked) or any(code not in EXPECTED_GATES for code in linked):
            raise AcceptanceError(f"{gate_id}: missing/unknown prerequisite")
        if gate_id in linked or len(set(linked)) != len(linked):
            raise AcceptanceError(f"{gate_id}: self/duplicate prerequisite")
        dependencies[gate_id] = linked

    # Prerequisites must form a realizable development graph, not a cycle.
    seen: set[str] = set()
    visiting: set[str] = set()

    def visit(gate_id: str) -> None:
        if gate_id in visiting:
            raise AcceptanceError(f"circular prerequisite involving {gate_id}")
        if gate_id in seen:
            return
        visiting.add(gate_id)
        for predecessor in dependencies[gate_id]:
            visit(predecessor)
        visiting.remove(gate_id)
        seen.add(gate_id)

    for code in EXPECTED_GATES:
        visit(code)

    gates = {m.group(2): m.group(1) == "x" for m in matches[:48]}
    scenarios = {m.group(2): m.group(1) == "x" for m in matches[48:]}
    return gates, scenarios


def validate_evidence_record(item_id: str, item: object) -> None:
    if not isinstance(item, dict):
        raise AcceptanceError(f"{item_id}: evidence must be a JSON object")
    for field in REQUIRED_EVIDENCE_TEXT:
        value = item.get(field)
        if field == "environment":
            if not isinstance(value, dict) or not value or any(not str(v).strip() for v in value.values()):
                raise AcceptanceError(f"{item_id}: invalid environment details")
        elif not isinstance(value, str) or not value.strip():
            raise AcceptanceError(f"{item_id}: missing evidence field '{field}'")
    if item["item_id"] != item_id or item["spec_version"] != SPEC_VERSION:
        raise AcceptanceError(f"{item_id}: ID or spec version mismatch")
    if not SHA_PATTERN.fullmatch(item["commit_sha"]):
        raise AcceptanceError(f"{item_id}: commit_sha must be a full 40-digit git hash")
    try:
        stamp = datetime.fromisoformat(item["reviewed_at_utc"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise AcceptanceError(f"{item_id}: invalid reviewed_at_utc") from exc
    if stamp.tzinfo is None or stamp.utcoffset() != timezone.utc.utcoffset(stamp):
        raise AcceptanceError(f"{item_id}: reviewed_at_utc must include UTC timezone")
    commands = item.get("test_command")
    if not (isinstance(commands, str) and commands.strip() or
            isinstance(commands, list) and commands and all(isinstance(cmd, str) and cmd.strip() for cmd in commands)):
        raise AcceptanceError(f"{item_id}: missing reproducible test_command")
    if not (item.get("ci_run_url") or item.get("artifact_uri")):
        raise AcceptanceError(f"{item_id}: CI link or independently retained artifact URI is required")
    metrics = item.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise AcceptanceError(f"{item_id}: quantitative metric evidence is required")
    for metric in metrics:
        if not isinstance(metric, dict) or any(key not in metric or str(metric[key]).strip() == "" for key in REQUIRED_METRIC_FIELDS):
            raise AcceptanceError(f"{item_id}: incomplete quantitative metric evidence")


def validate(markdown: str, evidence: object, *, require_frozen_digest: bool = True) -> tuple[int, int]:
    gates, scenarios = read_checklist(markdown, require_frozen_digest=require_frozen_digest)
    if not isinstance(evidence, dict) or evidence.get("schema_version") != 1 or evidence.get("spec_version") != SPEC_VERSION:
        raise AcceptanceError("invalid evidence schema or specification version")
    for group, expected, checks in (
        ("accepted_gates", EXPECTED_GATES, gates),
        ("accepted_scenarios", EXPECTED_SCENARIOS, scenarios),
    ):
        accepted = evidence.get(group)
        if not isinstance(accepted, dict):
            raise AcceptanceError(f"invalid evidence group {group}")
        if any(item not in expected for item in accepted):
            raise AcceptanceError(f"{group}: unknown ID")
        if set(accepted) != {item for item, checked in checks.items() if checked}:
            raise AcceptanceError(f"{group}: checkbox state does not match accepted evidence")
        for item_id, item in accepted.items():
            validate_evidence_record(item_id, item)
    return len(evidence["accepted_gates"]), len(evidence["accepted_scenarios"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    md_path = args.root / "docs" / "SYSTEM_A_FINAL_ACCEPTANCE.md"
    evidence_path = args.root / "docs" / "SYSTEM_A_ACCEPTANCE_EVIDENCE.json"
    try:
        markdown = md_path.read_text(encoding="utf-8")
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        approved_gates, approved_scenarios = validate(markdown, evidence)
    except (OSError, json.JSONDecodeError, AcceptanceError) as exc:
        print(f"System A acceptance contract: FAIL — {exc}", file=sys.stderr)
        return 1
    print(f"System A acceptance contract: PASS — {approved_gates}/48 gates approved, "
          f"{approved_scenarios}/10 scenarios approved; {SPEC_VERSION} frozen text verified.")
    if approved_gates != 48 or approved_scenarios != 10:
        print("Project is NOT declared complete; checklist validation is only a schema/integrity check.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
