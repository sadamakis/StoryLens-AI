# Team agents

Agents your team writes for its own work. Each file is one agent, written once for every AI tool:
`storylens build` generates the files Copilot, Claude Code and Cursor read.

1. Copy `.storylens/templates/agent.md` to `agents/<name>.md` (the file name must match `name`).
2. Fill in every section: Job, Triggers, Out of scope, Sources, Workflow, Output, Stop rules.
   Point to `knowledge/`, `data-dictionaries/` and `canonical-queries/` for facts; don't copy facts in.
   Use backticked repo-relative paths (for example `knowledge/team.md`), not markdown links.
3. Add an owner under `agent_owners` in `storylens.yaml`.
4. Run `storylens build`, then `storylens validate`.
5. Test it in a fresh session (`.storylens/docs/agent-testing.md`) before asking for review.

To change a StoryLens core agent, don't edit `.storylens/agents/`; write `overrides/<name>.md` instead.
Full guide: `.storylens/docs/agents.md`.
