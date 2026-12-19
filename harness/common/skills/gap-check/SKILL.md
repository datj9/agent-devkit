---
name: gap-check
description: Audits the gap between an approved PRD (Notion EP- Epic) and the actual codebase — checks each acceptance criterion against the implementation, finds drift (built differently than specced, specced but missing, built but never specced), and posts findings to the Epic. Use when the user says "gap check", "is the code still matching the PRD", "PRD drift", "implementation audit for EP-...", when the gap-check nudge fires at session start, or after a large merge to a PRD-covered area.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  tools: Notion MCP (notion-search, notion-fetch, notion-create-comment)
---

# /gap-check — PRD ↔ Implementation Drift Audit

> **Integration gate**: Notion is optional (`skills/_shared/integrations.md`). With `integrations.notion` off, read the PRD from the tracker or `.devkit/prd/<slug>.md` and write findings to `.devkit/prd/<slug>.review.md`.

Answers: *does the code still do what the Epic says?* Three drift classes:

| Class | Meaning |
|---|---|
| **MISSING** | AC specced, no implementation found |
| **DIVERGED** | implemented, but behavior differs from the AC (params, flow, validation, copy) |
| **UNSPECCED** | shipped behavior in the feature area with no AC covering it |

## Step 0 — Prerequisites & scope

1. Notion MCP reachable (auth failure → suggest
   `~/agent-devkit/setup/local-notion/setup.sh`).
2. Pick the Epic(s): from args (`/gap-check EP-754`), else from
   `.devkit/gap-check.json` `epics` list, else ask. Status should be
   In Progress / Implemented — Draft PRDs have nothing to audit.

## Step 1 — Extract the contract

Fetch the Epic; pull every user story + AC into a numbered checklist. Also
collect: linked board Tasks and their Working Branch / MR links (the
team-context layer makes these discoverable — use them as implementation
entry points).

## Step 2 — Audit the code

For each AC, locate the implementing code (start from Task links, then
search). Judge MET / MISSING / DIVERGED with `file:line` evidence. For
DIVERGED, state spec vs actual in one line each. Then sweep the touched
modules once for significant behavior with no covering AC → UNSPECCED.

Keep it honest: an AC without a test is at best "MET (untested)" — flag it.

## Step 3 — Report

Write `.devkit/gap-report.md`:

```
## GAP CHECK COMPLETE — EP-754 (checked 2026-06-04)
Coverage: 11/14 ACs MET (2 untested) · 1 MISSING · 2 DIVERGED · 1 UNSPECCED

| # | AC | Verdict | Evidence |
| 3 | summary excludes cancelled loans | DIVERGED | api/src/loans/summary.ts:88 — includes them |
...
```

Offer follow-ups: post summary as a comment on the Epic (@mention the PRD
author for MISSING/DIVERGED); file `/request` per actionable gap (Type=Other,
or Tech Decision when spec-vs-code needs an owner call); update
`.devkit/gap-check.json` baseline (Step 4).

## Step 4 — Reset the trigger baseline

Always finish by writing `.devkit/gap-check.json` so the nudge hook restarts
its clock/counter:

```bash
mkdir -p .devkit && jq -n --arg ts "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --arg sha "$(git rev-parse HEAD 2>/dev/null)" \
  --argjson epics '<json array of epic ids checked>' \
  '{last_check:$ts, last_sha:$sha, epics:$epics}' > .devkit/gap-check.json
```

## Auto-trigger

The `gap-check-nudge` SessionStart hook suggests this skill when the repo has
drifted past thresholds in `.claude/devkit-plan.json` → `gap_check`
(`interval_days`, default 3, or `commit_threshold` commits / `churn_threshold`
changed lines since `last_sha`). The hook only nudges — running the audit is
always a human/agent decision in-session.

## Out of scope

- Reviewing code quality → `/review`. Auditing security → `/audit`.
- Fixing the gaps — file `/request` or `/dispatch` the remediation.
- PRD ambiguity: if an AC is too vague to verify, mark it UNVERIFIABLE and
  recommend `/grill-me` to the PRD author instead of guessing.
