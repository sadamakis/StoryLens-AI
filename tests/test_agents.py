from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from storylens.agents import MARKER, build, contract_problems, discover
from storylens.checks import validate
from storylens.config import Repo

CONFIG = """\
company: "Example Co"
team: "Insights"
domains:
  - name: "Sales"
    slug: "sales"
agent_owners:
  helper: "Owner"
"""

AGENT = """\
---
name: helper
display_name: Helper
description: "Use when: testing. Does: helps."
tools: [read, search, edit]
platform_context: .storylens/skills/x/{platform}.md
---

# Helper

## Job
Help.

## Triggers
- "help"

## Out of scope
- Everything else.

## Sources
1. `knowledge/team.md`

## Workflow
1. Read.

## Output
Evidence section.

## Stop rules
- Stop when unsure.
"""


@pytest.fixture
def repo(tmp_path) -> Path:
    (tmp_path / "storylens.yaml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / ".copier-answers.yml").write_text(
        "ai_tools: [copilot, claude, cursor]\ndb_platforms: [snowflake, bigquery]\n", encoding="utf-8")
    (tmp_path / "knowledge" / "domains" / "sales").mkdir(parents=True)
    (tmp_path / "knowledge" / "team.md").write_text("# Team\n", encoding="utf-8")
    (tmp_path / ".storylens" / "skills" / "x").mkdir(parents=True)
    (tmp_path / ".storylens" / "skills" / "x" / "snowflake.md").write_text("# rules\n", encoding="utf-8")
    write_agent(tmp_path, AGENT)
    return tmp_path


def write_agent(root: Path, text: str, folder: str = ".storylens/agents", name: str = "helper") -> Path:
    path = root / folder / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return yaml.safe_load(text.split("---\n")[1])


def problems(root: Path, level: str = "error") -> list[str]:
    repo = Repo.load(root)
    agents, load_problems = discover(repo)
    found = list(load_problems) if level == "error" else []
    for agent in agents:
        found += [m for lvl, m in contract_problems(repo, agent) if lvl == level]
    return found


def test_build_generates_each_selected_tool_with_translated_tools(repo):
    result = build(Repo.load(repo))
    assert {p.as_posix() for p in result.written} == {
        ".github/agents/helper.agent.md", ".claude/agents/helper.md", ".cursor/rules/agent-helper.mdc"}

    copilot = front_matter(repo / ".github/agents/helper.agent.md")
    claude = front_matter(repo / ".claude/agents/helper.md")
    cursor = front_matter(repo / ".cursor/rules/agent-helper.mdc")
    assert copilot == {"name": "Helper", "description": "Use when: testing. Does: helps.",
                       "tools": ["read", "search", "edit"]}
    assert claude["name"] == "helper" and claude["tools"] == "Read, Grep, Glob, Edit, Write"
    assert cursor["alwaysApply"] is False and cursor["description"].startswith("Helper. Use when")
    assert MARKER in (repo / ".claude/agents/helper.md").read_text(encoding="utf-8")


def test_build_lists_platform_files_and_missing_platforms(repo):
    build(Repo.load(repo))
    text = (repo / ".github/agents/helper.agent.md").read_text(encoding="utf-8")
    assert "- Team: Insights at Example Co." in text
    assert "- Database platforms: Snowflake, Google BigQuery" in text
    assert "Snowflake: `.storylens/skills/x/snowflake.md`" in text
    assert "No platform-specific rules yet for: Google BigQuery" in text


def test_override_is_added_and_takes_precedence(repo):
    (repo / "overrides").mkdir()
    (repo / "overrides" / "helper.md").write_text("Always use NOLOCK on the reporting server.\n", encoding="utf-8")
    build(Repo.load(repo))
    text = (repo / ".claude/agents/helper.md").read_text(encoding="utf-8")
    assert "## Team additions" in text and "take precedence" in text
    assert text.rstrip().endswith("Always use NOLOCK on the reporting server.")


def test_check_detects_drift_and_build_fixes_it(repo):
    build(Repo.load(repo))
    assert not build(Repo.load(repo), check=True).changed
    write_agent(repo, AGENT.replace("Help.", "Help faster."))
    drift = build(Repo.load(repo), check=True)
    assert len(drift.written) == 3
    assert "Help faster." not in (repo / ".claude/agents/helper.md").read_text(encoding="utf-8")
    build(Repo.load(repo))
    assert not build(Repo.load(repo), check=True).changed


def test_crlf_checkout_is_not_drift(repo):
    build(Repo.load(repo))
    path = repo / ".claude/agents/helper.md"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert not build(Repo.load(repo), check=True).changed


def test_stale_generated_files_are_removed_but_hand_written_files_are_kept(repo):
    build(Repo.load(repo))
    hand_written = repo / ".github/agents/mine.agent.md"
    hand_written.write_text("---\nname: mine\n---\nmine\n", encoding="utf-8")
    (repo / ".copier-answers.yml").write_text("ai_tools: [claude]\ndb_platforms: [snowflake]\n", encoding="utf-8")
    result = build(Repo.load(repo))
    assert {p.as_posix() for p in result.removed} == {".github/agents/helper.agent.md", ".cursor/rules/agent-helper.mdc"}
    assert hand_written.exists() and (repo / ".claude/agents/helper.md").exists()


def test_agent_with_contract_errors_keeps_its_last_good_files(repo):
    build(Repo.load(repo))
    write_agent(repo, AGENT.replace("## Stop rules\n- Stop when unsure.\n", ""))
    result = build(Repo.load(repo))
    assert result.problems and not result.removed
    assert (repo / ".claude/agents/helper.md").exists()


