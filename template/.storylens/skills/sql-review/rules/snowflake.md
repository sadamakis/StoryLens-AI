# Snowflake rules

> Read after `generic.md`. Snowflake bills compute time, so slow queries cost money.
> Plan tool: **Query Profile** (partitions scanned vs. total, bytes spilled, row counts per step) or `EXPLAIN`.

## Contents

1. Engine-specific patterns (SNOW-01 to SNOW-10)
2. Suggestions for the data owner (SNOW-11 to SNOW-12)

## 1. Engine-specific patterns

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| SNOW-01 | `SELECT *` on wide tables | Storage is columnar: every extra column is read and billed | List the needed columns (strengthens GEN-23) | 7 |
| SNOW-02 | Functions on the column a table is naturally ordered or clustered by (often a date or timestamp) | Prevents partition pruning, so every micro-partition is scanned | Range filters on the raw column; check "partitions scanned" in Query Profile | 8 |
| SNOW-03 | Window function in a subquery only to filter on its result | Extra query layer | `QUALIFY` (for example `QUALIFY ROW_NUMBER() OVER (…) = 1`) | 3 |
| SNOW-04 | Joins whose output has far more rows than their inputs ("row explosion" in Query Profile) | Usually a missing key or wrong grain (see GEN-02, GEN-10) | Fix keys or pre-aggregate | 8 |
| SNOW-05 | `VARIANT` paths (`col:field`) used in filters or joins, or repeated `LATERAL FLATTEN` | Parses semi-structured data on every row | Cast and extract once into typed columns or an intermediate table | 5 |
| SNOW-06 | Spilling to local or remote storage in Query Profile | Very slow; the usual reaction (a bigger warehouse) raises cost | Reduce rows and columns first; resize only with evidence | 6 |
| SNOW-07 | Non-deterministic functions (`CURRENT_TIMESTAMP()`, `RANDOM()`) in otherwise repeatable queries | Prevents reuse of cached results | Pass the date as a parameter where possible | 3 |
| SNOW-08 | Mixing `TIMESTAMP_NTZ`, `TIMESTAMP_LTZ` and `TIMESTAMP_TZ` in comparisons | Silent time-zone shifts move rows across day boundaries | Convert to one type and time zone explicitly | 6 |
| SNOW-09 | Quoted identifiers (`"MyColumn"`) mixed with unquoted ones | Quoted names are case-sensitive; unquoted names are stored in upper case | Use unquoted identifiers consistently | 3 |
| SNOW-10 | `COUNT(DISTINCT …)` on very large sets where an estimate is acceptable | Expensive exact distinct counts | `APPROX_COUNT_DISTINCT`, stating it is approximate (never for reported figures that must tie) | 3 |

## 2. Suggestions for the data owner

Snowflake has no traditional indexes. Report these as suggestions; they have storage and credit costs.

| ID | Pattern to look for | Why it matters | Suggestion | Sev |
|---|---|---|---|---|
| SNOW-11 | Large tables filtered on a column with poor pruning, queried often | Many partitions scanned | A clustering key on that column (has ongoing cost) | 4 |
| SNOW-12 | Frequent point lookups or selective text searches on large tables | Full scans for a few rows | Search optimization service on those columns (has ongoing cost) | 3 |
