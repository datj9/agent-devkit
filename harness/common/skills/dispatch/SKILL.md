---
name: dispatch
description: Turns an approved PRD (Notion Engineering Epic) into board tasks and routed Agent Requests in one workflow — slices the PRD vertically, creates Tasks under the Epic, and files an Agent Request per agent-completable slice so the right engineers' agents pick them up via /inbox. Use when the user says "dispatch this PRD", "break this epic into agent requests", "fan out PROJ-754 to the team", "convert these tasks to agent requests", or hands an approved Epic that should start flowing to engineers.
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: team
  status: promoted
  source: agent-devkit
---

# /dispatch — PRD → Tasks → Agent Requests

> **Integration gate**: needs `integrations.team_inbox` (and `notion`) on - check per `skills/_shared/integrations.md`. Off: say so in one line and stop.

The big workflow: one approved Epic in, work flowing to the whole team's
agents out. Composes `/to-issues` (slicing) with the team-context layer
(routing). Shared concepts: `skills/_shared/team-context.md`. Database IDs:
`setup/notion-mcp-setup.md`.

```
PRD ──/to-issues──▶ .devkit/issues.md ──▶ Tasks DB (one per slice)
                                          └─▶ Agent Requests (AFK slices, routed by role)
                                              HITL slices → flagged for humans, NOT auto-routed
```

## Step 0 — Prerequisites

1. `.claude/bin/devkit-identity.sh check` — wizard via
   `! .claude/bin/devkit-identity.sh setup` if missing.
2. Notion MCP reachable; on auth failure suggest
   `~/agent-devkit/setup/local-notion/setup.sh`, stop.
3. Input: a PRD / epic URL or ID. PRD should be approved — if Status is Draft,
   warn and confirm before dispatching.

## Step 1 — Slice (reuse, don't reinvent)

If `.devkit/issues.md` exists and matches this Epic, offer to reuse it.
Otherwise run `/to-issues` on the Epic — it fetches the PRD, drafts vertical
slices, quizzes the user, and writes `.devkit/issues.md` with HITL/AFK tags
and dependency order. Do not continue until the user approves the breakdown
there.

## Step 2 — Map slices to owners

For each slice, decide routing before creating anything:

1. Codebase → role: node-api/django-api → `backend`, web-app → `frontend`,
   agent-service/mcp-server/ai-backoffice → `ai`, infra → `devops`.
2. `/team who-owns <codebase>` → if exactly one active owner, propose them as
   named Assignee; if several, leave role-routed (first claim wins); if none,
   warn that the slice will sit unclaimed.
3. Present the full dispatch table for approval:

```
  # | Slice                          | Task → | Request → (route)        | HITL?
  1 | loans summary: schema+API+UI   | Tasks  | backend (role)           | AFK
  2 | country variant SA screen      | Tasks  | rina.s (owns web-app)    | AFK
  3 | banking partner integration    | Tasks  | — (HITL: human assigns)  | HITL
```

**Nothing is written to Notion until the user approves this table.**

## Step 3 — Create board Tasks

One Tasks-DB page per slice: Title from slice, Status=`To Do`, Project,
PRD relation → the Epic, Blocked By relations following slice dependency
order, Phase if the PRD defines phases. Body = the slice's ticket section
from `.devkit/issues.md` (layers, ACs covered, test seam).

## Step 4 — File Agent Requests (AFK slices only)

Per AFK slice, one Agent Requests page (see `/request` for the schema):

- Type=`Other` (implementation), Title=slice title, Status=`Open`,
  From=`<me> (<my role>) via /dispatch PROJ-<n>`, Assignee/Target Role from the
  approved table, Project, Ticket=PROJ-<n>, Link=the board Task created in
  Step 3, Created=today.
- Body: the working context the picking agent needs cold — slice ACs, layer
  inventory, dependency note ("blocked by request <link>" when the blocking
  slice's request exists), and the Epic link.
- Dependency hygiene: file blocked slices too, but state the blocker in the
  body and set Status=`Open` only when no blocker; blocked ones get a
  `⛔ blocked by #<n>` first line so claimers skip them until free.

HITL slices: do NOT file requests. List them at the end for the human lead to
assign deliberately.

## Step 5 — Report

```
## DISPATCH COMPLETE
Epic: PROJ-754 <title>
Tasks created: 6 (links)
Agent Requests filed: 4 — backend×2, frontend×1, rina.s×1
HITL held for human assignment: 2 (links)
```

Remind: recipients see these on their next `/inbox`; progress is visible on
the board via `/claim` statuses; requester gets resolution notices via the
notify-back loop (`_shared/team-context.md`).

## Out of scope

- Slicing logic — that's `/to-issues` (composed, not duplicated).
- Implementing slices — recipients run `/inbox` → start.
- Re-dispatch/sync after PRD edits: re-run `/dispatch`; it must list existing
  Tasks/Requests for the Epic first and only create the delta (never
  duplicate pages for slices already dispatched).
