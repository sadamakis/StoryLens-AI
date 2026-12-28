# Deploying StoryLens for a new team

> Step-by-step, from nothing to a working team repo with domain analysts. Follow the steps in order; each
> ends with a **Check** so you know it worked before moving on. Typical time: 30 minutes for steps 1–4,
> then the setup interview (step 5) at your own pace.

## Contents

0. What you need · 1. Get StoryLens · 2. Create the team repo · 3. Check the machine · 4. Open it in your AI
tool · 5. Setup interview (10 steps) · 6. Team rules for the agents · 7. First real test · 8. Share with the
team · 9. Keep it current · Troubleshooting

---

## 0. What you need

| Item | Why | How to check |
|---|---|---|
| Python 3.10 or newer | Runs StoryLens | `py -3 --version` (Windows) or `python3 --version` |
| Git, with your name and email set | Saves versions; needed for StoryLens updates | `git config user.name` |
| VS Code with GitHub Copilot (or Claude Code / Cursor) | Where the agents run | — |
| The database driver for each platform | Lets agents run read-only queries | SQL Server: Microsoft ODBC Driver 17 or 18 for SQL Server |
| Read-only access to the team's databases | Your normal sign-in (Windows, single sign-on, …) | Run a query in your usual tool |
| Optional: the company's PowerPoint (`.potx`/`.pptx`) and Excel (`.xlsx`) templates | Deliverables in company branding | Files with no confidential content |
| Optional: existing documentation (data dictionaries, canonical queries, business rules) as markdown | Imported instead of retyped | — |
| Optional, Windows: Microsoft PowerPoint and Excel | Agents render slides and recalculate workbooks to check them | — |

Decide two folders **outside** OneDrive, Dropbox, iCloud or Google Drive (sync can corrupt Git and Python
environments): where the team repo goes (for example `C:\work\sales-analytics`) and where its Python
environment goes (default `~/.venvs/<repo name>`).

## 1. Get StoryLens

Use the StoryLens folder (or clone it from where your organization keeps it). The latest official release
is used automatically.

**Check:** the folder contains `bootstrap.ps1`, `bootstrap.sh`, `copier.yml` and `template/`.

## 2. Create the team repo

From the StoryLens folder:

| Windows (PowerShell) | macOS / Linux |
|---|---|
| `.\bootstrap.ps1` | `./bootstrap.sh` |

Answer the questions. Press Enter to keep a default shown in brackets.

| Question | What to enter |
|---|---|
| Where should the new team repo be created? | A new, empty, local folder |
| Where should the Python virtual environment live? | Enter for the default |
| Company or organization name | As it should appear in docs |
| Team name / short machine name | For example `Sales Analytics` / Enter |
| Mission | One sentence, or Enter (the setup interview asks later) |
| Domains | Comma-separated, for example `Sales, Customer Success` |
| Database platforms | Comma-separated from the list shown, for example `sqlserver, snowflake` |
| AI coding assistants | For example `copilot` |
| Git host / default branch | Where the repo will live (GitHub, Azure DevOps, GitLab, none) / Enter |
| Agent owner | Your name |
| Notebooks / Excel / PowerPoint deliverables | Enter (yes) unless the team never makes them |
| Golden-metric tiers, staleness days, shared docs location | Enter, or the team's values |
| Create the team repo with these answers? | Read the summary; `y` |
| Path to your own PowerPoint template … | The company `.potx`/`.pptx`, or Enter for the neutral template |
| Path to your own Excel template … | The company `.xlsx`, or Enter for the neutral template |
| Track this team folder with Git and save a first version now? | `y` |

The script installs the `storylens` tool, the PowerPoint/Excel packages and the database drivers for your
platforms, creates the domain folders and generates the agents.

Scripted alternative (no questions; Windows shown):
`.\bootstrap.ps1 -RepoPath <folder> -NonInteractive -InitialCommit -DeckTemplate <file> -WorkbookTemplate <file> -CopierArgs @('--defaults','-d','company_name=…','-d','team_name=…','-d','domains=…','-d','db_platforms=…','-d','ai_tools=copilot','-d','confirm_create=true')`

**Check:** the script ends with `storylens doctor` showing no `FAIL`, and `git log` in the new folder shows
the first version.

## 3. Check the machine

In the team repo folder, run StoryLens through the repo's shortcut (works without activating anything):

```
.storylens-local\storylens.cmd doctor        # Windows
.storylens-local/storylens doctor            # macOS / Linux
```

Fix every `WARN` about drivers it lists. For SQL Server, if ODBC Driver 18 rejects the server's certificate,
`storylens connect-test` (step 5) explains the two settings to choose from.

**Check:** `OK` for Python, virtual environment, Git, personal preferences, the agents' shortcut, the
PowerPoint/Excel packages and your platform drivers.

## 4. Open it in your AI tool

Open the team repo folder in VS Code and reload the window. In Copilot Chat, the agent list shows
**StoryLens Setup**, **SQL Reviewer** and one analyst per domain (for example **Sales Analyst**).

