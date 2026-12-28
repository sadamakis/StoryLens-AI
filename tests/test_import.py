from __future__ import annotations

from pathlib import Path

import pytest

from storylens import cli
from storylens.checks import validate
from storylens.config import Repo

CONFIG = """\
company: "Example Co"
team: "Insights"
domains:
  - name: "Sales"
    slug: "sales"
connections:
  - name: warehouse
    platform: sqlserver
    host: sql-01
    database: SHOP
    auth: integrated
    read_only: true
golden_metrics:
  tiers: ["Gold", "Silver", "Bronze"]
  missing_label: "Missing"
"""

DICTIONARY = """\
# Shop tables

## Connection

Use the warehouse connection.

## 1. orders

### Overview

| Field | Value |
|-------|-------|
| **Full path** | `SHOP.sales.orders` |
| **Purpose** | Every customer order |
| **Grain** | One row per order (`order_id`) |

### Columns

| Column | DataType | Description |
|--------|----------|-------------|
| `order_id` | int | Primary key |
| `cust_no` | int | Join key to `sales.customers.customer_id` (different name on this side) |
| `amt` | money | Order amount, local currency |

### Gotchas

- `amt = 0` means not yet priced.
- See [the old notes](old-notes.md) before using `amt`.
- Counted by [order count](../../../../canonical-queries/sales/order-count.md).

### Standard Query

```sql
SELECT order_id, amt FROM sales.orders WITH (NOLOCK);
```

## 2. sales.customers (Supplemental)

| Column | Description |
|--------|-------------|
| `customer_id` | Customer identifier |

## 3. Lookup

| Field | Value |
|-------|-------|
| **Full path** | `crm01.CRM.dbo.code_lookup` (linked-server table) |

| Column | Type | Description |
|--------|------|-------------|
| `code` | varchar | Code |
"""

CANONICAL = """\
# Order count

> **Status:** ⬜ Draft | **Owner:** Analyst | **Golden tier:** ⚠️ Missing | **Last tied out:** —

## Cheat sheet

Orders placed, from `sales.orders`.

## Golden metrics — you have the right numbers if…

Missing — the owner will supply a published number.

## Reference implementation

- **Full SQL:** [`sql/order-count.sql`](sql/order-count.sql)
- Related: [order rules](../rules/orders.md)
"""


@pytest.fixture
def repo(tmp_path) -> Path:
    root = tmp_path / "team"
    root.mkdir()
    (root / "storylens.yaml").write_text(CONFIG, encoding="utf-8")
    rules = root / "knowledge" / "domains" / "sales" / "business-rules.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("# Sales — business rules\n\n## Scope rules\nTo fill.\n", encoding="utf-8")
    for folder, row in (("data-dictionaries", "| <connection> | <database> | <schema> | <table> | <purpose> |"),
                        ("canonical-queries", "| <domain> | <concept> | <tier> | <YYYY-MM-DD> |")):
        (root / folder).mkdir()
        (root / folder / "index.md").write_text(f"# Index\n\n| A | B |\n|---|---|\n{row}\n", encoding="utf-8")
    return root


def errors(root: Path, check: str) -> list[str]:
    found, _ = validate(Repo.load(root), only=[check])
    return [f"{f.path}: {f.message}" for f in found if f.level == "error"]


def test_dictionary_is_split_per_table_and_validates(repo, tmp_path, capsys):
    source = tmp_path / "src" / "shop-tables.md"
    source.parent.mkdir()
    source.write_text(DICTIONARY, encoding="utf-8")
    args = ["import", "dictionary", str(source), "--connection", "warehouse", "--database", "SHOP", "--path", str(repo)]

    assert cli.main(args + ["--dry-run"]) == 0
    assert "Would create 3" in capsys.readouterr().out and not (repo / "data-dictionaries" / "warehouse").exists()

    assert cli.main(args) == 0
    lookup = (repo / "data-dictionaries/warehouse/crm/dbo/code_lookup.md").read_text(encoding="utf-8")
    assert "**Server:** `crm01`, reached through a linked server" in lookup
    orders = (repo / "data-dictionaries/warehouse/shop/sales/orders.md").read_text(encoding="utf-8")
    assert "## Table: sales.orders" in orders and "**Purpose:** Every customer order" in orders
    assert "**Join keys:** `cust_no` → `sales.customers.customer_id`" in orders
    assert "- `amt = 0` means not yet priced." in orders and "```sql" in orders
    assert "[the old notes] (not imported: `old-notes.md`)" in orders
    assert orders.count("Every customer order") == 1, "the overview table must not be repeated in the notes"
    customers = (repo / "data-dictionaries/warehouse/shop/sales/customers.md").read_text(encoding="utf-8")
    assert "| `customer_id` | to confirm | Customer identifier |" in customers and "**Grain:** to confirm" in customers
    assert errors(repo, "data-dictionary") == [] and errors(repo, "links") == []
    index = (repo / "data-dictionaries" / "index.md").read_text(encoding="utf-8")
    assert "<connection>" not in index and index.count("warehouse/shop/sales/") == 2

    assert cli.main(args) == 0  # a second import merges notes instead of overwriting
    assert "merged into 3" in capsys.readouterr().out
    assert (repo / "data-dictionaries" / "index.md").read_text(encoding="utf-8").count("orders.md") == 1


