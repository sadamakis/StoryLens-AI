# [[DOMAIN_NAME]] — data gotchas

> Known traps that make numbers wrong. Each entry: the symptom, the cause, and the fix.
> Most entries arrive through the feedback inbox.

## Fields that don't exist (assistants have invented them before)
- <field name> — does not exist; use <correct field> instead.

## Join keys with different names on each side
| Left table.column | Right table.column | Note |
|---|---|---|
| <a.customer_id> | <b.cust_no> | <same concept, different name> |

## Values that mean something non-obvious
- <column = value> means <meaning>.

## Stale or deprecated tables
- <table> — stopped updating on <date>; use <replacement>.

## Grain traps
- <table> has <n> rows per <entity>; aggregate or filter before joining.
