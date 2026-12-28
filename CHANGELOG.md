# Changelog

All notable changes to the StoryLens template. Versions follow semantic versioning; team repos pick them up
with `storylens update`.

## [1.0.0] — 2026-12-23

First official release: everything in 0.1.0 to 1.0.0-rc5, tested on two test teams (one fictional, one on
real SQL Server databases with company templates and imported documentation).

### Added
- `docs/deploy-new-team.md`: step-by-step deployment for a new team, with a check after every step.

### Changed
- The domain analyst reports the golden-metric tier tied to and its confidence separately (the tier describes
  the published source; confidence describes how sure the match is).
- The `storylens` command reports version 1.0.0.

## [1.0.0-rc5] — 2026-12-23

### Fixed
- Bar charts list categories top to bottom in the order given (they were reversed).
- Deck skill: cover and section titles stay on one line; company covers are narrower than they look.

## [1.0.0-rc4] — 2026-12-23

### Fixed (found building a deck and workbook from a company's own templates)
- Company Excel templates without the StoryLens cell styles: `office.open_workbook` adds the missing styles
  (`office.ensure_styles`), copying the header look from the template's own header cells and its font.
- `storylens brand layouts` matches layouts named with digits ("2 Column Content") and no longer claims an
  unmapped layout falls back to a blank slide (it must be mapped or not used).
- `storylens import dictionary` no longer repeats the source's overview table under "Imported notes".
- Links turned into text are written as `[text] (not imported: `path`)` and are restored automatically
  when a later import brings in their target (for example dictionaries imported before canonical queries).

## [1.0.0-rc3] — 2026-12-23

### Fixed (found importing and running a real team's documentation and queries)
- StoryLens no longer crashes when printing characters the console can't show (Windows code pages): they
  are replaced instead. Seen with `storylens import` and possible with query previews.
- The read-only checker allows `UPDATE`/`DELETE` on temporary tables, including through an alias
  (`UPDATE b SET … FROM #Base b`), common in SQL Server scripts. Permanent tables stay blocked, including
  `SELECT … INTO dbo.x` (it creates a table).
- A SQL fragment (starting with `FROM`, `WHERE`, `JOIN`, …) is reported as a fragment, not as a forbidden statement.

## [1.0.0-rc2] — 2026-12-23

### Fixed (found creating the second test team on real SQL Server databases)
- `storylens import dictionary` reads four-part linked-server names (`server.database.schema.table`): the table
  is filed under its own database and schema, with the server and the SQL name recorded.
- SQL Server: when ODBC Driver 18 rejects the server's certificate, `storylens query` / `connect-test` explain
  the two settings to choose from (`driver:` or `options: {TrustServerCertificate: "yes"}`) instead of only the
  driver's message. Connections accept `driver:` to pin an ODBC driver.
- Bootstrap also installs the database drivers for the team's platforms (a failed driver install is reported,
  not fatal).

## [1.0.0-rc1] — 2026-12-23

Release candidate: everything below, tested together on the test teams.

## [0.7.0] — 2026-12-23

