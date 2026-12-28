# Feedback loop

> Corrections made during a chat with an AI assistant disappear when the chat ends — unless they are
> logged. This loop turns them into permanent fixes for the whole team.

## 1. Capture — right after you correct the assistant

Run `/log-feedback`. It drafts one new file in `knowledge/feedback/inbox/` from the conversation.
Review it and commit it (a one-file pull request; no approval needed just to log an item).

**One file per item** so two people logging at the same time never cause a merge conflict.
File name: `YYYY-MM-DD-<your-name>-<short-slug>.md`. Template:
[`../templates/feedback-item.md`](../templates/feedback-item.md).

## 2. Triage — on a regular cadence (e.g. weekly)

The triage owners listed in `OWNERS.md` review the inbox and set the status:

| Status | Meaning |
|---|---|
| 🆕 New | Logged, not yet triaged |
| 🔎 Triaging | An owner is looking into it |
| 🔧 Fix in progress | A pull request is open against the source file |
| ✅ Resolved | Fixed and merged; file moved to `resolved/` |
| ⏸️ Won't fix | One-off, user error or not reproducible; reason noted; moved to `resolved/` |

## 3. Fix — through a normal pull request

Fix the source: data dictionary, canonical query, domain rules or gotchas, or agent instructions.
Fill in the item's `## Resolution` section and move it to `resolved/`.

## 4. Verify

Ask the original question again in a fresh session. The assistant should now get it right.

`storylens validate` checks that every open inbox item has all required fields.
