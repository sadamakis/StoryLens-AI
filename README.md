# StoryLens

> **From trusted data to executive stories.**

StoryLens is a template that makes AI coding assistants (GitHub Copilot, Claude Code, Cursor) expert in a
team's data: its databases, definitions, approved queries and reporting standards. A plain-English business
question then gets a correct, executive-ready answer on the first try.

It works for any company, team, database platform (SQL Server, Snowflake, Databricks, PostgreSQL, Redshift,
BigQuery, Oracle) and Git host (GitHub, Azure DevOps, GitLab). Teams deploy it by answering a few questions,
and keep receiving improvements with `storylens update` without losing their own content.

Architecture and rationale: [docs/adr/0001-architecture.md](docs/adr/0001-architecture.md).

## Deploy for a new team

**Step-by-step guide, with a check after every step: [docs/deploy-new-team.md](docs/deploy-new-team.md).**
The summary below explains what the bootstrap script does.

Requirements: Python 3.10+ and Git.

| Windows (PowerShell) | macOS / Linux |
|---|---|
| `.\bootstrap.ps1` | `./bootstrap.sh` |

The bootstrap script:

1. Checks Python.
2. **Asks where the team repo should be created** and **where the Python virtual environment should live**,
   and warns if either is inside a cloud-synced folder (OneDrive, Dropbox, iCloud, Google Drive, Box).
3. Creates the virtual environment and installs Copier.
4. Runs the **team questionnaire** (company, team, domains, database platforms, AI tools, Git host,
   deliverable defaults, golden-metric tiers), then **shows a summary of every answer** and asks for
   confirmation before anything is created. Answers are saved in the team repo's `.copier-answers.yml`.
5. Installs the `storylens` command-line tool (with the PowerPoint/Excel packages unless the team switched
   both off), creates the domain folders, generates the agent files, records this machine's settings in
   `~/.storylens/local.yaml`, and creates `~/.storylens/personal.md` for personal preferences, linked into
   the team repo (git-ignored) so every AI tool reads it.
6. **Asks whether to use the company's own PowerPoint and Excel templates** (new team repos that make decks or
   workbooks). Press Enter to keep the neutral StoryLens templates; give a file path to use yours. Scripted:
   `-DeckTemplate` / `-WorkbookTemplate` (`--deck-template` / `--workbook-template`).
7. **Asks whether to track the team folder with Git** (needed to share it and to receive StoryLens
   updates; everything stays local until you upload it). If yes, it creates the repository on the
   team's default branch and saves a first version.
8. Runs `storylens doctor`.

Teammates joining an existing team repo clone it and run `tools/bootstrap/bootstrap.ps1` (or `.sh`) from it.
They only answer the machine questions.

Database passwords are never asked for by the bootstrap script or stored in any repo.

## What a team repo contains

