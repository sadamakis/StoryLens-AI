# Data dictionary standard

> How to document tables so people and AI assistants use them correctly.
> Checked by `storylens validate` (locally, in pre-commit and in CI).

## Principles

1. **One table, one file.** Do not merge tables into a single file.
2. **Check before you create.** Search `data-dictionaries/` (or ask the assistant) before adding a file.
3. **Add, don't overwrite.** Add to the right section of an existing file. If you change something a
   colleague validated, call it out in the pull request.
4. **Structure matches the source.** `data-dictionaries/<connection>/<database>/<schema>/<table>.md`,
   where `<connection>` is the connection name in `storylens.yaml`.
5. **Keep the indexes current.** Each level can have an `index.md` listing its tables with a one-line
   purpose. Assistants read indexes first and open only the tables they need.

## File naming

- Use the table name exactly as in the source system, lowercase. No dates, authors, versions or prefixes.

## Required content

Start from [`../templates/data-dictionary-table.md`](../templates/data-dictionary-table.md).

| Field | Required | Why |
|---|---|---|
| `## Table: <schema.table>` heading | ✅ | Identifies the table |
| `**Purpose:**` | ✅ | One sentence on what the table represents |
| `**Grain:**` | ✅ | One row per *what* — the most common source of wrong numbers |
| `**Table type:**` | ✅ | Snapshot, event/transaction, slowly changing dimension (SCD2), dimension, fact, view |
| Column table with `Column` and `Type` headers | ✅ | Business meaning and valid values per column |
| `**Join keys:**` | ✅ | Which columns join to which tables (note asymmetric names) |
| `**Last validated:** YYYY-MM-DD` | ✅ | When someone last checked it against the source; warned when stale |
| `**Common filters:**` | Recommended | Typical `WHERE` patterns |
| `**Gotchas:**` | Recommended | Grain traps, data gaps, values that mean something non-obvious |
| Example ```` ```sql ```` block | Recommended | A known-good query |

## Drafts

The **StoryLens Setup** agent drafts table files from a pasted column list or DDL. Drafts are marked
`**Status:** Draft`. A person must confirm purpose, grain, business meaning and gotchas, and set
`**Last validated:**`, before the draft is treated as trusted.

## Corrections

If an entry is wrong, log it with `/log-feedback` (see [feedback loop](feedback-loop.md)) and fix it
through a pull request. Do not silently rewrite validated content.
