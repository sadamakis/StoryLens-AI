# SQL Server rules

> SQL Server, Azure SQL and Synapse dedicated pools. Read after `generic.md`.
> Plan tool: the **actual execution plan** (SSMS "Include Actual Execution Plan", or `SET STATISTICS IO, TIME ON`).

## Contents

1. Engine-specific patterns (MSSQL-01 to MSSQL-12)
2. Suggestions for the database owner (MSSQL-13 to MSSQL-16)

## 1. Engine-specific patterns

| ID | Pattern to look for | Why it matters | Fix | Sev |
|---|---|---|---|---|
| MSSQL-01 | `WITH (NOLOCK)` or `READ UNCOMMITTED` | Can return missing, duplicated or uncommitted rows | Use the normal isolation level or read-committed snapshot. If team conventions require `NOLOCK` on a reporting server, follow them and note the risk | 6 |
| MSSQL-02 | Scalar user-defined functions in `SELECT`, `WHERE` or joins | Often run once per row and block parallelism | Inline the logic, use an inline table-valued function or `CROSS APPLY` | 7 |
| MSSQL-03 | Table variables (`DECLARE @t TABLE`) holding many rows | Poor row estimates lead to slow plans | Temp tables (`#t`), which have statistics and can be indexed | 6 |
| MSSQL-04 | Large temp tables used in joins/filters without indexes | Repeated full scans of the temp table | Create, load, then index on the join/filter columns | 6 |
| MSSQL-05 | A CTE referenced several times | SQL Server re-runs the CTE for every reference | Materialize once into a temp table | 5 |
| MSSQL-06 | Cursors or `WHILE` loops doing row-by-row work | Very slow (see GEN-33) | Set-based statements | 8 |
| MSSQL-07 | Linked-server or four-part names (`server.db.schema.table`) | Filters may not be pushed to the remote server; whole tables travel over the network | Push filters with `OPENQUERY`, pull only needed rows once into a temp table, then join locally | 7 |
| MSSQL-08 | The same remote object joined or queried several times | Repeated remote pulls | Pull a filtered snapshot once into a temp table | 7 |
| MSSQL-09 | `MAX(date)` "latest snapshot" lookups on large or remote views inside joins | Recomputed per use | Resolve once into a variable | 5 |
| MSSQL-10 | `ISNUMERIC()` for validation | Accepts values like `'$'`, `'.'`, `'1e5'` | `TRY_CAST` / `TRY_CONVERT` to the exact type | 6 |
| MSSQL-11 | `VARCHAR` columns compared with `N'…'` literals or `NVARCHAR` parameters | Implicit conversion of the column blocks index seeks | Match the literal or parameter type to the column | 7 |
| MSSQL-12 | Parameterized procedures on skewed data (parameter sniffing) | One cached plan is reused for very different inputs | Targeted `OPTION (RECOMPILE)`, `OPTIMIZE FOR`, or separate branches; verify with the plan | 5 |

## 2. Suggestions for the database owner

Report these as suggestions for whoever owns the database. Analysts usually cannot create indexes or
change statistics.

| ID | Pattern to look for | Why it matters | Suggestion | Sev |
|---|---|---|---|---|
| MSSQL-13 | Large joins or filters on columns that are probably not indexed | Full scans | Index the join and filter columns; filtered indexes for very selective filters | 5 |
| MSSQL-14 | Selective filters that then fetch many extra columns | Many key lookups | A covering index with well-chosen `INCLUDE` columns (avoid very wide indexes) | 4 |
| MSSQL-15 | Recently bulk-loaded or highly skewed tables | Out-of-date statistics give bad plans | Update statistics on the affected columns | 4 |
| MSSQL-16 | Large sorts, hashes or spills to `tempdb` visible in the plan | Memory pressure | Reduce row width and rows first (GEN-30), then consider indexes on sort/group keys | 5 |
