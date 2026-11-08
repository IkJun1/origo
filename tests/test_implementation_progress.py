"""Progress tracker lists real existing tests and never substitutes final approval."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PROGRESS = ROOT / "docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md"
FINAL = ROOT / "docs/SYSTEM_A_FINAL_ACCEPTANCE.md"


def test_progress_maps_all_stable_final_gate_ids():
    source = FINAL.read_text(encoding="utf-8")
    progress = PROGRESS.read_text(encoding="utf-8")
    gate_ids = re.findall(r"^- \\[ \\] \\*\\*([A-Z]\\d{2}) ·", source, re.MULTILINE)
    progress_ids = re.findall(r"^\\*\\*([A-Z]\\d{2})\\*\\* ·", progress, re.MULTILINE)
    assert len(gate_ids) == len(progress_ids) == 48
    assert gate_ids == progress_ids
    assert len(set(progress_ids)) == 48


def test_progress_checked_subfeatures_have_repository_test_evidence():
    doc = PROGRESS.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^\\*\\*([A-Z]\\d{2})\\*\\* ·", doc)
    assert len(sections) == 1 + 2 * 48
    for index in range(1, len(sections), 2):
        gate_id, body = sections[index:index+2]
        body = body.split("\\n### ", 1)[0].split("\\n## ", 1)[0]
        checked = re.findall(r"(?m)^- \\[x\\] \\*\\*부분 구현·검증:", body)
        assert len(checked) >= 1, gate_id
        paths = re.findall(r"`(tests/test_[a-z0-9_]+\\.py)`", body)
        assert paths, gate_id
        for path in paths:
            assert (ROOT / path).is_file(), f"{gate_id}: missing {path}"


def test_progress_scenarios_are_not_mistaken_for_approved_final_gates():
    progress = PROGRESS.read_text(encoding="utf-8")
    ids = re.findall(r"^\\| (EXP\\d{2}) \\|", progress, re.MULTILINE)
    assert ids == [f"EXP{n:02d}" for n in range(1, 11)]
    assert "0/48, 0/10" in progress
