# StoryLens core — do not edit

Everything in `.storylens/` and `tools/storylens/` is managed by StoryLens and is replaced when the
team runs `storylens update`. Local edits here will cause merge conflicts or be lost.

To customize behaviour, use the team-owned extension points instead:

| You want to… | Edit |
|---|---|
| Change team context, rules, metrics, gotchas | `knowledge/` |
| Add or fix table documentation | `data-dictionaries/` |
| Add an approved query | `canonical-queries/` |
| Change connections, domains, tiers, staleness | `storylens.yaml` |
| Change a template answer (AI tools, Git host, outputs) | `storylens update --change-answers` |
| Customize a core agent | `overrides/<agent-name>.md`, then `storylens build` |
| Add a team agent | `agents/<agent-name>.md`, then `storylens build` |

| Folder | Contents |
|---|---|
| `agents/` | Core agent definitions; `storylens build` generates each AI tool's files from them |
| `skills/` | Methods and rules agents read (for example `skills/sql-review/`) |
| `evals/` | Test cases for the core agents |
| `docs/` | Team standards: contributing, review, feedback loop, data dictionary, canonical query, agents, agent testing |
| `templates/` | Starting points copied by the CLI and agents: table file, canonical query, feedback item, domain files, agent, personal preferences |
