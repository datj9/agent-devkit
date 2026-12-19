---
name: implement
description: "Build one already-specced ticket (or a spec's ticket graph) test-first, review it, and commit; for a raw idea use /feature."
disable-model-invocation: true
metadata:
  version: 1.1.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

Build work that is already specced. If the user hands you a raw idea instead
of a spec or ticket, stop and tell them to run `/feature` instead.

## Input

Accept any of: a `.devkit/issues.md` slice id, an issue number or URL from the configured tracker, a
Notion task, or a path to a spec file. Load the ticket (or spec) and any
linked spec before doing anything else.

## Single-ticket flow

1. **Spec gate.** Run the ticket/spec against `skills/_shared/SPEC-CHECKLIST.md`.
   If it comes back `SPEC NEEDS WORK`, stop and tell the user to run
   `/grill-me` (resolve ambiguity) or `/to-issues` (missing ticket
   decomposition) — do not guess the gaps yourself.
2. **Branch.** If the current branch is protected
   (`protected_branches` in `.devkit/config.json`), branch per
   `.claude/rules/git-workflow.md` before writing code.
3. **Build test-first.** Call the Skill tool with "tdd" at the seams the
   ticket names. Typecheck and run the single affected test file often; run
   the full suite once at the end.
4. **Review.** Call the Skill tool with "review" on the diff. Fix every
   CRITICAL and HIGH finding before continuing.
5. **Commit.** `type(scope): [<ticket-id>] <subject>` using the ticket's own
   id, per `.claude/rules/git-workflow.md`. Do not push unless the user asks.
6. **PR.** If the user asked for a PR, call the Skill tool with
   "git-workflow" to open it. Otherwise stop after the commit and tell the
   user to run `/git-workflow` when they're ready.

## Ticket-graph flow

When the input is a spec with more than one ticket and blocking edges between
them, switch to task-graph mode — see `FRONTIER.md`.

## Never

Never commit to a protected branch directly, never force-push, never
`--abort` a merge as a shortcut out of a conflict (use `resolving-merge-conflicts`
instead), and never open a PR the user didn't ask for — see step 6.
