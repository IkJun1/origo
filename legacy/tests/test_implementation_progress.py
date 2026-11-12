"""Progress checklist maps existing tests without claiming final scientific signoff."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
PROGRESS = ROOT / "docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md"
FINAL = ROOT / "docs/SYSTEM_A_FINAL_ACCEPTANCE.md"
EVIDENCE = ROOT / "docs/SYSTEM_A_ACCEPTANCE_EVIDENCE.json"

GATES = [f"{domain}{n:02d}" for domain in "WMKSFTCOAEGI" for n in range(1, 5)]
SCENARIOS = [f"EXP{n:02d}" for n in range(1, 11)]
EVIDENCE_PATH = re.compile(r"((?:tests|scripts)/[A-Za-z0-9_]+\.(?:py|js))")


def _sections(doc):
    parts = re.split(r"(?m)^\*\*([A-Z]+\d{2})\*\* ·", doc)
    return dict(zip(parts[1::2], parts[2::2]))


def test_progress_maps_all_stable_final_gate_ids():
    source = FINAL.read_text(encoding="utf-8")
    gate_ids = re.findall(r"(?m)^- \[ \] \*\*([A-Z]\d{2}) ·", source)
    progress_ids = re.findall(r"(?m)^\*\*([A-Z]+\d{2})\*\* ·", PROGRESS.read_text(encoding="utf-8"))
    assert gate_ids == GATES
    assert progress_ids == GATES + SCENARIOS


def test_every_checked_item_cites_existing_repository_evidence():
    for item_id, body in _sections(PROGRESS.read_text(encoding="utf-8")).items():
        for line in re.findall(r"(?m)^- \[x\] .*$", body):
            paths = EVIDENCE_PATH.findall(line)
            assert paths, f"{item_id}: checked item without test/script path: {line}"
            for path in paths:
                assert (ROOT / path).is_file(), f"{item_id}: missing {path}"


def test_unapproved_items_keep_open_work_and_approval_count_is_not_inflated():
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    approved = set(evidence["accepted_gates"]) | set(evidence["accepted_scenarios"])
    doc = PROGRESS.read_text(encoding="utf-8")
    for item_id, body in _sections(doc).items():
        if item_id not in approved:
            assert re.search(r"(?m)^- \[ \] ", body), f"{item_id}: unapproved but no open item"
    count = f"{len(evidence['accepted_gates'])}/48, {len(evidence['accepted_scenarios'])}/10"
    assert f"정식 승인: {count}" in doc