def test_canonical_queries_are_patched_to_validate(repo, tmp_path):
    src = tmp_path / "queries"
    (src / "sql").mkdir(parents=True)
    (src / "order-count.md").write_text(CANONICAL, encoding="utf-8")
    (src / "sql" / "order-count.sql").write_text("SELECT COUNT(*) FROM sales.orders;", encoding="utf-8")
    (src / "returns.md").write_text("# Returns\n\n```sql\nSELECT 1;\n```\n", encoding="utf-8")
    (src / "README.md").write_text("# Not a query\n", encoding="utf-8")

    assert cli.main(["import", "canonical", str(src), "--domain", "sales", "--path", str(repo)]) == 0
    dest = repo / "canonical-queries" / "sales"
    assert sorted(p.name for p in dest.glob("*.md")) == ["order-count.md", "returns.md"]
    assert (dest / "sql" / "order-count.sql").is_file()
    returns = (dest / "returns.md").read_text(encoding="utf-8")
    assert "**Golden tier:** Missing" in returns and "## Cheat sheet" in returns
    assert "| Order count | Total | to confirm | — | Missing |" in (dest / "order-count.md").read_text(encoding="utf-8")
    assert errors(repo, "canonical-query") == [] and errors(repo, "links") == []
    assert "[Order count](sales/order-count.md)" in (repo / "canonical-queries" / "index.md").read_text(encoding="utf-8")


def test_links_come_back_when_their_target_is_imported_later(repo, tmp_path):
    source = tmp_path / "shop-tables.md"
    source.write_text(DICTIONARY, encoding="utf-8")
    assert cli.main(["import", "dictionary", str(source), "--connection", "warehouse", "--database", "SHOP",
                     "--path", str(repo)]) == 0
    orders = repo / "data-dictionaries/warehouse/shop/sales/orders.md"
    assert "[order count] (not imported:" in orders.read_text(encoding="utf-8")
    src = tmp_path / "queries"
    src.mkdir()
    (src / "order-count.md").write_text(CANONICAL.replace("- Related: [order rules](../rules/orders.md)\n", ""),
                                        encoding="utf-8")
    assert cli.main(["import", "canonical", str(src), "--domain", "sales", "--path", str(repo)]) == 0
    text = orders.read_text(encoding="utf-8")
    assert "[order count](../../../../canonical-queries/sales/order-count.md)" in text
    assert "[the old notes] (not imported: `old-notes.md`)" in text


def test_knowledge_section_is_appended_once(repo, tmp_path, capsys):
    source = tmp_path / "rules.md"
    source.write_text("# All rules\n\n## Pipeline rules\n\n### Active\nNo action taken yet.\n\n## Other\nSkip me.\n",
                      encoding="utf-8")
    args = ["import", "knowledge", str(source), "--domain", "sales", "--into", "rules", "--section", "pipeline",
            "--path", str(repo)]
    assert cli.main(args) == 0
    rules = (repo / "knowledge/domains/sales/business-rules.md").read_text(encoding="utf-8")
    assert "## Imported: Pipeline rules" in rules and "### Active" in rules and "Skip me" not in rules
    assert cli.main(args) == 0 and "already has" in capsys.readouterr().out
    assert cli.main(["import", "knowledge", str(source), "--domain", "nope", "--into", "rules",
                     "--path", str(repo)]) == 1


def test_output_survives_a_legacy_console_code_page(repo, tmp_path):
    import os
    import subprocess
    import sys

    from conftest import CLI_SRC

    source = tmp_path / "notes.md"
    source.write_text("# Notes\n\n## Résumé → rules ✓\nText.\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(CLI_SRC), "PYTHONIOENCODING": "cp1252", "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run([sys.executable, "-m", "storylens", "import", "knowledge", str(source), "--domain",
                             "sales", "--into", "rules", "--section", "Résumé", "--path", str(repo)],
                            env=env, capture_output=True)
    assert result.returncode == 0, result.stderr.decode("cp1252", "replace")
