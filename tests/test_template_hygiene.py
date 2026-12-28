from __future__ import annotations

import yaml

from conftest import ROOT
from storylens.checks.blocked_terms import HASH_FILE, load_hashes, scan_path
from storylens.files import repo_files


def test_template_repo_contains_no_blocked_terms():
    hashes = load_hashes(ROOT / HASH_FILE)
    assert len(hashes) >= 10, "blocked-terms list is missing or empty"
    hits = []
    for path in repo_files(ROOT, include_dev=True):
        if path.name != HASH_FILE:
            hits += scan_path(ROOT, path, hashes)
    assert not hits, f"blocked terms found: {hits}"


def test_every_question_has_help_text():
    questions = yaml.safe_load((ROOT / "copier.yml").read_text(encoding="utf-8"))
    missing = [k for k, v in questions.items()
               if not k.startswith("_") and isinstance(v, dict) and v.get("when") is not False and not v.get("help")]
    assert not missing, f"questions without help text: {missing}"


def test_every_core_agent_has_evals_and_an_owner_slot():
    agents = sorted(p.stem for p in (ROOT / "template" / ".storylens" / "agents").glob("*.md"))
    config_template = (ROOT / "template" / "storylens.yaml.jinja").read_text(encoding="utf-8")
    assert agents
    for name in agents:
        assert f"'{name}'" in config_template, f"{name} missing from agent_owners in storylens.yaml.jinja"
        evals = yaml.safe_load((ROOT / "template" / ".storylens" / "evals" / f"{name}.yaml").read_text(encoding="utf-8"))
        assert evals["agent"] == name
        layers = set()
        for case in evals["cases"]:
            assert {"id", "layer", "prompt", "expect"} <= case.keys(), case.get("id")
            layers.add(case["layer"])
        assert {"loading", "retrieval", "reasoning", "handoff", "delivery"} <= layers, f"{name} evals miss layers"