def test_valid_agent_has_no_problems(repo):
    assert problems(repo) == [] and problems(repo, "warning") == []


@pytest.mark.parametrize("change, expected", [
    (("## Stop rules\n- Stop when unsure.\n", ""), "missing `## Stop rules`"),
    (('description: "Use when: testing. Does: helps."', 'description: "Helps."'), "Use when"),
    (("tools: [read, search, edit]", "tools: [read, telepathy]"), "unknown tools"),
    (("1. `knowledge/team.md`", "1. `knowledge/missing.md`"), "does not exist"),
    (("1. `knowledge/team.md`", "1. [team](../../knowledge/team.md)"), "not markdown links"),
    (("name: helper", "name: Helper_Agent"), "lowercase"),
    (("platform_context: .storylens/skills/x/{platform}.md", "platform_context: rules.md"), "{platform}"),
])
def test_contract_errors(repo, change, expected):
    write_agent(repo, AGENT.replace(*change))
    assert any(expected in p for p in problems(repo)), problems(repo)


def test_file_name_must_match_agent_name(repo):
    (repo / ".storylens" / "agents" / "helper.md").unlink()
    write_agent(repo, AGENT, name="other")
    assert any("file name must match" in p for p in problems(repo))


def test_team_agent_cannot_reuse_a_core_name(repo):
    write_agent(repo, AGENT, folder="agents")
    assert any("already used" in p and "overrides/helper.md" in p for p in problems(repo))


def test_missing_owner_is_a_warning(repo):
    (repo / "storylens.yaml").write_text(CONFIG.replace('  helper: "Owner"\n', ""), encoding="utf-8")
    assert problems(repo) == []
    assert any("agent_owners" in w for w in problems(repo, "warning"))


def test_validate_reports_out_of_date_adapters(repo):
    findings, _ = validate(Repo.load(repo), only=["agents"])
    assert any("run `storylens build`" in f.message for f in findings)
    build(Repo.load(repo))
    findings, _ = validate(Repo.load(repo), only=["agents"])
    assert findings == []


PER_DOMAIN = AGENT.replace("name: helper\n", 'name: analyst\nper_domain: true\n'
                           'generated_name: "[[DOMAIN_SLUG]]-analyst"\n') \
    .replace("display_name: Helper", 'display_name: "[[DOMAIN_NAME]] Analyst"') \
    .replace("1. `knowledge/team.md`", "1. `knowledge/domains/[[DOMAIN_SLUG]]/`") \
    .replace("## Job\nHelp.", "## Job\nAnswer [[DOMAIN_NAME]] questions.")


def test_per_domain_agent_is_generated_for_each_domain(repo):
    (repo / "storylens.yaml").write_text(CONFIG.replace(
        'agent_owners:', '  - name: "Customer Success"\n    slug: "customer-success"\nagent_owners:\n  analyst: "Owner"'),
        encoding="utf-8")
    (repo / "knowledge" / "domains" / "customer-success").mkdir()
    write_agent(repo, PER_DOMAIN, name="analyst")
    (repo / "overrides").mkdir()
    (repo / "overrides" / "analyst.md").write_text("All domains: use fiscal quarters.\n", encoding="utf-8")
    (repo / "overrides" / "sales-analyst.md").write_text("Sales only: exclude partners.\n", encoding="utf-8")
    assert problems(repo) == [] and problems(repo, "warning") == []

    build(Repo.load(repo))
    sales = (repo / ".claude/agents/sales-analyst.md").read_text(encoding="utf-8")
    cs = (repo / ".claude/agents/customer-success-analyst.md").read_text(encoding="utf-8")
    assert front_matter(repo / ".github/agents/sales-analyst.agent.md")["name"] == "Sales Analyst"
    assert "Answer Sales questions." in sales and "`knowledge/domains/sales/`" in sales and "[[" not in sales
    assert "Customer Success (`customer-success-analyst`)" in sales
    assert "use fiscal quarters" in sales and "exclude partners" in sales
    assert "use fiscal quarters" in cs and "exclude partners" not in cs

    (repo / "storylens.yaml").write_text(CONFIG.replace('agent_owners:', 'agent_owners:\n  analyst: "Owner"'),
                                         encoding="utf-8")
    result = build(Repo.load(repo))
    assert ".claude/agents/customer-success-analyst.md" in {p.as_posix() for p in result.removed}


def test_per_domain_agent_reports_missing_domain_folder(repo):
    (repo / "storylens.yaml").write_text(CONFIG.replace(
        'agent_owners:', '  - name: "Finance"\n    slug: "finance"\nagent_owners:\n  analyst: "Owner"'), encoding="utf-8")
    write_agent(repo, PER_DOMAIN, name="analyst")
    findings, _ = validate(Repo.load(repo), only=["agents"])
    assert any("knowledge/domains/finance/" in f.message and "Finance domain" in f.message for f in findings)


@pytest.mark.parametrize("size, contents, warned", [(20_000, False, True), (20_000, True, False), (500, False, False)])
def test_large_knowledge_files_need_a_contents_list(repo, size, contents, warned):
    head = "# Gotchas\n\n" + ("## Contents\n1. A\n\n" if contents else "")
    (repo / "knowledge" / "gotchas.md").write_text(head + "x" * size, encoding="utf-8")
    findings, _ = validate(Repo.load(repo), only=["large-files"])
    assert bool(findings) is warned
