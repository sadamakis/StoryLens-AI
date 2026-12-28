from __future__ import annotations

import os
import subprocess
import sys
import warnings

import copier
import pytest
import yaml

from conftest import BASE_DATA, render, run_cli

CI_FILES = {
    "github": [".github/workflows/storylens.yml", ".github/PULL_REQUEST_TEMPLATE.md", ".github/CODEOWNERS"],
    "azure_devops": ["azure-pipelines.yml", ".azuredevops/pull_request_template.md"],
    "gitlab": [".gitlab-ci.yml", ".gitlab/merge_request_templates/Default.md", ".gitlab/CODEOWNERS"],
}
AI_FILES = {
    "copilot": [".github/copilot-instructions.md", ".github/agents/sql-reviewer.agent.md"],
    "claude": ["CLAUDE.md", ".claude/agents/sql-reviewer.md"],
    "cursor": [".cursor/rules/storylens.mdc", ".cursor/rules/agent-sql-reviewer.mdc"],
}

# (answers as typed, expected AI tools, expected platforms)
CASES = [
    pytest.param({"git_host": "github", "ai_tools": "copilot, claude", "db_platforms": "sqlserver"},
                 ["copilot", "claude"], ["sqlserver"], id="github-copilot-claude"),
    pytest.param({"git_host": "azure_devops", "ai_tools": "Copilot", "db_platforms": " Snowflake ,DATABRICKS, snowflake",
                  "company_name": 'O\'Brien & "Sons": Data', "domains": "Risk, Risk Ops,  , Fraud/Abuse"},
                 ["copilot"], ["snowflake", "databricks"], id="azure-messy-typing-quoted-names"),
    pytest.param({"git_host": "gitlab", "ai_tools": "claude,cursor", "db_platforms": "postgres, bigquery",
                  "golden_tiers": "Board, Exec, Team, Draft"},
                 ["claude", "cursor"], ["postgres", "bigquery"], id="gitlab-claude-cursor-custom-tiers"),
    pytest.param({"git_host": "none", "ai_tools": "cursor", "db_platforms": "other",
                  "output_notebooks": False, "output_excel": False, "output_powerpoint": False},
                 ["cursor"], ["other"], id="no-host-cursor-no-outputs"),
]


@pytest.mark.parametrize("case, tools, platforms", CASES)
def test_render_matrix(case, tools, platforms, template_src, tmp_path, home, no_git_index_sync):
    repo = render(template_src, tmp_path / "team", **case)
    assert run_cli(repo, home, "scaffold").returncode == 0
    built = run_cli(repo, home, "build")
    assert built.returncode == 0, built.stdout + built.stderr
    files = {p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file()}

    for host, paths in CI_FILES.items():
        for path in paths:
            assert (path in files) == (host == case["git_host"]), path
    for tool, paths in AI_FILES.items():
        for path in paths:
            assert (path in files) == (tool in tools), path
    assert not [d for d in repo.rglob("*") if d.is_dir() and not any(d.iterdir())], "empty folders rendered"

    for path in files:
        if path.endswith((".yml", ".yaml")):
            yaml.safe_load((repo / path).read_text(encoding="utf-8"))

    config = yaml.safe_load((repo / "storylens.yaml").read_text(encoding="utf-8"))
    answers = yaml.safe_load((repo / ".copier-answers.yml").read_text(encoding="utf-8"))
    assert config["company"] == case.get("company_name", "Example Co")
    assert answers["git_host"] == case["git_host"]
    assert not {"platform_list", "tool_list", "is_github", "has_copilot"} & answers.keys(), "computed values saved"
    if "golden_tiers" in case:
        assert config["golden_metrics"]["tiers"] == ["Board", "Exec", "Team", "Draft"]
    if case.get("domains", "").startswith("Risk"):
        assert [d["slug"] for d in config["domains"]] == ["risk", "risk-ops", "fraud-abuse"]

    agent_file = next(repo / p for t in tools for p in AI_FILES[t] if "sql-reviewer" in p)
    agent_text = agent_file.read_text(encoding="utf-8")
    labels = {"sqlserver": "SQL Server", "snowflake": "Snowflake", "databricks": "Databricks",
              "postgres": "PostgreSQL", "bigquery": "Google BigQuery"}
    for platform in platforms:
        if platform in labels:
            assert labels[platform] in agent_text, platform

    agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert ("Jupyter notebook" in agents) == case.get("output_notebooks", True)
    assert ("## Deliverables" in agents) == case.get("output_notebooks", True)

    office_outputs = case.get("output_powerpoint", True) or case.get("output_excel", True)
    assert ((repo / "brand" / "deck.potx").is_file() and (repo / "brand" / "workbook.xlsx").is_file()) == office_outputs
    assert (repo / "brand").exists() == office_outputs
    assert ("skills/deck/SKILL.md" in agents) == case.get("output_powerpoint", True)
    checklist = (repo / "knowledge" / "onboarding.md").read_text(encoding="utf-8")
    assert ("- [ ] 9. Deliverable templates" in checklist) == office_outputs
    assert ("- [ ] 10. Final check" if office_outputs else "- [ ] 9. Final check") in checklist

    result = run_cli(repo, home, "validate", "--strict")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("field, value, message", [
    ("db_platforms", "sqlserver, snowflak", "Not recognised: snowflak"),
    ("db_platforms", " , ", "at least one platform"),
    ("ai_tools", "copilot, chatgpt", "Not recognised: chatgpt"),
])
def test_typed_answers_are_checked(field, value, message, template_src, tmp_path, no_git_index_sync):
    with warnings.catch_warnings(), pytest.raises(ValueError, match=message):
        warnings.simplefilter("ignore")
        copier.run_copy(str(template_src), str(tmp_path / "team"), data={**BASE_DATA, field: value},
                        defaults=True, quiet=True)


