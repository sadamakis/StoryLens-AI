from __future__ import annotations

import shutil

import yaml

from conftest import git, render, run_cli


def _append(path, text):
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _change_core(template):
    _append(template / "template" / ".storylens" / "docs" / "review.md", "\nNEW CORE RULE\n")
    _append(template / "template" / "knowledge" / "team.md.jinja", "\nNEW TEMPLATE TEXT\n")
    agent = template / "template" / ".storylens" / "agents" / "sql-reviewer.md"
    agent.write_text(agent.read_text(encoding="utf-8").replace(
        "## Stop rules\n", "## Stop rules\n\n- NEW AGENT RULE.\n"), encoding="utf-8")


TABLE = """\
## Table: dbo.orders
**Purpose:** One row per order.
**Grain:** one row per order
**Table type:** event/transaction

| Column | Type | Business meaning | Valid values / notes |
|--------|------|------------------|----------------------|
| order_id | int | Order identifier | unique |

**Join keys:** customer_id -> dbo.customers.customer_id
**Common filters:** none
**Gotchas:** none

```sql
SELECT order_id FROM dbo.orders;
```

**Last validated:** 2099-01-01 by Test
"""


def _add_team_content(team):
    _append(team / "knowledge" / "team.md", "\nTEAM-OWNED EDIT\n")
    table = team / "data-dictionaries" / "warehouse" / "sales" / "dbo" / "orders.md"
    table.parent.mkdir(parents=True)
    table.write_text(TABLE, encoding="utf-8")
    return table


def _assert_updated_and_team_kept(team, table):
    assert "NEW CORE RULE" in (team / ".storylens" / "docs" / "review.md").read_text(encoding="utf-8")
    team_text = (team / "knowledge" / "team.md").read_text(encoding="utf-8")
    assert "TEAM-OWNED EDIT" in team_text and "NEW TEMPLATE TEXT" not in team_text
    assert table.read_text(encoding="utf-8") == TABLE
    assert "NEW AGENT RULE" in (team / ".github" / "agents" / "sql-reviewer.agent.md").read_text(encoding="utf-8")
    assert (team / ".storylens-local" / "personal.md").is_file(), "update should link personal preferences"


def test_update_merges_when_template_and_team_are_in_git(template_src, tmp_path, home):
    template = tmp_path / "template"
    shutil.copytree(template_src, template)
    git(template, "init", "-q", "-b", "main")
    git(template, "add", "-A")
    git(template, "commit", "-q", "-m", "v0.1.0")
    git(template, "tag", "v0.1.0")

    team = render(template, tmp_path / "team", vcs_ref="v0.1.0")
    assert run_cli(team, home, "scaffold").returncode == 0
    assert run_cli(team, home, "build").returncode == 0
    table = _add_team_content(team)
    git(team, "init", "-q", "-b", "main")
    git(team, "add", "-A")
    git(team, "commit", "-q", "-m", "initial")

    _change_core(template)
    git(template, "commit", "-q", "-am", "v0.2.0")
    git(template, "tag", "v0.2.0")

    result = run_cli(team, home, "update", "--vcs-ref", "v0.2.0")
    assert result.returncode == 0, result.stdout + "\n--- stderr ---\n" + result.stderr
    assert "Method:   merge" in result.stdout and "PASSED" in result.stdout
    _assert_updated_and_team_kept(team, table)
    assert yaml.safe_load((team / ".copier-answers.yml").read_text(encoding="utf-8"))["_commit"] == "v0.2.0"


def test_update_replaces_from_a_plain_folder_and_can_switch_template_location(
        template_src, tmp_path, home, no_git_index_sync):
    first = tmp_path / "first-location"
    shutil.copytree(template_src, first)
    team = render(first, tmp_path / "team")
    assert run_cli(team, home, "scaffold").returncode == 0
    assert run_cli(team, home, "build").returncode == 0
    table = _add_team_content(team)

    refused = run_cli(team, home, "update")
    assert refused.returncode == 1 and "--yes" in refused.stdout

    moved = tmp_path / "moved-location"
    shutil.copytree(first, moved)
    _change_core(moved)
    result = run_cli(team, home, "update", "--yes", "--template", str(moved))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Method:   replace" in result.stdout and "PASSED" in result.stdout
    _assert_updated_and_team_kept(team, table)
    assert yaml.safe_load((team / ".copier-answers.yml").read_text(encoding="utf-8"))["_src_path"] == str(moved)


def test_update_refuses_when_there_are_unsaved_changes(template_src, tmp_path, home, no_git_index_sync):
    team = render(template_src, tmp_path / "team")
    git(team, "init", "-q", "-b", "main")
    git(team, "add", "-A")
    git(team, "commit", "-q", "-m", "initial")
    _append(team / "knowledge" / "team.md", "\nunsaved\n")

    result = run_cli(team, home, "update")
    assert result.returncode == 1 and "unsaved changes" in result.stdout
    assert "unsaved" in (team / "knowledge" / "team.md").read_text(encoding="utf-8")


def test_older_list_answers_are_converted_to_typed_text(tmp_path):
    from storylens.config import Repo
    from storylens.update import convert_list_answers

    (tmp_path / "storylens.yaml").write_text("company: X\n", encoding="utf-8")
    (tmp_path / ".copier-answers.yml").write_text(
        "# header\n_src_path: C:\\tpl\nai_tools: [copilot, claude]\ncompany_name: Acme\n"
        "db_platforms:\n- sqlserver\n- snowflake\ndefault_branch: main\n", encoding="utf-8")
    assert convert_list_answers(Repo.load(tmp_path)) == ["db_platforms", "ai_tools"]
    text = (tmp_path / ".copier-answers.yml").read_text(encoding="utf-8")
    answers = yaml.safe_load(text)
    assert answers["db_platforms"] == "sqlserver, snowflake" and answers["ai_tools"] == "copilot, claude"
    assert answers["company_name"] == "Acme" and answers["default_branch"] == "main"
    assert text.startswith("# header\n") and "\n\n" not in text
    assert Repo.load(tmp_path).platforms == ["sqlserver", "snowflake"]
    assert convert_list_answers(Repo.load(tmp_path)) == []

def test_update_tidies_stale_storylens_comments_but_keeps_team_text(tmp_path):
    from storylens.config import Repo
    from storylens.update import tidy_team_files

    config = tmp_path / "storylens.yaml"
    config.write_text("# NEVER put passwords, tokens or keys in this file. Each person stores their own credentials in\n"
                      "# their operating system's keyring (`storylens secrets set <connection>`), or uses single sign-on.\n"
                      "company: X\n# Team note: keep me\n# Platforms selected at deployment: sqlserver\n"
                      "# Database connections — added by the setup agent (/onboard, /add-database).\nconnections: []\n"
                      '#  - name: warehouse            # short name used in code: storylens.db.connect("warehouse")\n',
                      encoding="utf-8")
    assert tidy_team_files(Repo.load(tmp_path)) == ["Updated outdated StoryLens comments in storylens.yaml"]
    assert config.read_text(encoding="utf-8") == (
        "# NEVER put passwords, tokens or keys in this file. Each person signs in with their own credentials,\n"
        "# in their own tools.\n"
        "company: X\n# Team note: keep me\n"
        "# Database connections — added by the StoryLens Setup agent, or by hand.\nconnections: []\n"
        "#  - name: warehouse            # short name; table files live in data-dictionaries/<name>/\n")
    assert tidy_team_files(Repo.load(tmp_path)) == []