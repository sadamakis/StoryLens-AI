# Generic SQL review rules

> Apply on every platform. Platform files add or refine rules for their engine.
> Columns: **ID** · **Pattern to look for** · **Why it matters** · **Fix** · **Default severity**.

## Contents

1. Correctness and logic (GEN-01 to GEN-10)
2. Filtering and joins (GEN-11 to GEN-22)
3. Cost and repeated work (GEN-23 to GEN-33)
4. Safety of data-changing statements (GEN-34 to GEN-40)
5. Maintainability and readability (GEN-41 to GEN-50)
6. Process (GEN-51)

## 1. Correctness and logic

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| GEN-01 | `NOT IN (SELECT …)` where the subquery column can be NULL | One NULL makes the whole condition unknown, so no rows return | `NOT EXISTS` with an explicit correlation | 8 |
| GEN-02 | Missing join condition, comma joins without a predicate | Every row matches every row (row explosion) | Explicit `JOIN … ON` for every relationship key | 9 |
| GEN-03 | `CROSS JOIN` | Usually intentional, sometimes a lost predicate | Confirm intent; use an inner join if a relationship exists | 3 |
| GEN-04 | `LEFT JOIN` followed by a `WHERE` filter on the right-hand table | Silently turns the outer join into an inner join and drops rows | Move the filter into the `ON` clause, or use an inner join on purpose | 8 |
| GEN-05 | `SELECT DISTINCT` after joins that may duplicate rows | Hides a join at the wrong grain; totals can still be wrong | Fix the join keys, pre-aggregate the child table, or use `EXISTS` | 8 |
| GEN-06 | Limiting rows (`TOP`, `LIMIT`, `FETCH FIRST`) without `ORDER BY` | Returns different rows on different runs | Add an `ORDER BY` on a unique key | 6 |
| GEN-07 | `= NULL` / `<> NULL`, or `CASE` and aggregates that ignore NULL handling | Comparisons with NULL are never true; `AVG`/`COUNT(col)` skip NULLs | `IS NULL` / `IS NOT NULL`; handle NULL explicitly in `CASE` | 6 |
| GEN-08 | Integer division in rates (`count_a / count_b`) | Rounds to whole numbers (often 0) | Cast the numerator to a decimal type before dividing | 6 |
| GEN-09 | Date ranges using `BETWEEN` with timestamps, or an inclusive end like `23:59:59` | Misses or double-counts boundary rows | Half-open range: `>= start AND < next_period_start` | 6 |
| GEN-10 | Joining a high-cardinality child table (events, lines, history) before aggregating | Multiplies parent amounts (fan-out), so sums are inflated | Aggregate the child to the join grain first, then join | 8 |

## 2. Filtering and joins

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| GEN-11 | Functions on a filtered column (`YEAR(col)`, `CAST(col AS date)`, `UPPER(col)`, `TRIM(col)`) | The engine must read every row instead of using an index, partition or clustering | Rewrite as a range on the raw column, or transform the parameter instead | 8 |
| GEN-12 | Functions or expressions in join conditions | Same as GEN-11 for joins; slow and often a sign of dirty keys | Join on raw, aligned keys; clean keys once upstream | 8 |
| GEN-13 | Comparing different data types (number to text, date to text) | Hidden conversions on every row; can block indexes or fail on bad values | Align types; cast the literal or parameter, not the column | 8 |
| GEN-14 | Arithmetic on a filtered column (`amount * 1.1 > x`) | Same as GEN-11 | Move the arithmetic to the other side when mathematically safe | 6 |
| GEN-15 | Leading wildcard `LIKE '%text%'` | Cannot use ordered access; reads every row | Prefix search where possible, or a search-specific feature | 5 |
| GEN-16 | `OR` across different columns | Often forces a full read | Split into `UNION ALL` branches, or restructure | 5 |
| GEN-17 | Catch-all optional filters (`param IS NULL OR col = param`) | One plan must serve every case; usually the slow one | Separate statements or dynamically built filters | 5 |
| GEN-18 | Filters applied after aggregation or late in the query | Aggregates rows that are thrown away later | Filter before `GROUP BY` and before joins when logically safe | 7 |
| GEN-19 | `HAVING` with a condition that is not about an aggregate | Filters late | Move it to `WHERE` | 4 |
| GEN-20 | Correlated subquery in `SELECT` or `WHERE` | Can run once per outer row | Join, `EXISTS`, window function or pre-aggregation | 7 |
| GEN-21 | `IN (SELECT …)` against a large table | Can be slower and less clear than an existence check | `EXISTS` with a correlation | 4 |
| GEN-22 | Long literal `IN (…)` lists (hundreds of values) | Slow parsing and planning | Load the values into a table and join | 4 |

