from __future__ import annotations

import json
import shutil
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from conftest import run_cli
from storylens.checks import validate
from storylens.checks.blocked_terms import term_hash
from storylens.config import Repo
from storylens.scaffold import add_domain

TODAY = date.today().isoformat()

CONFIG = """\
# team config
company: "Example Co"
team: "Insights"
domains:
  - name: "Sales"
    slug: "sales"   # keep this comment

connections: []
golden_metrics:
  tiers: ["Gold", "Silver", "Bronze"]
  missing_label: "Missing"
validation:
  staleness_days: 180
"""

GOOD_TABLE = f"""\
## Table: sales.orders
**Purpose:** One row per customer order.
**Grain:** one row per order
**Table type:** event/transaction

| Column | Type | Business meaning | Valid values / notes |
|--------|------|------------------|----------------------|
| order_id | int | Order identifier | unique |

**Join keys:** customer_id → sales.customers.customer_id
**Common filters:** status <> 'test'
**Gotchas:** refunds are separate rows

```sql
SELECT order_id FROM sales.orders;
```

**Last validated:** {TODAY} by Analyst
"""


def canonical(value: str, tier: str = "Gold", as_of: str = "2026-11-30", owner: str = "Analyst") -> str:
    return f"""\
# Churn rate — canonical cheat sheet

> **Status:** Approved | **Owner:** {owner} | **Golden tier:** {tier} | **Last tied out:** {TODAY}

## Cheat sheet
- **Formula:** churned ÷ active at start.

## Golden metrics — you have the right numbers if…

| Metric | Segment | Period | Golden value | Tier | Source | Data as of |
|--------|---------|--------|--------------|------|--------|------------|
| Churn rate | Total | Oct-2026 | {value} | {tier} | [Exec review](https://example.com/r) | {as_of} |

## Reference implementation
- **Full SQL:** [`sql/churn.sql`](sql/churn.sql)
- **Implemented in:** [Exec review](https://example.com/r)
"""


FEEDBACK = """\
# Wrong join key for orders

**Logged by:** Analyst
**Date:** 2026-12-01
**Status:** 🆕 New

## What the assistant got wrong
- Joined on order_no.

## Correct answer
- Join on order_id.

## Suggested fix location
data-dictionaries/warehouse/sales/orders.md

## Confidence
High
"""


