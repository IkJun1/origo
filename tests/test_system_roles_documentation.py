"""Regression: every new AI session must use the user-corrected A/B/C ownership.

The SA-1.0 frozen acceptance core is retained byte-for-byte to preserve
its separately audited immutable requirements digest. Its heading erratum
is authoritative for the historical B/C labels in the frozen core.
"""
from pathlib import Path
import importlib.util

ROOT=Path(__file__).resolve().parents[1]

def read(path):
    return (ROOT/path).read_text(encoding="utf-8")

def test_canonical_agent_document_routes_world_body_intelligence_correctly():
    text=read("AGENTS.md")
    assert "| **B — Human Body** |" in text
    assert "| **C — Human Intelligence** |" in text
    assert "**A(Artificial World) → B(Human Body) → C(Human Intelligence)**" in text
    assert "C의 운동 명령은 B의 신체 구동을 거쳐 A" in text
    assert "| **B — Developmental Intelligence** |" not in text
    assert "| **C — Human Body System** |" not in text

def test_current_overview_and_architecture_use_correct_owners():
    readme=read("README.md")
    architecture=read("docs/ARCHITECTURE.md")
    status=read("docs/STATUS.md")
    assert "**System B = Human Body" in readme
    assert "**System C = Human Intelligence" in readme
    assert "**System B = Human Body**" in architecture
    assert "**System C = Human Intelligence**" in architecture
    assert "System B 인간 근골격/감각기관" in status
    assert "System C 인간 지능·학습 모델" in status

def test_locked_sa_1_0_manifest_has_role_erratum_without_changing_requirements():
    source=read("docs/SYSTEM_A_FINAL_ACCEPTANCE.md")
    assert "**B=Human Body**" in source
    assert "**C=Human Intelligence**" in source
    assert "**System B 인간 신체 / System C 인간 지능 경계**" in source
    assert "**외부 System B 또는 표준 물리 액추에이터**" in source
    spec=importlib.util.spec_from_file_location(
        "sa_contract", ROOT/"scripts"/"check_final_acceptance.py")
    assert spec is not None and spec.loader is not None
    checker=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    assert checker.spec_digest(source)==checker.SPEC_CORE_SHA256
    gates,scenarios=checker.read_checklist(source)
    assert len(gates)==48 and len(scenarios)==10
