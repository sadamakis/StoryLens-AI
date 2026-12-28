# Databricks rules

> Databricks SQL and Spark SQL on Delta tables. Read after `generic.md`.
> Plan tool: the **query profile** in Databricks SQL, the Spark UI, or `EXPLAIN FORMATTED`.

## Contents

1. Engine-specific patterns (DBX-01 to DBX-10)
2. Suggestions for the data owner (DBX-11 to DBX-12)

## 1. Engine-specific patterns

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| DBX-01 | Functions on partition or clustering columns in filters (for example `to_date(event_ts) = …`) | Prevents file and partition skipping | Range filters on the raw column, or filter on a generated date column | 8 |
| DBX-02 | Unqualified or two-part table names in Unity Catalog workspaces | Results depend on the session's current catalog | Use `catalog.schema.table` | 4 |
| DBX-03 | Window function in a subquery only to filter on its result | Extra query layer | `QUALIFY` | 3 |
| DBX-04 | Joining a large table to a small dimension where the plan shows a shuffle join | Moves large data across the cluster | Let the small side be broadcast (`/*+ BROADCAST(dim) */`) when it fits in memory | 5 |
| DBX-05 | One join key value with far more rows than others (skew) | A few tasks run much longer than the rest | Filter or pre-aggregate the hot key; rely on adaptive query execution skew handling and verify in the profile | 5 |
| DBX-06 | Python or Scala UDFs where a built-in function exists | Moves every row out of the optimized engine | Built-in SQL functions | 7 |
| DBX-07 | `explode()` or lateral views before aggregating | Multiplies rows (see GEN-10) | Aggregate or filter first; explode only what is needed | 6 |
| DBX-08 | Pulling large results into a notebook (`toPandas()`, `collect()`, display of millions of rows) | Driver memory errors and slow transfer | Aggregate in SQL first; bring back only the summary | 7 |
| DBX-09 | Reports that must be reproducible but read the live table | Numbers change as the table is updated | Note the table version or use `VERSION AS OF` / `TIMESTAMP AS OF` within the retention window | 4 |
| DBX-10 | Casts that rely on ANSI mode behaviour | With ANSI mode on, bad values raise errors; with it off they become NULL silently | `try_cast` for messy inputs, and check for NULLs it produces | 5 |

## 2. Suggestions for the data owner

| ID | Pattern to look for | Why it matters | Suggestion | Sev |
|---|---|---|---|---|
| DBX-11 | Large Delta tables filtered on columns without data layout support | Many files read | Liquid clustering, or Z-ordering on the common filter columns | 4 |
| DBX-12 | Many small files (slow listing and reads) | Overhead per file | Run `OPTIMIZE` on a schedule, or enable auto-compaction | 3 |
