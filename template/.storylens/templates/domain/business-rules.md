# [[DOMAIN_NAME]] — business rules

> Definitions the data alone can't tell you. Answer each question once, precisely, so every analysis
> uses the same definition. Delete questions that don't apply; add your own.

## Entities and lifecycle
### What counts as "active"?
<definition, the exact filter, and exceptions>

### What counts as "new", "lost" or "closed"?
<definitions and the date field that decides it>

## Scope rules
### Which records are in or out of scope by default?
<e.g. exclude test accounts, internal entities, specific channels — and why>

### Which analyses must never mix certain segments?
<e.g. a metric that applies to one channel only>

## Time rules
### How are periods defined?
<calendar vs. fiscal, month-end snapshots, time zone, as-of dates>

### How do history and current records work?
<snapshot tables, slowly changing dimensions (current-record filter, point-in-time filter)>

## Ownership and attribution
### How is credit or ownership assigned?
<e.g. which team, person or channel gets credit, and the tie-break rule>