### Added
- **`storylens import`** brings existing documentation in as Draft, without inventing anything:
  - `dictionary <file> --connection <name>`: splits a markdown file documenting many tables into one file per
    table (a section counts when it has a column table). Purpose, grain, table type, join keys (from "join key
    to …" descriptions), gotchas and an example query are picked up; everything else is kept under
    "Imported notes"; missing fields say "to confirm". Re-importing appends notes instead of overwriting.
  - `canonical <folder> --domain <slug>`: copies canonical-query files and the `.sql` files they link, adding
    what validation needs (status line, cheat sheet, a `Missing` golden-metric row when nothing is published,
    a reference-implementation section) and an index row.
  - `knowledge <file> --domain <slug> --into rules|gotchas|metrics|stakeholders [--section <heading>]`:
    appends a section for curation.
  - `--dry-run` shows the plan. Relative links to files that weren't imported become plain text.
- StoryLens Setup offers the import when a team already has documentation (dry run, confirm, import,
  validate, then the "to confirm" items).

## [0.6.0] — 2026-12-23

### Added
- **Company deck layouts.** `brand/theme.yaml` → `layouts:` maps StoryLens layout names (Key Numbers, Chart, …)
  to the layouts of a company deck; `office.add_slide` follows it. `storylens brand layouts` lists the deck's
  layouts and suggests a mapping (`--write` saves it). Switching or resetting the deck clears an old mapping.
  `office.key_numbers` draws text boxes when the layout has no Key Numbers placeholders. StoryLens Setup step 9
  walks through the mapping.
- **Cross-connection routes.** `routes:` in `storylens.yaml` declares an approved way to combine two connections
  in one query (for example a linked server): `between`, `run_on`, `method`, `reference`, `note`; checked by
  `storylens validate`. Without a route, analysts query each connection separately and merge the results.
  StoryLens Setup step 3 asks about it.

## [0.5.0] — 2026-12-23

### Added
- **Read-only query execution.** `storylens query <connection> <file.sql> --out dev/…/result.csv` runs SQL on a
  connection from `storylens.yaml` and saves the result as CSV (inside the repo, only under `dev/`, which is never
  committed). Every statement is checked first: reads, session settings and temporary tables only
  (`SELECT … INTO #t`, `CREATE TEMPORARY TABLE`, `DROP TABLE #t`); anything that writes, alters or executes
  procedures is refused. The session is rolled back at the end. Supported: SQL Server (Windows sign-in, Entra ID
  interactive, password), Snowflake (browser single sign-on, key pair, password), PostgreSQL, Databricks
  (OAuth or token) and SQLite files (samples and tests).
- `storylens connect-test [connection]`: opens each connection and runs a read-only `SELECT 1`.
- `storylens secrets set|clear <connection>`: this computer's username (in `~/.storylens/local.yaml`) and password
  or token (in the operating system's keychain; extra `[secrets]`). Never in the repo, never through the chat.
- Domain analysts run their SQL with `storylens query` when the connection works, and report the exact error
  otherwise (never retrying with another identity). StoryLens Setup may run `connect-test` and the column-list
  query (metadata only) with the user's agreement.
- `office.recalculate(path)` (Excel on Windows) and `office.formula_errors(path)` for workbooks.

### Fixed (found building a test deck with the Sales analyst)
- Single-series charts no longer get an automatic chart title that repeats the slide title; `title=` adds one.
- `office.chart(highlight=[i])` draws the bar the slide title talks about in the highlight colour.
- Deck skill: signed changes, "flat" instead of "-0.0", percentage points for rate changes.

## [0.4.0] — 2026-12-23

### Added
- **Domain Analyst**, one per domain (`sales-analyst`, `finance-analyst`, …), generated by `storylens build` from
  `.storylens/agents/domain-analyst.md`. Three modes: SQL (starting from approved canonical queries), analysis
  (notebook with data quality and takeaways) and deliverables (workbook and deck from `brand/` via the skills).
  It ties numbers to golden metrics or labels them "untied", stops on a failed tie-out, and hands questions
  from other domains to that domain's analyst. Ships with 7 evals.
- Per-domain agent definitions: `per_domain: true`, `generated_name`, and `[[DOMAIN_NAME]]` / `[[DOMAIN_SLUG]]`
  placeholders. Overrides apply to all domains (`overrides/domain-analyst.md`) or one (`overrides/sales-analyst.md`);
  one owner entry (`domain-analyst`) covers all domains.

### Note for existing teams
- Add `domain-analyst: <owner>` under `agent_owners` in `storylens.yaml` (validate warns until you do).

## [0.3.2] — 2026-12-23

Found by running the full StoryLens Setup interview on a test team.

### Added
- `storylens validate --only placeholders`: lists template text (`<…>`) still left in the team's knowledge,
  data dictionaries, canonical queries and `OWNERS.md`. Opt-in (a new repo is full of placeholders and CI
  runs `--strict`). StoryLens Setup uses it for status and in the final check.
- Domain `metrics.md` template has a **Golden numbers** line (value, period, where and when published, tier,
  or `Missing` with an owner). Once a canonical query exists, golden numbers live only there.

### Fixed
- StoryLens Setup step 8 also fills in `CODEOWNERS` (GitHub, GitLab) with the owners' handles, or says to set
  required reviewers in the branch policy (Azure DevOps).
- StoryLens Setup adds a link to new canonical queries in the domain README.
- `storylens update` corrects two more outdated comments in older `storylens.yaml` files (a keyring command
  that doesn't exist, and old setup command names).

## [0.3.1] — 2026-12-23

### Fixed
- StoryLens Setup keeps answers it can't write yet. A golden number given without its source and date, for
  example, used to exist only in the chat and was lost in a new conversation. It is now saved at once as a
  `Pending:` line under Where we stopped, and setup resumes from it by asking only for what's missing.
- StoryLens Setup runs `storylens validate` after any file change, including checklist edits.

## [0.3.0] — 2026-12-23

### Added
- **Neutral deliverable templates.** `.storylens/brand/deck.potx` (16:9, 11 named layouts: Title, Section,
  Title and Content, Two Columns, Comparison, Chart, Table, Key Numbers, Title Only, Closing, Blank) and
  `workbook.xlsx` (README, Parameters with named ranges, SQL, Raw_Data, Calc, Report; named styles), plus
  `theme.yaml` (colours, fonts, series palette). No company name, logo or data. Generated by
  `scripts/build_brand.py`.
- `brand/` (team-owned): `storylens scaffold` copies the neutral templates in when decks or workbooks are on
  and the files are missing; updates never overwrite it.
- `storylens brand status | use --deck/--workbook <file> | reset`: switch to the company's own templates
  (`.potx`/`.pptx`, `.xlsx`/`.xltx`; checked before copying) or back to the neutral ones.
- Bootstrap asks, for new team repos, whether to use the company's own PowerPoint and Excel templates
  (Enter keeps the neutral ones); `-DeckTemplate`/`-WorkbookTemplate` (`--deck-template`/`--workbook-template`).
- StoryLens Setup has a **Deliverable templates** step (step 9; the final check is now step 10) when the team
  makes decks or workbooks. Older checklists get the step inserted by the agent.
- Skills `.storylens/skills/deck/` and `workbook/`: layouts, takeaway titles, source lines, numbers from the
  saved workbook, the workbook refresh contract and formula rules, with example build scripts.
- `storylens.office` helpers (extra `[office]`: python-pptx, openpyxl): open the team's template, add slides
  by layout, key numbers, hairline tables with an optional total row, charts in the team's colours (value axis
  from zero), source lines, and PNG rendering on Windows for a visual check.
- `.storylens-local/python(.cmd)` shortcut so agents can run build scripts in the team's environment.
- `storylens update` installs the PowerPoint/Excel packages when they are missing; `storylens doctor` checks
  them and reports which templates are in use.

### Fixed
- StoryLens Setup's status line separates progress from the current step
  (`Setup: 3 of 10 steps done · now: step 5, …`) and counts steps from the checklist instead of assuming 9.
  Previously it could show "step 4 of 9" next to "3 of 9 steps done".
- The `AGENTS.md` setup reminder counts the checklist's steps instead of assuming 9.

## [0.2.4] — 2026-12-22

### Fixed
- StoryLens Setup resumes where you stopped: the checklist has a **Where we stopped** section (next question
  and postponed items), updated after every confirmed write; older checklists get it added by the agent.
  Previously a new chat went back to the first unchecked step.
- Domain `README.md` template has **Scope** and **Common questions** sections.
- `storylens update` also corrects the old `storylens.db.connect` example comment in `storylens.yaml`.

## [0.2.3] — 2026-12-22

### Fixed
- Agents can run StoryLens commands (for example `validate`) without an activated environment:
  `storylens register-machine` (run by the setup and by every update) writes per-person shortcuts
  `.storylens-local/storylens.cmd` (Windows) and `.storylens-local/storylens` (macOS/Linux), git-ignored.
  `AGENTS.md` and StoryLens Setup use them; `storylens doctor` checks them. Agents must never report a check as
  passed when the command couldn't run.

## [0.2.2] — 2026-12-22

### Fixed
- Every generated agent states the team's current database platforms in its "This team" section, so agents
  don't depend on opening a file to know them.
- `storylens update` removes the outdated "Platforms selected at deployment" comment that earlier versions
  wrote into `storylens.yaml` (team text is untouched).

## [0.2.1] — 2026-12-22

### Fixed
- `storylens.yaml` no longer records the platforms chosen at the first setup in a comment that goes stale when
  platforms change. StoryLens Setup reads the team's platforms and AI tools from `.copier-answers.yml`.

## [0.2.0] — 2026-12-22

### Added
- **StoryLens Setup** agent: a resumable interview, a few questions at a time, that writes the team's
  knowledge: team basics, domains, connections (how people sign in; never passwords), main tables drafted
  from a pasted column list, business rules and data traps, metrics and golden numbers (canonical queries
  when SQL is available), stakeholders and owners. Progress and open questions live in
  `knowledge/onboarding.md` (team-owned). Ships with 7 evals.
- `AGENTS.md`: every agent mentions once per conversation when setup isn't finished, and routes knowledge
  set-up questions to StoryLens Setup.

### Changed
- Removed references to commands that don't exist yet (credential storage and a connection helper); the
  docs now say plainly that StoryLens never stores passwords and people sign in with their usual method.

## [0.1.3] — 2026-12-22

### Changed
- `storylens update` runs its finishing steps (scaffold, build, link preferences, validate) through the newly
  updated tool (`storylens post-update`), so changes to those steps apply in the same update instead of one
  release later. (Updating from 0.1.1 to 0.1.2 did not create the preferences link for this reason.)
- `AGENTS.md` tells agents to open `.storylens-local/personal.md` by its path: it is git-ignored, so file
  search may not list it.

## [0.1.2] — 2026-12-22

### Changed
- Personal preferences are linked into each team repo as `.storylens-local/personal.md` (git-ignored), and
  `AGENTS.md`, `CLAUDE.md` and the Copilot and Cursor instructions point every AI tool to it. The VS Code
  user-instructions link from 0.1.1 was found but not applied to custom agents, and applied to every
  workspace; `storylens register-machine` removes it.
- `storylens update` also runs `register-machine`, so the link is refreshed with every update.

## [0.1.1] — 2026-12-22

### Changed
- `storylens update` explains accurately why the first update from a versioned template replaces files.
- Copier's closing message no longer says "Team repo created" during updates.

## [0.1.0] — 2026-12-22

First version under version control: everything below.

## [Unreleased] — First setup test fixes

### Changed
- Database platforms and AI assistants are typed as comma-separated names (for example
  `sqlserver, snowflake`) instead of picked from a list, which didn't work reliably in every terminal.
  Unknown names are rejected with the valid list; case, spacing and duplicates are tidied. Older team
  repos that saved these answers as lists are converted by `storylens update`.
- Personal preferences reach GitHub Copilot: `storylens register-machine` adds a short header to
  `~/.storylens/personal.md` and links it into the VS Code profile as a user instructions file
  (`prompts/storylens-personal.instructions.md`); `storylens doctor` checks the link. Copilot only reads
  files inside the open folder, so it previously reported the file as missing.
- New `storylens update` command: brings in the latest template and keeps the team's content. It merges when
  the template and team folder are in Git, otherwise replaces StoryLens core files; `--template` handles a moved
  template, `--change-answers` revisits setup answers; it then runs scaffold, build and validate.
- Template file names use short computed values (`is_github`, `has_copilot`, …) to stay well within the
  Windows 260-character path limit when StoryLens is cloned into a deep folder.
- `storylens doctor`: Git tracking is optional (information, not a warning); it warns when the template
  location no longer exists.
- The questionnaire ends with a summary of every answer and a confirmation before anything is created,
  with a warning when only one database platform is selected.
- The setup asks before tracking the team folder with Git (and explains why); if yes, it creates the
  repository on the team's default branch (it previously used the machine's Git default) and saves a
  first version. New `-NoGit` / `--no-git` option.

## [Unreleased] — Phase 2a

### Added
- Agent pipeline: agents are written once (`.storylens/agents/`, `agents/`), customized with `overrides/`,
  and `storylens build` generates Copilot, Claude Code and Cursor files. Stale generated files are removed;
  hand-written files are never touched.
- Agent contract checked by `storylens validate`: required sections, "Use when" description, known tools,
  referenced paths exist, generated files in sync, owner under `agent_owners`.
- First core agent, **SQL Reviewer**, with a SQL review skill: generic rules plus SQL Server, Snowflake,
  Databricks and PostgreSQL rules, and evals covering all five test layers.
- `AGENTS.md`: routing by evidence type, an Evidence section in every answer, read-large-files-by-section,
  never work around denied access.
- Large-file check (default 15 KB without a contents list), agent and agent-testing guides, agent template,
  `agent_owner` question, agent-change items in the pull-request template; bootstrap runs `storylens build`.

## [Unreleased] — Phase 1

### Added
- Copier questionnaire: company, team, domains, database platforms, AI tools (Copilot + Claude Code by
  default, Cursor optional), Git host (GitHub, Azure DevOps, GitLab or none), deliverable defaults
  (notebooks, reproducible Excel, PowerPoint), golden-metric tiers, staleness and shared-docs location.
- Generated team repo: `AGENTS.md` plus entry points for each selected AI tool, `storylens.yaml`, team
  knowledge, domain templates, data dictionary and canonical query standards and templates, feedback inbox,
  owners, CI and pull-request templates for the chosen Git host, optional pre-commit hook.
- `storylens` CLI: `validate`, `doctor`, `scaffold`, `add-domain`, `register-machine`, `hash-term`,
  `scan-terms`.
- Bootstrap scripts for Windows and macOS/Linux that ask for the repo and virtual-environment locations and
  warn about cloud-synced folders.
- Tests: validator rules, render matrix, `copier update` behaviour, blocked-term hygiene.
- ADR 0001: architecture.