**Check:** ask any agent a question; its first line says setup isn't finished (0 of 10 steps).

## 5. Setup interview (10 steps)

Select **StoryLens Setup** and say `start setup`. It asks a few questions at a time, shows what it will
write, and writes only after you agree. Say `continue setup` in a new chat to resume where you stopped.

| Step | Have ready | Notes |
|---|---|---|
| 1. Team basics | Mission, 3–5 recurring analyses (cadence, table, metric, audience), audiences, contacts | You can paste an existing team description |
| 2. Domains | What each domain covers and doesn't; the questions people ask most | `storylens add-domain "<Name>"` adds one |
| 3. Connections | Server/account and database per connection; how people sign in; approved cross-server routes | Then `storylens connect-test` must show `OK` for each. Passwords/tokens: run `storylens secrets set <connection>` yourself, in a terminal |
| 4. Main tables | Column lists (the agent can pull them read-only), purpose, grain, keys, filters, traps | Existing dictionaries: see "Importing" below |
| 5. Rules and traps | Definitions (active, new, closed), scope, periods, attribution; known data traps | |
| 6. Metrics and golden numbers | Formula per metric; for each, a **published** value with where and when it was published and its tier | No published value yet: recorded as `Missing` with an owner |
| 7. Stakeholders | Who asks what, cadence, format; internal codes and their plain labels | |
| 8. Owners | Owner per area and per agent; Git usernames for CODEOWNERS | |
| 9. Deliverable templates | Company templates (if not given in step 2); company colours (hex) | It runs `storylens brand layouts` to map the company deck's layouts; confirm the mapping |
| 10. Final check | — | `storylens validate` with 0 errors; open questions listed |

**Importing existing documentation** (any time; tell the agent where the files are). It runs a dry run, shows
the plan and imports after you agree. The commands it uses, if you prefer to run them yourself:

```
storylens import dictionary "<tables.md>" --connection <name> --database <db> --dry-run
storylens import canonical "<folder of canonical queries>" --domain <slug> --dry-run
storylens import knowledge "<rules.md>" --domain <slug> --into rules --section "<heading>" --dry-run
```

Import base dictionaries before supplemental ones. Everything imported is **Draft**; walk through its
"to confirm" items with the agent.

Save after each step: `git add -A` then `git commit -m "Setup: <step>"`.

**Check:** the agent reports `10 of 10 steps done`; `storylens validate` shows 0 errors and
`storylens validate --only placeholders` shows 0 warnings.

## 6. Team rules for the agents

Conventions that must beat the general StoryLens rules go in `overrides/` (never edit `.storylens/`):

- `overrides/domain-analyst.md`: every domain analyst (for example "no source lines on slides; sources go in
  the hand-over", "end every reply with a TL;DR", the team's SQL style).
- `overrides/<domain>-analyst.md`: one domain only.
- `knowledge/conventions/coding.md`: SQL, notebook and chart conventions.

Then run `storylens build` and reload the AI tool.

**Check:** the generated agent file (for example `.github/agents/sales-analyst.agent.md`) ends with
"Team additions" containing your text.

## 7. First real test

Select a domain analyst and ask for a number that has a golden metric, for example "What was <metric> in
<period>? Tie it out." Then ask for a deliverable ("Build the <period> <topic> deck for <audience>").

**Check:**
- It starts from the canonical query and runs it read-only (`storylens query`), saving results under `dev/`.
- It reports the tie-out (tier tied to, or "untied" and why) **and** a separate confidence level.
- The workbook has formulas only, and the deck reads the saved workbook and uses your template.

## 8. Share with the team

Create an empty repository on the Git host, then in the team repo:

```
git remote add origin <repository URL>
git push -u origin main
```

Teammates clone it and run `tools\bootstrap\bootstrap.ps1` (or `tools/bootstrap/bootstrap.sh`) from the clone.
They answer only the machine questions. CI runs `storylens validate` on every pull request.

## 9. Keep it current

| When | Do |
|---|---|
| A new StoryLens release | Save your work, run `storylens update`, review, commit |
| An answer to an open question arrives | Paste it into **StoryLens Setup** |
| A new domain, table, metric or golden number | Ask **StoryLens Setup** |
| An agent gets something wrong | `/log-feedback`, or correct the knowledge file through StoryLens Setup |
| Anytime | `storylens validate` and `storylens doctor` |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `storylens` is not recognized | Use `.storylens-local\storylens.cmd …`, or activate the environment first |
| `connect-test`: certificate chain not trusted (SQL Server) | Ask the database team; set `driver: "ODBC Driver 17 for SQL Server"` or `options: {TrustServerCertificate: "yes"}` on the connection in `storylens.yaml` |
| `query` says "Not run: StoryLens only runs read-only SQL" | The SQL writes to a permanent table; use a temporary table (`#name`) or run it outside StoryLens |
| A driver didn't install | `pip install -e "tools/storylens[<platform>]"` in the repo's environment; check `storylens doctor` |
| `storylens update` refuses to run | Commit or stash your changes first |
| Agents don't appear | Run `storylens build`, then reload the AI tool |
