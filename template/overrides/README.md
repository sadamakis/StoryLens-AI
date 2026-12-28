# Agent overrides

Team rules for StoryLens core agents. Create `overrides/<agent-name>.md` (for example
`overrides/sql-reviewer.md`) with plain markdown. `storylens build` adds it to the agent under
"Team additions", and those rules take precedence over the core instructions.

Use overrides for team conventions, not facts: facts belong in `knowledge/`, `data-dictionaries/` and
`canonical-queries/`, where every agent can use them. After editing, run `storylens build`.
