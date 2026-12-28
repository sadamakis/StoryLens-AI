# ADR 0001: StoryLens architecture

**Status:** Accepted · **Date:** 2026-12-21
**StoryLens:** from trusted data to executive stories.

## Context

An internal prototype showed that an AI assistant grounded in a team's knowledge produces executive-ready analytics on the first attempt. That knowledge is team memory, data dictionaries, canonical queries with golden metrics, agents, skills, a project workspace and a feedback loop. However, the prototype was tied to one company, one team, one database platform, one AI tool and one Git host. Company and domain references ran through its agent, skill and memory files, its validation rules were written specs that nothing ran, and its Office templates were branded.

**Goal:** a privately shared template that works for any company, team, database platform, AI tool and Git host. A team deploys it by answering guided questions and keeps receiving core updates.

## Decision drivers

1. No company branding anywhere in the template, including inside Office files.
2. Teams receive core updates without losing their own content.
3. Works with any database platform, AI tool and Git host.
4. Credentials are per user and local, and the agent never sees them.
5. Reproducible on any machine: choices that differ per machine (repo path, venv path) are asked, never assumed.
6. Python-only runtime.
7. Small context that is always loaded, with everything else loaded on demand.

## Options considered

| Option | Verdict |
|---|---|
| GitHub "template repository" (one-time copy) | Rejected: no update path, and GitHub only |
| Cookiecutter | Rejected: no update path |
| **Copier template + team-owned content + bundled command-line tool (CLI)** | **Chosen:** `copier update` does a three-way merge using the answers saved at deploy time |
| Distribute agents as a pip package or plugin only | Rejected for now: AI tools find agents from files in the repo. The CLI is still a Python package, bundled inside each repo. |

## Decision

### 1. Four layers

| Layer | Owner | Updated by | Contents |
|---|---|---|---|
| **Core** | StoryLens maintainers | `copier update` | Core agents, skills, prompts, validators, CLI, CI, neutral templates |
| **Brand overlay** (optional) | Company | The team | `brand/`: theme, `.potx`, `.xlsx`, logo |
| **Team pack** | Team | Team PRs | `knowledge/`, `data-dictionaries/`, `canonical-queries/`, domain agents, overrides |
| **Personal** | Each person | That person | `~/.storylens/personal.md`, `~/.storylens/local.yaml` (never committed); preferences linked into each team repo as git-ignored `.storylens-local/personal.md` so every AI tool can read them |

Rule: teams never edit core files. They customize through extension points: `overrides/<core-agent>.md`, `storylens.yaml` and `brand/`. Team paths are created once and then skipped on update (`_skip_if_exists`).

### 2. Deployment: team questions vs. machine questions

| Stage | Tool | Asks | Stored in |
|---|---|---|---|
| 0. Machine bootstrap | `bootstrap.ps1` / `bootstrap.sh` | Python 3.10+, **repo path**, **venv path**; warns if either is in a cloud-synced folder (OneDrive, Dropbox, iCloud, Google Drive) | `~/.storylens/local.yaml` |
| 1. Team template | `copier copy` | Company, team, domains, database platforms, AI tools (default: Copilot + Claude Code), Git host, output toggles (on by default), golden-metric tiers, staleness, shared-docs location; later phases add the sample pack and own templates or logo | `.copier-answers.yml` (committed) |
| 2. Knowledge interview | `storylens-setup` agent + `/onboard`, `/add-database`, `/add-domain`, `/onboard-table` | Connection details and sign-in method per connection, what each user needs installed, data modeling (grain, keys, snapshots vs. events, slowly changing dimensions, active flags), glossary, metrics, audiences, gotchas | `storylens.yaml`, `knowledge/`, `data-dictionaries/` via PR |
| Joining teammate | `bootstrap` → `storylens doctor` | Machine questions only | Local |

The interview is resumable: it tracks progress in `knowledge/onboarding-checklist.md`.

### 3. Team repo layout (generated)

```
<team>-storylens/
├── AGENTS.md                      generated entry point (all AI tools)
├── CLAUDE.md                      generated (if Claude Code selected) — imports AGENTS.md
├── storylens.yaml                 team config: connections (no secrets), domains, output standards, style
├── .copier-answers.yml            template answers (do not edit by hand)
├── .storylens/                    CORE — managed by copier update
│   ├── agents/  skills/  prompts/  instructions/  schemas/
├── tools/storylens/               CORE CLI (Python package, installed into the venv by bootstrap)
├── agents/                        TEAM domain agents (source)
├── skills/                        TEAM skills (source)
├── overrides/                     TEAM extension points for core agents
├── knowledge/
│   ├── team.md                    always loaded; ≤ ~150 lines
│   ├── domains/<domain>/          business-rules, metrics, gotchas, stakeholders, analysis-patterns
│   ├── conventions/               coding.md (notebook / Excel / chart standards)
│   └── feedback/inbox/            one file per correction → triage → PR
├── data-dictionaries/<connection>/<database>/<schema>/<table>.md   (+ index.md at each level)
├── canonical-queries/<domain>/<concept>.md + sql/                  (golden metrics + tiers)
├── brand/                         theme.yaml, deck.potx, workbook.xlsx, logo (neutral by default)
├── evals/<domain>/questions.yaml  benchmark questions + expected answers
├── docs/                          getting-started, contributing, review, owners
├── dev/                           gitignored project workspaces (agent "reboot" README pattern)
└── generated adapters + CI for the selected tools/host:
    .github/{copilot-instructions.md, agents/, prompts/, skills/, instructions/}
    .claude/{agents/, skills/, commands/}   .cursor/rules/
    .github/workflows/ | azure-pipelines.yml | .gitlab-ci.yml
```