| Path | Owner | Purpose |
|---|---|---|
| `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `.cursor/rules/` | StoryLens | Entry points for each selected AI tool |
| `storylens.yaml` | Team | Connections (no secrets), domains, golden-metric tiers, staleness |
| `knowledge/` | Team | Team context, per-domain business rules, metrics, gotchas, stakeholders, feedback inbox |
| `data-dictionaries/` | Team | One file per table |
| `canonical-queries/` | Team | Cheat sheets with golden metrics and reference SQL |
| `brand/` | Team | PowerPoint and Excel templates for deliverables and `theme.yaml`; seeded with the neutral StoryLens templates when decks or workbooks are on |
| `.storylens/` | StoryLens | Standards, templates, skills and the neutral deliverable templates (replaced on update) |
| `tools/storylens/` | StoryLens | The CLI (replaced on update) |
| CI file for the chosen Git host | StoryLens | Runs `storylens validate` on every pull request |

## The `storylens` command

| Command | What it does |
|---|---|
| `storylens validate` | Checks data dictionaries, canonical queries (including golden-metric conflicts), agents (contract, referenced paths, generated files in sync, owners), notebooks, the feedback inbox, secrets, links, large files, config and blocked terms. Also runs in CI and as an optional pre-commit hook. `--only placeholders` lists template text still to fill in (opt-in; used during setup). |
| `storylens build` | Generates each selected AI tool's agent files from `.storylens/agents/`, `agents/` and `overrides/`. `--check` only reports drift. |
| `storylens doctor` | Checks this machine: Python, virtual environment, Git, cloud-sync locations, database drivers for the team's platforms, PowerPoint/Excel packages and which deliverable templates are in use. |
| `storylens update` | Brings in the latest StoryLens template (merging when the template and team folder are in Git, otherwise replacing core files), keeps team content, then rebuilds and validates. |
| `storylens scaffold` / `add-domain` | Creates domain folders from the core templates, and `brand/` from the neutral templates when it is missing. |
| `storylens brand status` / `use` / `reset` / `layouts` | Shows, replaces (`--deck <file>`, `--workbook <file>`) or restores the team's PowerPoint and Excel templates; `layouts` maps StoryLens slide layouts to a company deck's layouts (`--write` saves the mapping). |
| `storylens query <connection> <file.sql>` | Runs read-only SQL (every statement checked; temporary tables allowed) and saves the result as CSV under `dev/`. |
| `storylens connect-test` / `secrets set` | Checks each connection with a read-only test query; stores this computer's username and password/token (keychain, never the repo). |
| `storylens import dictionary` / `canonical` / `knowledge` | Brings existing docs in as Draft: splits a multi-table dictionary into table files, copies canonical queries (fixing what validation needs), appends knowledge sections. `--dry-run` first. |
| `storylens register-machine` | Records this machine's virtual environment; creates personal preferences and the `.storylens-local` shortcuts agents use (`storylens`, `python`). |
| `storylens hash-term` / `scan-terms` | Maintains and checks a hashed list of terms that must never appear (for example client names). |

## Updating team repos

In a team repo, one command brings in the latest StoryLens and keeps the team's content:

```bash
storylens update                      # reuse the saved setup answers
storylens update --change-answers     # revisit the setup answers too
storylens update --template <path or Git URL>   # the template moved (for example into Git)
```

It picks the method automatically:

| Situation | Method |
|---|---|
| Template in Git (tagged releases) **and** team folder tracked by Git with a saved version | **Merge** (`copier update`): template changes are merged, even into files the team edited; clashes are marked for review |
| Otherwise (for example while the template is a plain folder) | **Replace** (`copier recopy`): StoryLens core files are replaced with the latest version |

In both cases team-owned files (`README.md`, `storylens.yaml`, `OWNERS.md`, `knowledge/team.md`,
`knowledge/conventions/`, the indexes) are created once and never overwritten, and files the template doesn't
produce (domain knowledge, data dictionaries, canonical queries, team agents, overrides) are never touched.
Afterwards it runs `storylens scaffold`, `build` and `validate`. It refuses to run when a Git-tracked team folder
has unsaved changes, and asks for confirmation when the folder isn't tracked by Git (nothing can be undone).

To release template changes once StoryLens is in Git: run the tests, commit, and tag `vX.Y.Z`; teams pick a
version with `storylens update --vcs-ref vX.Y.Z`.

## Developing StoryLens

### Change routine

All changes are made in this repository, never directly in a team repo. Team repos are only for testing
and receive changes through `storylens update`.

1. Change files here.
2. Run the tests (below); all must pass.
3. Commit, and tag a release `vX.Y.Z` when team repos should receive the change (`storylens update` uses
   the latest tag). Patch = fixes, minor = new features, major = changes that need team action.
4. In the test team repo: save its work (`git add -A`, `git commit`), run `storylens update`, review the
   changes, commit, reload the editor and test.

This repository uses a repository-only Git identity (`git config --local user.email`) so no employer
name appears in its history.

### Setting up the development environment
```powershell
py -3 -m venv $HOME\.venvs\storylens-dev
& $HOME\.venvs\storylens-dev\Scripts\python.exe -m pip install -r requirements-dev.txt
& $HOME\.venvs\storylens-dev\Scripts\python.exe -m pytest
```

| Test file | Covers |
|---|---|
| `tests/test_validators.py` | Each validation rule: passes on good input, fails on the specific defect |
| `tests/test_agents.py` | Agent contract, `storylens build` output per AI tool, overrides, drift detection, stale-file cleanup, large-file check |
| `tests/test_render.py` | Renders the template across Git hosts, AI tools, platforms and output options; each result must pass `storylens validate --strict` |
| `tests/test_update.py` | `storylens update`: merges when everything is in Git, replaces from a plain folder (including a moved template), keeps team content, regenerates agents, refuses with unsaved changes |
| `tests/test_template_hygiene.py` | No blocked term appears anywhere in this repo (including inside Office files); every question has help text |
| `tests/test_brand.py` | Neutral templates (layouts, tabs, named ranges, metadata), `storylens brand status/use/reset/layouts`, the `storylens.office` deck and workbook helpers |
| `tests/test_db.py` | Read-only checker (allowed and blocked SQL per platform), statement splitting, `storylens query` and `connect-test` end to end on SQLite |
| `tests/test_import.py` | `storylens import` for dictionaries, canonical queries and knowledge sections; imported files pass validation |

### Deliverable templates

`template/.storylens/brand/deck.potx` and `workbook.xlsx` are generated by `scripts/build_brand.py` (python-pptx
and openpyxl; no company assets). Change the script, not the files, then rebuild:

```powershell
& $HOME\.venvs\storylens-dev\Scripts\python.exe scripts\build_brand.py
```

The output is byte-for-byte reproducible (fixed metadata and dates). Open both files in PowerPoint and Excel to
check them before releasing. Teams receive improved defaults in `.storylens/brand/`; their own `brand/` files
change only when they run `storylens brand reset`.

### Blocked terms

`blocked-terms.sha256` lists hashes of words that must never appear in this repository (company names,
people, servers). Add one with `storylens hash-term --append blocked-terms.sha256` (the input is hidden).
The hygiene test fails if any listed term appears in a file, a file name, or inside an Office document.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Skeleton, questionnaire, CLI validators, CI for three Git hosts, bootstrap, tests | ✅ |
| 2a | Agent pipeline (write once, `storylens build` for Copilot, Claude Code, Cursor), agent contract, first core agent: SQL Reviewer with generic + platform rules and evals | ✅ |
| 2b | StoryLens Setup agent: resumable interview that fills the team's knowledge (team, domains, connections without passwords, tables from pasted column lists, rules, metrics and golden numbers, stakeholders, owners, deliverable templates) | ✅ |
| 3 | Neutral PowerPoint and Excel templates, `storylens brand` to switch to company templates (asked at setup), deck and workbook skills, `storylens.office` helpers | ✅ |
| 2c | Domain Analyst agent generated per domain (SQL, notebook analysis, decks and workbooks from `brand/`, tied to golden metrics) | ✅ v0.4 |
| 4a | Read-only query execution (`storylens query`, `connect-test`, keychain secrets), company deck layout mapping, cross-connection routes, `storylens import` | ✅ v0.5–v0.7 |
| 4b | Drafting table files straight from the catalog; query execution for BigQuery, Redshift and Oracle; more SQL platform rules | Planned |
| 5 | Fictional sample domain and evals | Planned |
