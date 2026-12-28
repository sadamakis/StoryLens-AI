## Table: <schema.table>

**Status:** Draft | Validated
**Purpose:** <one sentence: what this table represents>
**Grain:** one row per <business entity + timeframe>
**Table type:** <snapshot | event/transaction | SCD2 | dimension | fact | view>

**Key columns:**

| Column | Type | Business meaning | Valid values / notes |
|--------|------|------------------|----------------------|
| <column> | <type> | <meaning> | <values, units, null meaning> |

**Join keys:** <column> → <other table>.<column> (note when names differ on each side)
**Common filters:** <typical WHERE patterns, e.g. current-record filter for SCD2>
**Gotchas:** <grain traps, data gaps, misleading values, stale periods>

**Example:**

```sql
-- A known-good query against this table
```

**Last validated:** YYYY-MM-DD by <name>