@pytest.fixture
def repo(tmp_path) -> Path:
    (tmp_path / "storylens.yaml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "knowledge" / "domains" / "sales").mkdir(parents=True)
    return tmp_path


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def findings(root: Path, check: str):
    parent = {"golden-metrics": "canonical-query", "domains": "config"}.get(check, check)
    result, _ = validate(Repo.load(root), only=[parent])
    return [f for f in result if f.check == check]


def messages(root: Path, check: str, level: str = "error") -> list[str]:
    return [f.message for f in findings(root, check) if f.level == level]


def test_unfilled_template_placeholders_are_reported_only_on_request(repo):
    write(repo, "knowledge/domains/sales/business-rules.md",
          "# Sales\n<!-- comment <name> -->\nActive: `status <> 'x'` and `<code>`\n"
          "See [file](<my file.md>) and <https://example.com>.\n```sql\nSELECT '<v>'\n```\n"
          "Scope: <e.g. exclude test accounts>\nCredit: <name>\n")
    write(repo, "OWNERS.md", "| Area | Owner |\n|---|---|\n| Queries | Analyst |\n")
    write(repo, "agents/README.md", "Template: <agent name>\n")
    found = findings(repo, "placeholders")
    assert [(f.path, f.line) for f in found] == [("knowledge/domains/sales/business-rules.md", 8)]
    assert "<e.g. exclude test accounts> (and 1 more)" in found[0].message
    default, _ = validate(Repo.load(repo))
    assert not [f for f in default if f.check == "placeholders"]


# ── data dictionary ──────────────────────────────────────────────────────────────────────────────
def test_complete_table_file_passes(repo):
    write(repo, "data-dictionaries/wh/sales/orders.md", GOOD_TABLE)
    assert findings(repo, "data-dictionary") == []


def test_table_file_missing_grain_fails(repo):
    write(repo, "data-dictionaries/wh/sales/orders.md", GOOD_TABLE.replace("**Grain:** one row per order\n", ""))
    assert messages(repo, "data-dictionary") == ["missing **Grain:**"]


@pytest.mark.parametrize("validated, expected", [
    ((date.today() - timedelta(days=400)).isoformat(), "stale"),
    ("never", "not yet validated"),
])
def test_table_validation_date_warnings(repo, validated, expected):
    write(repo, "data-dictionaries/wh/sales/orders.md", GOOD_TABLE.replace(TODAY, validated))
    warnings = messages(repo, "data-dictionary", "warning")
    assert len(warnings) == 1 and expected in warnings[0]


def test_index_files_are_not_table_files(repo):
    write(repo, "data-dictionaries/index.md", "# Index\n")
    assert findings(repo, "data-dictionary") == []


# ── canonical queries ────────────────────────────────────────────────────────────────────────────
def test_complete_canonical_query_passes(repo):
    write(repo, "canonical-queries/sales/churn.md", canonical("4.2%"))
    write(repo, "canonical-queries/sales/sql/churn.sql", "SELECT 1;")
    assert findings(repo, "canonical-query") == []


def test_canonical_query_missing_sections(repo):
    write(repo, "canonical-queries/sales/churn.md", "# Churn\n\nSome SQL.\n")
    errors = messages(repo, "canonical-query")
    assert any("status line" in m for m in errors)
    assert any("Cheat sheet" in m for m in errors)
    assert any("Golden metrics" in m for m in errors)
    assert any("Reference implementation" in m for m in errors)


def test_untiered_golden_metric_fails(repo):
    write(repo, "canonical-queries/sales/churn.md", canonical("4.2%", tier="Platinum"))
    assert any("at least one row with a tier" in m for m in messages(repo, "canonical-query"))


@pytest.mark.parametrize("owner, ok", [("<name>", False), ("Analyst", True)])
def test_missing_tier_requires_owner(repo, owner, ok):
    write(repo, "canonical-queries/sales/churn.md", canonical("", tier="⚠️ Missing", owner=owner))
    has_error = any("name an owner" in m for m in messages(repo, "canonical-query"))
    assert has_error is not ok


def test_golden_conflict_same_as_of_is_error_and_names_higher_tier(repo):
    write(repo, "canonical-queries/sales/churn.md", canonical("4.2%", tier="Gold"))
    write(repo, "canonical-queries/sales/churn-team.md", canonical("4.5%", tier="Bronze"))
    errors = messages(repo, "golden-metrics")
    assert len(errors) == 1
    assert "4.2% (Gold" in errors[0] and "higher tier wins" in errors[0]


def test_golden_different_as_of_is_restatement_warning(repo):
    write(repo, "canonical-queries/sales/churn.md", canonical("4.2%", as_of="2026-11-30"))
    write(repo, "canonical-queries/sales/churn-v2.md", canonical("4.3%", as_of="2026-12-15"))
    assert messages(repo, "golden-metrics") == []
    assert any("restatement" in m for m in messages(repo, "golden-metrics", "warning"))


def test_golden_same_value_is_not_a_conflict(repo):
    write(repo, "canonical-queries/sales/churn.md", canonical("4.2%"))
    write(repo, "canonical-queries/sales/churn-copy.md", canonical("4.2 %", tier="Silver"))
    assert findings(repo, "golden-metrics") == []


# ── notebooks ────────────────────────────────────────────────────────────────────────────────────
def notebook(*cells: tuple[str, str]) -> str:
    return json.dumps({"cells": [{"cell_type": t, "source": s} for t, s in cells], "metadata": {}, "nbformat": 4,
                       "nbformat_minor": 5})


GOOD_NB = [("markdown", "# Churn analysis"), ("code", "import pandas as pd"), ("markdown", "## Data quality"),
           ("code", "df.isna().sum()")]


def test_good_notebook_passes(repo):
    write(repo, "analysis/churn.ipynb", notebook(*GOOD_NB))
    assert findings(repo, "notebook") == []


@pytest.mark.parametrize("cells, expected", [
    ([("code", "import x"), ("markdown", "## Data quality")], "markdown title"),
    ([("markdown", "# T"), ("code", "import x"), ("code", "y = 1"), ("markdown", "## Data quality")], "consecutive"),
    ([("markdown", "# T"), ("code", "import x")], "data-quality"),
])
def test_notebook_structure_errors(repo, cells, expected):
    write(repo, "analysis/churn.ipynb", notebook(*cells))
    assert any(expected in m for m in messages(repo, "notebook"))


def test_notebooks_under_dev_are_skipped_by_default(repo):
    write(repo, "dev/20261201 x/scratch.ipynb", notebook(("code", "x = 1")))
    assert findings(repo, "notebook") == []


# ── feedback inbox ───────────────────────────────────────────────────────────────────────────────
def test_good_feedback_item_passes(repo):
    write(repo, "knowledge/feedback/inbox/2026-12-01-analyst-orders-join.md", FEEDBACK)
    assert findings(repo, "feedback-inbox") == []


@pytest.mark.parametrize("name, text, expected", [
    ("Orders Join.md", FEEDBACK, "file name"),
    ("2026-12-01-analyst-x.md", FEEDBACK.replace("## Confidence\nHigh\n", ""), "Confidence"),
    ("2026-12-01-analyst-x.md", FEEDBACK.replace("🆕 New", "Pending"), "Status"),
])
def test_feedback_item_errors(repo, name, text, expected):
    write(repo, f"knowledge/feedback/inbox/{name}", text)
    assert any(expected in m for m in messages(repo, "feedback-inbox"))


def test_resolved_feedback_is_not_checked(repo):
    write(repo, "knowledge/feedback/inbox/resolved/old.md", "# old\n")
    assert findings(repo, "feedback-inbox") == []


# ── secrets ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text", [
    "key = '" + "AKIA" + "Q" * 16 + "'",
    'conn = "Driver={ODBC};Server=s;UID=u;PWD=' + "Sup3r" + 'Secret;"',
    'api_key: "' + "live_" + "a1b2c3d4e5" + '"',
    "-----BEGIN " + "RSA PRIVATE KEY-----",
])
def test_secrets_are_flagged(repo, text):
    write(repo, "analysis/query.py", text + "\n")
    assert messages(repo, "secrets")


