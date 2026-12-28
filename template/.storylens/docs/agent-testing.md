# Agent testing

> A file in the repo is configuration, not proof. An agent is ready only when a fresh session shows it
> loads, reads the right sources, reasons within them, and delivers the agreed answer format.

## Contents

1. What to test
2. Fresh-session smoke test
3. Evals
4. Recording results
5. Release and rollback

## 1. What to test

| Layer | What to observe | Failure looks like |
|---|---|---|
| Loading | The agent appears in the AI tool and its instructions are in effect | File exists but the tool doesn't offer the agent |
| Retrieval | The exact files and sections it read | Wrong source, or claims it read something it didn't |
| Reasoning | The answer stays within what the sources say, including their caveats | Unsupported inference, or a conflict passed over silently |
| Handoff | When another agent or person is needed, it says so and passes the question on | Claims a review or result that never happened |
| Delivery | The answer has the result, evidence and gaps in the agreed format | Missing evidence section or unstated limits |

Test failure paths as well as the happy path: a missing source, an access denial, an ambiguous
request, and a request outside the agent's job.

## 2. Fresh-session smoke test

1. Run `storylens build` and reload the editor window.
2. Start a **new** chat session and select the agent (Copilot: agent picker; Claude Code: ask it to use
   the agent by name; Cursor: the rule applies when relevant).
3. Ask: "Which files and rules are you working from?" — it should name its sources.
4. Run one eval case from `.storylens/evals/<agent>.yaml`.

## 3. Evals

Each core agent ships an eval file in `.storylens/evals/`. Teams add their own cases for team agents in
`evals/<agent>.yaml` with the same format:

```yaml
agent: sql-reviewer
cases:
  - id: SR-01
    layer: reasoning            # loading | retrieval | reasoning | handoff | delivery
    prompt: "…"
    expect:                     # behaviours a reviewer checks; all must hold
      - "…"
    must_not:                   # behaviours that fail the case
      - "…"
```

## 4. Recording results

A test plan is not a test result. Record each run in `evals/results/YYYY-MM-DD-<agent>.md`:

| Field | Example |
|---|---|
| Case ID | SR-01 |
| AI tool, version and model | Copilot in VS Code 1.x, model name |
| Agent source version | Commit or StoryLens version |
| Files the agent read | As observed in the session |
| Expected / observed | Short notes |
| Result | Pass / Fail / Blocked (why) |
| Reviewer | Name |

## 5. Release and rollback

- [ ] `storylens validate` passes (contract, references, generated files in sync)
- [ ] Smoke test and all eval cases recorded, in a fresh session
- [ ] Owner named in `storylens.yaml`; two approvals
- [ ] Rollback noted: revert the change, run `storylens build`, reload, rerun the smoke test
