# Review rules

| Change | Approvals | Reviewed before merge? |
|---|---|---|
| Canonical queries (new or changed golden metrics) | 2 | Yes |
| Agents, skills, prompts (team-owned) | 2 | Yes |
| Structure: folder layout, standards, templates | 1 | Yes |
| Data dictionary content (new columns, gotchas, gaps) | 1 | Can merge, then reviewed through use |
| Domain knowledge (rules, metrics, gotchas) | 1 | Yes |
| Feedback inbox items (logging only) | 0 | No — acting on them goes through review |

Reviewers are assigned from `OWNERS.md` (and `CODEOWNERS` where the Git host supports it).
Adjust the counts to suit the team; they are conventions, enforced by branch protection if you choose.

## What reviewers check

- **Correctness:** definitions match the source; golden metrics tie; joins use the documented keys.
- **Standards:** `storylens validate` passes (CI shows the report).
- **Safety:** no credentials, no personal data, no data extracts committed.