@pytest.mark.parametrize("text", [
    'password = "<your password>"',
    "password = getpass.getpass()",
    'conn = connect(user=u, password=password, host=h)',
    "PWD={password};",
    'token = "' + "AKIA" + "Q" * 16 + '"  # storylens: allow-secret',
])
def test_placeholders_and_allowed_examples_pass(repo, text):
    write(repo, "analysis/query.py", text + "\n")
    assert messages(repo, "secrets") == []


def test_env_file_is_flagged(repo):
    write(repo, ".env", "X=1\n")
    assert any(".env" in m for m in messages(repo, "secrets"))


# ── links ────────────────────────────────────────────────────────────────────────────────────────
def test_links(repo):
    write(repo, "knowledge/a.md", "\n".join([
        "[ok](b.md)", "[ok anchor](b.md#section)", "[spaces](<c d.md>)", "[web](https://example.com)",
        "[broken](missing.md)", "[todo](<link>)", "```", "[in code](nowhere.md)", "```", "`[inline](nowhere.md)`",
    ]))
    write(repo, "knowledge/b.md", "# B\n")
    write(repo, "knowledge/c d.md", "# C\n")
    assert messages(repo, "links") == ["broken link to `missing.md`"]
    assert len(messages(repo, "links", "warning")) == 1


