---
name: sql-review
description: Rules for reviewing SQL for correctness risks, performance, cost and readability, by database platform.
---

# SQL review rules

> Detection rules only. Output format and behaviour belong to the agent that uses them
> (`.storylens/agents/sql-reviewer.md`).

## Contents

| File | Covers |
|---|---|
| `.storylens/skills/sql-review/rules/generic.md` | Rules that apply on every platform (always read) |
| `.storylens/skills/sql-review/rules/sqlserver.md` | SQL Server, Azure SQL, Synapse dedicated pools |
| `.storylens/skills/sql-review/rules/snowflake.md` | Snowflake |
| `.storylens/skills/sql-review/rules/databricks.md` | Databricks SQL and Spark SQL on Delta tables |
| `.storylens/skills/sql-review/rules/postgres.md` | PostgreSQL |

BigQuery, Redshift and Oracle use the generic rules until platform files are added.

## How to use the rules

1. Read `generic.md`, then only the file for the query's platform.
2. Match patterns in the query. A pattern is a reason to look, not proof of a problem: check the
   context (table size, intent, whether the result must be exact) before reporting it.
3. Start from the rule's default severity (0–10) and adjust it for the context you can see.
4. **Team conventions win.** If `knowledge/conventions/coding.md` or a domain gotcha requires a
   pattern a rule flags, follow the team convention and mention the risk once instead of reporting
   it as an issue.
5. A rule ID (for example `GEN-02`) lets people find the rule; quote it in findings.

## Severity guide

| Range | Meaning |
|---|---|
| 8–10 | Wrong or unsafe results, or a large avoidable cost on big data |
| 5–7 | Noticeably slower or costlier, or a correctness risk in edge cases |
| 0–4 | Readability, maintainability or minor cost |