## 3. Cost and repeated work

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| GEN-23 | `SELECT *` | Reads and moves columns nobody uses; on columnar warehouses you pay for every column read | List the needed columns | 7 |
| GEN-24 | Wide rows or large text/JSON columns carried through joins | More memory, sorting and transfer | Project only needed columns early; add large columns at the end | 5 |
| GEN-25 | `UNION` where duplicates are impossible or acceptable | Adds a de-duplication step | `UNION ALL` | 6 |
| GEN-26 | `DISTINCT` and `GROUP BY` in the same query block | Duplicate work | Keep only the one that defines the grain | 4 |
| GEN-27 | `ORDER BY` in intermediate steps (subqueries, CTEs, staging loads) | Sorting nobody uses | Sort only the final result | 4 |
| GEN-28 | `GROUP BY` with more columns than the reporting grain | Larger groups, more work, risk of wrong grain | Group by the true grain; join descriptive columns afterwards | 5 |
| GEN-29 | The same large table or view read several times | Repeated scans | Read once into a filtered intermediate result and reuse it | 7 |
| GEN-30 | Large sorts or hash work (`DISTINCT`, `GROUP BY`, `ORDER BY`, window functions) on wide or huge row sets | Memory pressure and spilling to disk | Reduce rows and columns first; pre-aggregate | 6 |
| GEN-31 | Window functions over the full table | Large sort per partition | Filter and narrow before windowing | 4 |
| GEN-32 | Parsing JSON, XML or semi-structured values in filters or joins | Parses every row | Extract the values once into columns | 5 |
| GEN-33 | Row-by-row processing (loops, cursors, one query per row) | Orders of magnitude slower than set-based SQL | A single set-based statement | 8 |

## 4. Safety of data-changing statements

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| GEN-34 | `UPDATE` or `DELETE` without `WHERE` | Changes every row | Confirm intent; add the filter | 10 |
| GEN-35 | `TRUNCATE`, `DROP`, `ALTER` | Irreversible or breaking for downstream users | Confirm intent, permissions, dependants and rollback | 8 |
| GEN-36 | Large `UPDATE`/`DELETE` in one statement | Long locks, large logs, slow rollback | Batch the change with a safe checkpoint | 7 |
| GEN-37 | Several `UPDATE`s of the same table in sequence | Repeated full passes | One `UPDATE` with `CASE` where logically safe | 5 |
| GEN-38 | `MERGE` where the source may have duplicate keys | Errors or unintended multiple updates | De-duplicate the source; consider separate `INSERT` and `UPDATE` | 6 |
| GEN-39 | `INSERT` without a column list | Breaks or silently misaligns when columns change | List the target columns | 6 |
| GEN-40 | Any data-changing statement in what should be a read-only analysis | Analysts' queries should not change source data | Remove it, or move it to a reviewed process with the data owner | 7 |

## 5. Maintainability and readability

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| GEN-41 | The same expression or `CASE` repeated | Easy to change one copy and miss another | Compute once (CTE, derived column, lookup) | 5 |
| GEN-42 | Large inline `CASE` mappings | Business mappings hidden in code | Lookup table or one named CTE | 4 |
| GEN-43 | Deeply nested subqueries | Hard to read and test | Named CTEs or clear intermediate steps | 4 |
| GEN-44 | Many layered intermediate tables, each feeding the next | Hard to follow; extra writes | Combine steps unless a step removes repeated work | 4 |
| GEN-45 | Unqualified columns in multi-table queries | Ambiguous; breaks when a column is added | Prefix every column with a table alias | 4 |
| GEN-46 | Tables without schema (or catalog) qualification | Depends on the session default | Fully qualify object names | 3 |
| GEN-47 | Hard-coded business values (status codes, dates, thresholds) | Silent drift from the official definition | Parameters, a lookup table, or a named constant; check the team's canonical definition | 4 |
| GEN-48 | Large blocks of commented-out SQL | Noise; readers can't tell what's live | Delete; version control keeps history | 2 |
| GEN-49 | Engine hints (join, index, parallelism or recompile hints) | Can help once and hurt after data changes | Keep only with evidence from a query plan; explain why in a comment | 4 |
| GEN-50 | Deep `OFFSET` pagination | Reads and discards all skipped rows | Keyset pagination (continue after the last key seen) | 4 |

## 6. Process

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| GEN-51 | Performance or cost findings with no query plan or profile supplied | Pattern review is an estimate, not a measurement | Recommend checking the plan or profile with the platform's tool before shipping | 5 |