# ── config ───────────────────────────────────────────────────────────────────────────────────────
def test_credentials_in_config_are_rejected(repo):
    cfg = yaml.safe_load(CONFIG)
    cfg["connections"] = [{"name": "wh", "platform": "snowflake", "password": "x"}]
    (repo / "storylens.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert any("credential" in m for m in messages(repo, "config"))


def test_config_errors(repo):
    cfg = yaml.safe_load(CONFIG)
    cfg["domains"].append({"name": "Sales again", "slug": "sales"})
    cfg["connections"] = [{"name": "wh", "platform": "mainframe"}, {"name": "wh", "platform": "postgres"}]
    (repo / "storylens.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    errors = messages(repo, "config")
    assert any("slug `sales` is used more than once" in m for m in errors)
    assert any("mainframe" in m for m in errors)
    assert any("connection name `wh`" in m for m in errors)


def test_routes_must_name_known_connections(repo):
    cfg = yaml.safe_load(CONFIG)
    cfg["connections"] = [{"name": "orders", "platform": "sqlserver"}, {"name": "finance", "platform": "sqlserver"}]
    cfg["routes"] = [{"between": ["orders", "finance"], "run_on": "orders", "method": "linked server",
                      "reference": "[FIN].Finance.dbo.<table>"}]
    (repo / "storylens.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert not [m for m in messages(repo, "config") if "routes" in m]
    cfg["routes"] = [{"between": ["orders", "crm"], "run_on": "finance", "method": "linked server"},
                     {"between": ["orders"]}]
    (repo / "storylens.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    errors = [m for m in messages(repo, "config") if "routes" in m]
    assert any("unknown connection `crm`" in m for m in errors)
    assert any("`run_on` must be one of" in m for m in errors)
    assert any("needs `reference`" in m for m in errors)
    assert any("routes[1] `between` must list two" in m for m in errors)


# ── blocked terms ────────────────────────────────────────────────────────────────────────────────
def test_blocked_terms_in_text_filenames_and_office_files(repo):
    (repo / "blocked-terms.sha256").write_text(f"# test\n{term_hash('Zebracorn')}\n{term_hash('blue  whale')}\n",
                                               encoding="utf-8")
    write(repo, "notes.md", "Fine line\nPrepared for ZEBRACORN Inc.\nA Blue whale sighting\n")
    write(repo, "zebracorn-deck.md", "clean\n")
    with zipfile.ZipFile(repo / "deck.pptx", "w") as z:
        z.writestr("ppt/slides/slide1.xml", "<a:t>zebracorn confidential</a:t>")
    found = {(f.path, f.line) for f in findings(repo, "blocked-terms")}
    assert found == {("notes.md", 2), ("notes.md", 3), ("zebracorn-deck.md", None),
                     ("deck.pptx!ppt/slides/slide1.xml", None)}


def test_no_hash_file_means_no_blocked_term_check(repo):
    write(repo, "notes.md", "anything\n")
    assert findings(repo, "blocked-terms") == []


# ── add-domain ───────────────────────────────────────────────────────────────────────────────────
def test_add_domain_keeps_comments_and_rejects_duplicates(repo):
    slug = add_domain(Repo.load(repo), "Customer Success")
    text = (repo / "storylens.yaml").read_text(encoding="utf-8")
    assert slug == "customer-success"
    assert "# keep this comment" in text and "# team config" in text
    assert [d["slug"] for d in Repo.load(repo).domains] == ["sales", "customer-success"]
    with pytest.raises(ValueError):
        add_domain(Repo.load(repo), "customer success")


def test_add_domain_to_empty_inline_list(repo):
    (repo / "storylens.yaml").write_text(CONFIG.replace(
        'domains:\n  - name: "Sales"\n    slug: "sales"   # keep this comment\n', "domains: []\n"), encoding="utf-8")
    add_domain(Repo.load(repo), "Finance")
    assert [d["slug"] for d in Repo.load(repo).domains] == ["finance"]


# ── CLI ──────────────────────────────────────────────────────────────────────────────────────────
def test_cli_exit_codes_and_markdown_report(repo, home):
    cli_root = Path(__file__).resolve().parents[1] / "template" / "tools" / "storylens"
    shutil.copytree(cli_root, repo / "tools" / "storylens", ignore=shutil.ignore_patterns("__pycache__"))
    report = repo / "report.md"

    assert run_cli(repo, home, "validate", "--markdown-out", str(report)).returncode == 0
    write(repo, "data-dictionaries/wh/sales/orders.md", "## Table: sales.orders\n")
    result = run_cli(repo, home, "validate", "--markdown-out", str(report))
    assert result.returncode == 1 and "FAILED" in result.stdout
    assert "❌ Needs fixes" in report.read_text(encoding="utf-8")
