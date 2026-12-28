from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from storylens import cli, db

CONFIG = """\
company: "Example Co"
team: "Insights"
domains: []
connections:
  - name: sample
    platform: sqlite
    host: local
    database: dev/sample.db
    auth: integrated
    read_only: true
"""


@pytest.mark.parametrize("sql, platform", [
    ("SELECT region, COUNT(*) FROM sales.orders GROUP BY region", ""),
    ("WITH t AS (SELECT 1 AS x) SELECT x FROM t", ""),
    ("-- DELETE FROM x\nSELECT 'DROP TABLE x; UPDATE y' AS note", ""),
    ("SET NOCOUNT ON;\nDECLARE @d date = '2026-01-01';\nSELECT a INTO #t FROM dbo.x WITH (NOLOCK) WHERE d >= @d;\n"
     "IF OBJECT_ID('tempdb..#t') IS NOT NULL DROP TABLE #t;\nGO\nSELECT * FROM #t", "sqlserver"),
    ("CREATE TABLE #c (id int); INSERT INTO #c SELECT id FROM dbo.x; SELECT * FROM #c; DROP TABLE #c", "sqlserver"),
    ("SET start = '2026-11-01'; CREATE TEMPORARY TABLE won AS SELECT * FROM s.o; SELECT * FROM won; DROP TABLE won",
     "snowflake"),
    ("ALTER SESSION SET TIMEZONE = 'UTC'; SELECT 1", "snowflake"),
    ("SELECT a INTO #b FROM dbo.x; UPDATE b SET a = m.a FROM #b b JOIN dbo.map m ON m.k = b.a WHERE b.a IS NULL;"
     " DELETE FROM #b WHERE a = 0; DELETE b FROM #b AS b JOIN dbo.y y ON y.a = b.a; SELECT * FROM #b", "sqlserver"),
    ("CREATE TEMP TABLE t AS SELECT 1 AS a; UPDATE t SET a = 2; SELECT * FROM t", "snowflake"),
])
def test_read_only_sql_is_allowed(sql, platform):
    assert db.read_only_problems(sql, platform) == []


@pytest.mark.parametrize("sql, platform, expected", [
    ("DELETE FROM sales.orders", "", "only temporary tables can be changed"),
    ("UPDATE sales.orders SET amount = 0", "", "only temporary tables can be changed"),
    ("UPDATE o SET amount = 0 FROM sales.orders o JOIN #t t ON t.id = o.id", "sqlserver",
     "only temporary tables can be changed"),
    ("SELECT * INTO dbo.copy FROM dbo.x", "sqlserver", "permanent table"),
    ("CREATE TABLE sales.copy AS SELECT 1", "", "only temporary tables can be created"),
    ("DROP TABLE sales.orders", "", "only temporary tables can be dropped"),
    ("INSERT INTO sales.orders VALUES (1)", "", "only temporary tables can be written"),
    ("EXEC dbo.refresh_everything", "sqlserver", "`EXEC`"),
    ("MERGE INTO a USING b ON a.id = b.id WHEN MATCHED THEN DELETE", "", "`MERGE`"),
    ("WITH gone AS (DELETE FROM t RETURNING *) SELECT * FROM gone", "postgres", "data-changing"),
    ("SELECT 1; TRUNCATE TABLE sales.orders", "", "statement 2"),
    ("FROM sales.orders o WHERE o.id = 1", "", "isn't a complete statement"),
])
def test_writes_are_blocked(sql, platform, expected):
    problems = db.read_only_problems(sql, platform)
    assert problems and any(expected in p for p in problems), problems


def test_split_respects_quotes_comments_and_go():
    sql = "SELECT ';' AS a; -- ; comment\nSELECT 2 /* ; */;\nGO\nSELECT 3"
    assert db.split_statements(sql, "sqlserver") == ["SELECT ';' AS a", "-- ; comment\nSELECT 2 /* ; */", "SELECT 3"]


@pytest.fixture
def repo(tmp_path) -> Path:
    (tmp_path / "storylens.yaml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "dev").mkdir()
    con = sqlite3.connect(tmp_path / "dev" / "sample.db")
    con.execute("CREATE TABLE orders (region TEXT, amount REAL)")
    con.executemany("INSERT INTO orders VALUES (?, ?)", [("West", 10.5), ("East", 4.0), ("West", 1.5)])
    con.commit()
    con.close()
    (tmp_path / "q.sql").write_text("-- totals\nSELECT region, SUM(amount) AS amount FROM orders "
                                    "GROUP BY region ORDER BY region;", encoding="utf-8")
    return tmp_path


def test_query_writes_csv_under_dev_only(repo, capsys):
    out = repo / "dev" / "p" / "q.csv"
    assert cli.main(["query", "sample", str(repo / "q.sql"), "--out", str(out), "--path", str(repo)]) == 0
    assert out.read_text(encoding="utf-8").splitlines() == ["region,amount", "East,4.0", "West,12.0"]
    assert "2 row(s), 2 column(s)" in capsys.readouterr().out

    assert cli.main(["query", "sample", str(repo / "q.sql"), "--out", str(repo / "q.csv"), "--path", str(repo)]) == 1
    assert "results go under dev/" in capsys.readouterr().err
    assert not (repo / "q.csv").exists()


def test_query_refuses_writes_and_leaves_data_unchanged(repo, capsys):
    (repo / "bad.sql").write_text("DELETE FROM orders; SELECT COUNT(*) FROM orders", encoding="utf-8")
    assert cli.main(["query", "sample", str(repo / "bad.sql"), "--path", str(repo)]) == 2
    assert "only runs read-only SQL" in capsys.readouterr().err
    assert sqlite3.connect(repo / "dev" / "sample.db").execute("SELECT COUNT(*) FROM orders").fetchone() == (3,)


def test_query_reports_truncation_and_database_errors(repo, capsys):
    assert cli.main(["query", "sample", str(repo / "q.sql"), "--max-rows", "1", "--fail-on-truncate",
                     "--path", str(repo)]) == 1
    assert "result is incomplete" in capsys.readouterr().out
    (repo / "typo.sql").write_text("SELECT nope FROM orders", encoding="utf-8")
    assert cli.main(["query", "sample", str(repo / "typo.sql"), "--path", str(repo)]) == 1
    assert "Query failed on `sample`" in capsys.readouterr().err


def test_connect_test_and_unknown_connection(repo, capsys):
    assert cli.main(["connect-test", "--path", str(repo)]) == 0
    assert "OK    sample" in capsys.readouterr().out
    assert cli.main(["query", "nope", str(repo / "q.sql"), "--path", str(repo)]) == 1
    assert "No connection named `nope`" in capsys.readouterr().err
