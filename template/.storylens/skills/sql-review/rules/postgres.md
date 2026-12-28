# PostgreSQL rules

> Read after `generic.md`.
> Plan tool: `EXPLAIN` (estimates only) or `EXPLAIN (ANALYZE, BUFFERS)`. **`ANALYZE` runs the
> statement**: never use it on `INSERT`, `UPDATE` or `DELETE` outside a transaction you roll back.

## Contents

1. Engine-specific patterns (PG-01 to PG-09)
2. Suggestions for the database owner (PG-10 to PG-12)

## 1. Engine-specific patterns

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| PG-01 | Functions on indexed columns (`date_trunc('day', ts) = …`, `lower(email) = …`) | A plain index on the column is not used | Range filters on the raw column; otherwise suggest an expression index (PG-10) | 7 |
| PG-02 | CTEs used as an "optimization fence" or referenced several times | Since PostgreSQL 12 a CTE used once is inlined, but one referenced several times is computed once and stored | Use `MATERIALIZED` / `NOT MATERIALIZED` deliberately; check the plan | 4 |
| PG-03 | `ILIKE '%text%'` or `LIKE '%text%'` on large tables | Full scan (see GEN-15) | Suggest a trigram index (`pg_trgm`) to the owner, or restructure | 5 |
| PG-04 | `DISTINCT ON (…)` without an `ORDER BY` that starts with the same expressions | Which row is kept is arbitrary | `ORDER BY` the `DISTINCT ON` expressions, then the tie-breaker | 6 |
| PG-05 | `timestamp` (without time zone) mixed with `timestamptz` | Implicit conversion uses the session time zone | Use one type; convert explicitly with `AT TIME ZONE` | 6 |
| PG-06 | Exact `COUNT(*)` on very large tables just to show a size | Reads the whole table | Use the planner estimate (`pg_class.reltuples`) when an estimate is acceptable | 3 |
| PG-07 | Long `IN (…)` literal lists | Slow planning | `= ANY($1::int[])` or join to a `VALUES` list | 4 |
| PG-08 | Integer columns divided directly (`a / b`) | Integer division truncates (see GEN-08) | Cast to `numeric` before dividing | 6 |
| PG-09 | Quoted mixed-case identifiers (`"OrderDate"`) | Case-sensitive; easy to break | Use lower-case unquoted identifiers | 2 |

## 2. Suggestions for the database owner

| ID | Pattern to look for | Why it matters | Suggestion | Sev |
|---|---|---|---|---|
| PG-10 | Frequent filters on an expression (`lower(email)`) | Full scans | An expression index on that expression | 4 |
| PG-11 | Large joins or filters on columns that are probably not indexed (especially foreign keys) | Full scans | Index the join and filter columns | 5 |
| PG-12 | Plans whose estimated rows differ greatly from actual rows | Stale statistics | `ANALYZE` the table; check autovacuum settings | 4 |
