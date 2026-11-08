"""Progress tracker maps existing tests without claiming final scientific signoff."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PROGRESS = ROOT / "docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md"
FINAL = ROOT / "docs/SYSTEM_A_FINAL_ACCEPTANCE.md"

GATES = [f"{domain}{n:02d}" for domain in "WMKSFTCOAEGI" for n in range(1, 5)]


def test_progress_maps_all_stable_final_gate_ids():
    source = FINAL.read_text(encoding="utf-8")
    progress = PROGRESS.read_text(encoding="utf-8")
    gate_ids = re.findall(r"(?m)^- \[ \] \*\*([A-Z]\d{2}) ·", source)
    progress_ids = re.findall(r"(?m)^\*\*([A-Z]\d{2})\*\* ·", progress)
    assert gate_ids == GATES
    assert progress_ids == GATES


def test_progress_checked_subfeatures_have_repository_test_evidence():
    doc = PROGRESS.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^\*\*([A-Z]\d{2})\*\* ·", doc)
    assert len(sections) == 1 + 2 * len(GATES)
    for index in range(1, len(sections), 2):
        gate_id, body = sections[index:index + 2]
        assert gate_id in GATES
        checked = re.findall(r"(?m)^- \[x\] \*\*부분 구현·검증:", body)
        assert checked, gate_id
        paths = re.findall(r"(tests/test_[a-z0-9_]+\.py)", body)
        assert paths, gate_id
        for path in paths:
            assert (ROOT / path).is_file(), f"{gate_id}: missing {path}"


def test_progress_scenarios_are_not_mistaken_for_approved_final_gates():
    progress = PROGRESS.read_text(encoding="utf-8")
    ids = re.findall(r"(?m)^\| (EXP\d{2}) \|", progress)
    assert ids == [f"EXP{n:02d}" for n in range(1, 11)]
    assert "0/48, 0/10" in progress