### 4. Write once, generate an adapter per AI tool

- Agents are written once in a tool-neutral form (YAML front matter + markdown body): core agents in `.storylens/agents/`, team agents in `agents/`. Team changes to a core agent go in `overrides/<name>.md`, which the build appends under "Team additions" with precedence.
- `storylens build` generates `.github/agents/<name>.agent.md` (Copilot), `.claude/agents/<name>.md` (Claude Code) and `.cursor/rules/agent-<name>.mdc` (Cursor) for the selected tools. Neutral tool names (`read`, `search`, `edit`, `execute`, `web`, `todo`, `agent`) are translated per tool. A `platform_context` template adds the rule files for the team's database platforms and states which platforms have none.
- Generated files are committed, so each tool works with nothing to run. They carry a "Generated by `storylens build`" marker; the build removes stale generated files and never touches hand-written ones. `storylens validate` fails when they drift from the source, so CI catches it.
- Agents point to sources with backticked repo-relative paths (validated to exist), never markdown links, because the generated files live in other folders.
- Cursor has no custom agents, so an agent becomes a rule it can apply when relevant. This is documented.
- Skills (`.storylens/skills/<name>/SKILL.md` plus rule files) are read by agents through explicit paths. Native skill discovery adapters may be added later.

### 5. Context strategy

- Always-loaded context (`AGENTS.md` + `knowledge/team.md`) stays under about 200 lines and acts as a router.
- Dictionaries and canonical queries have `index.md` files. Agents read the index, then only the files they need.
- Large files are read by section. `storylens validate` warns when a knowledge, dictionary, query, agent or skill file exceeds a configurable size (default 15 KB) without a `## Contents` list near the top. Rule libraries are written as compact tables to stay under that size.
- Rules scoped by file path (for example `**/*.sql` gets the dialect rules) are generated as `.instructions.md` with `applyTo`.

### 6. Database abstraction

- `storylens.yaml` → `connections:` each has a name, platform, host or account, database or catalog, sign-in method and a read-only expectation.
- `storylens.db.connect("<name>")` returns a DB-API connection with the native driver; `storylens query` runs a `.sql` file and saves CSV under `dev/`. Optional extras per platform: `[sqlserver]`, `[snowflake]`, `[databricks]`, `[postgres]`, `[redshift]`, `[bigquery]`, `[oracle]`. Execution is implemented for SQL Server, Snowflake, PostgreSQL, Databricks and SQLite; the others fall back to "run it in your own tool".
- **Read-only, twice:** a statement checker allows reads, session settings and temporary tables only, and the session is rolled back at the end. Results stay under `dev/` (never committed).
- Dialect skills: `sql-<platform>.md` (temp tables, `NOLOCK` only on SQL Server, `QUALIFY`, `TOP` vs. `LIMIT`, sampling, warehouse cost). SQL Optimizer rules = generic rules + dialect rules.
- `storylens introspect <connection>` reads `INFORMATION_SCHEMA` or the platform catalog and drafts dictionary entries (columns, types, row counts, sample values). If there's no connection, a manual path accepts pasted DDL or a CSV export.
- Joins across connections: declared per pair as `routes:` in `storylens.yaml` (which connection the query runs on, the method such as a linked server, and how the other tables are named); validated. The default is to pull each source separately and merge in Python or Excel.

### 7. Credentials

Resolved in order: passwordless (integrated/Kerberos, SSO/OAuth in the browser, cloud CLI login) → OS keyring (`storylens secrets set|test|clear`, hidden prompt; Windows Credential Manager, macOS Keychain or Linux Secret Service) → environment variables (CI only). Plaintext `.env` files are not supported by default. The agent never asks for or shows secrets; it tells the user which command to run. Secret scanning runs in `storylens validate` and in pre-commit.

### 8. Knowledge lifecycle

- **Feedback loop:** `/log-feedback` → `knowledge/feedback/inbox/` → **Knowledge Curator** agent triages → fix PR → resolved.
- **Golden metrics:** each canonical concept lists the numbers that prove a query is right. Tiers are configurable; the default is Gold = executive-reported, Silver = senior management, Bronze = accepted analysis, plus Missing with a named owner. A conflict check runs on any change, and a lower tier never overrides a higher one.
- **Staleness:** `Last validated` / `Last tied out` dates are checked against a configurable age limit.

### 9. Project workspace