def test_validate_fails_before_scaffold(template_src, tmp_path, home, no_git_index_sync):
    repo = render(template_src, tmp_path / "team")
    result = run_cli(repo, home, "validate")
    assert result.returncode == 1
    assert "run `storylens scaffold`" in result.stdout


def test_register_machine_links_personal_preferences_into_the_repo(template_src, tmp_path, home, no_git_index_sync):
    repo = render(template_src, tmp_path / "team")
    old_vscode_link = home / "vscode" / "User" / "prompts" / "storylens-personal.instructions.md"
    old_vscode_link.parent.mkdir(parents=True)
    old_vscode_link.write_text("from an earlier version", encoding="utf-8")

    venv = tmp_path / "venv"
    first = run_cli(repo, home, "register-machine", "--venv", str(venv))
    assert first.returncode == 0, first.stderr
    personal = home / "personal.md"
    linked = repo / ".storylens-local" / "personal.md"
    assert personal.is_file() and linked.is_file() and os.path.samefile(linked, personal)
    assert not old_vscode_link.exists(), "earlier VS Code-wide link should be removed"
    assert ".storylens-local/" in (repo / ".gitignore").read_text(encoding="utf-8")

    personal.write_text("my preferences", encoding="utf-8")
    assert linked.read_text(encoding="utf-8") == "my preferences"
    second = run_cli(repo, home, "register-machine")
    assert "read your preferences" in second.stdout and personal.read_text(encoding="utf-8") == "my preferences"

    local = yaml.safe_load((home / "local.yaml").read_text(encoding="utf-8"))
    assert local["repos"][str(repo.resolve())]["venv"] == str(venv.resolve())
    assert "OK    Agents in this repo read your preferences" in run_cli(repo, home, "doctor").stdout
    assert "OK    Agents can run StoryLens" in run_cli(repo, home, "doctor").stdout

    launcher = repo / ".storylens-local" / ("storylens.cmd" if sys.platform == "win32" else "storylens")
    env = {**os.environ, "PYTHONPATH": str(repo / "tools" / "storylens" / "src"), "STORYLENS_HOME": str(home)}
    ran = subprocess.run([str(launcher), "--version"], cwd=repo, env=env, capture_output=True, text=True)
    assert ran.returncode == 0 and "storylens" in ran.stdout, ran.stdout + ran.stderr
    py_launcher = repo / ".storylens-local" / ("python.cmd" if sys.platform == "win32" else "python")
    ran = subprocess.run([str(py_launcher), "-c", "print(6*7)"], cwd=repo, capture_output=True, text=True)
    assert ran.returncode == 0 and "42" in ran.stdout, ran.stdout + ran.stderr
    assert run_cli(repo, home, "scaffold").returncode == 0
    assert run_cli(repo, home, "build").returncode == 0
    assert run_cli(repo, home, "validate", "--strict").returncode == 0, "personal file must not be validated"

    linked.unlink()
    assert "can't see your preferences" in run_cli(repo, home, "doctor").stdout