`dev/YYYYMMDD <Project>/` keeps deliverables at the top level and working files in `sql/ build/ inputs/ _work/ render/ archive/`. An agent "reboot" `README.md` (Ask, Status, Deliverables, Cheat sheet, Numbers delivered, Decisions, How to rebuild, Open items) lets a new session resume with no chat history. The shared-docs location (SharePoint, Confluence, a drive) is configurable.

### 10. Output standards (on by default, switchable per team)

- Notebook-first analysis: Title → Setup → Data pull → Data quality → Analysis → Visuals → Takeaways.
- Reproducible Excel: SQL → `Raw_*` → `Input_*` → `Parameters`/`Calc_*` formulas → report tabs; no numbers computed only in Python.
- Decks are built from the team's `brand/deck.*` and read the saved workbook values.
- Neutral theme: navy `#1F2A44`, teal `#0F766E`, steel `#3B6E8F`, amber `#D97706`, red `#B42318`, charcoal `#333F48`, gray `#9CA3AF`, light gray `#E5E7EB`; Arial.
- The neutral `deck.potx` (11 named layouts) and `workbook.xlsx` (README, Parameters, SQL, Raw_Data, Calc, Report; named styles) are generated from scratch by `scripts/build_brand.py` with python-pptx and openpyxl, with fixed metadata so builds are reproducible. No company assets are reused.
- **Core defaults vs. team copy.** The defaults ship in `.storylens/brand/` (core, updated). `storylens scaffold` copies them into `brand/` (team-owned) when decks or workbooks are on and the files are missing. Bootstrap and the StoryLens Setup agent ask whether to use the company's own templates; `storylens brand use|reset|status` switches and reports. Updates never overwrite `brand/`.
- **Skills.** `.storylens/skills/deck/` and `workbook/` describe layouts, story rules (takeaway titles, source line, numbers from the saved workbook) and the workbook refresh contract. `storylens.office` (extra `[office]`: python-pptx, openpyxl) gives agents helpers for slides, hairline tables, themed charts, key numbers and slide rendering for a visual check. Agents run build scripts through `.storylens-local/python`.

### 11. Validation and CI

`storylens validate` checks:

- Required sections in dictionaries, canonical queries, feedback items and agents
- Frontmatter schemas and internal links
- Secrets
- Notebook structure
- Staleness
- That generated adapters match their source

The same command runs in GitHub Actions, Azure Pipelines and GitLab CI, and optionally in pre-commit.

**The template repo additionally runs:**

- A render matrix: platform × AI tool × Git host, plus with and without the sample pack. Each generated repo must pass validation.
- A blocklist scan for brand terms across all files, including the XML inside Office files.

### 12. Versioning and updates

- Template releases are semver git tags; teams run `copier update`. Breaking changes ship with Copier migrations and changelog notes.
- The template source starts at a local path, so its location can move to a private git URL later without changes.

### 13. Agent contract, answers and testing

- **One job per agent.** Every agent definition has `Job`, `Triggers`, `Out of scope`, `Sources`, `Workflow`, `Output` and `Stop rules` sections, a "Use when:" description and the minimum tools it needs. `storylens validate` enforces the contract. Each agent has an owner under `agent_owners` in `storylens.yaml` (warning when missing).
- **Agents hold method, not facts.** Business rules, metrics, table meaning and approved queries live in `knowledge/`, `data-dictionaries/` and `canonical-queries/`; agents point to them. This is what lets a core agent work for any team.
- **Route by the evidence needed:** definition → domain knowledge; table meaning → data dictionary; approved query and expected numbers → canonical query; SQL review → SQL Reviewer.
- **Answer format:** answers that rely on team sources end with Evidence: sources actually read, scope and limits, gaps, confidence. "Configured", "documented" and "tested" are kept distinct; denied access is reported, never worked around.
- **Testing:** each core agent ships evals (`.storylens/evals/<agent>.yaml`) covering loading, retrieval, reasoning, handoff and delivery, including failure paths. Results are recorded per run (AI tool and version, model, files read, expected vs. observed, reviewer). Release needs a fresh-session smoke test, two approvals and a rollback note.
- **Core agents:** SQL Reviewer (method only; no connection needed) and **StoryLens Setup**, a resumable interview that writes the team's knowledge (progress in `knowledge/onboarding.md`; never handles credentials or connects to databases). Next: a **Domain Analyst** agent generated once per domain, combining notebook analysis and standalone SQL modes with the domain's rules, dictionaries and golden metrics. This is the reusable form of a team-specific analytics agent.

## Consequences

**Positive:**
- One maintained core with many teams.
- Updates are safe because core and team content are clearly separated.
- Works across AI tools, Git hosts and database platforms.
- Starting a new database is much cheaper thanks to introspection.
- Validators actually run.

**Negative / risks:**
- Teams have to learn Copier.
- Generated adapters must be rebuilt (CI catches drift).
- Feature parity across AI tools is imperfect.
- Programmatic Office templates are plainer than designer-made ones.
- The render matrix grows with each option added.

## Open items

- Private git remote for the template (local path for now).
- Trademark check on "StoryLens" before sharing outside one company.
