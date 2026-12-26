---
name: inbox
description: Shows and triages the engineer's team inbox — incoming Agent Requests (API changes, review requests, tech decisions) routed to them by name or role, plus their claimed Notion tasks. Use when the user says "check my inbox", "any requests for me", "what should I pick up", "team inbox", or at session start when the inbox nudge shows pending items.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: team
  status: promoted
  source: agent-devkit
  tools: Notion MCP (notion-search, notion-fetch, notion-update-page, notion-create-comment)
---

# /inbox — Triage Incoming Requests & My Tasks

> **Integration gate**: needs `integrations.team_inbox` (and `notion`) on - check per `skills/_shared/integrations.md`. Off: say so in one line and stop.

Shared concepts (identity, schema, routing, lifecycle): `skills/_shared/team-context.md`.

## Step 1 — Verify prerequisites

1. `.claude/bin/devkit-identity.sh check` — on failure, collect name + role and
   run `devkit-identity.sh set ...` first.
2. Notion MCP reachable. On auth failure suggest
   `~/agent-devkit/setup/local-notion/setup.sh`, then stop.

## Step 2 — Query

Read identity (`devkit-identity.sh get`) → `me`, `my_role`.

From the **Agent Requests** database (ID in `setup/notion-mcp-setup.md`):

1. **Directed at me**: Assignee == `me`, Status ∈ {Open, Claimed, In Progress}.
2. **Role-routed**: Assignee empty AND Target Role == `my_role` AND Status == Open.
3. **My filed requests resolved**: From starts with `me` AND Status ∈ {Done, Declined}
   AND Resolved within last 7 days (so I see answers to what I asked).

From the **Tasks** database: Assignee == me AND Status == In Progress → my
claimed board tasks with Agent Status / Working Branch.

## Step 3 — Render

```
📥 Inbox for dat.nguyen (backend)

  # | Type          | Title                          | From            | Status | Age
  1 | API Change    | Add /loans/summary endpoint    | rina (frontend) | Open   | 2d
  2 | Code Review   | api PR !5352                   | budi (backend)  | Open   | 4h

✅ Answers to my requests (last 7d)
  - [Tech Decision] cache strategy → Done: "Use Redis, see comment"

🔧 My claimed tasks
  - PROJ-8451 null bank code fix — Agent Working on fix/PROJ-8451
```

Empty inbox → say so in one line, done.

## Step 4 — Act on user's choice

Per item, offer:

- **claim** — set Claimed By=`me/agent`, Status=Claimed. Re-fetch and verify
  Claimed By is still me (race check, see team-context.md) before proceeding.
- **start** — claim, then fetch the page **body** as working context and route
  by Type: API Change→`/feature`, Code Review→`/review <PR url>` (this is the
  reviewer delegating to their agent), Tech Decision→present options to user
  for a human call, draft the rationale, post it back. Set Status=In Progress.
- **done** — Status=Done, Resolved=today, post outcome comment (PR URL, review
  verdict, decision text) **@mentioning the requester's Notion person** —
  resolve the `From` name via the Team Members roster. This is the push leg of
  the notify-back loop (`_shared/team-context.md`); if the mention can't be
  resolved, post anyway with plain name + a note.
- **decline** — Status=Declined, Resolved=today, reason comment (mandatory,
  same @mention rule).

## Step 5 — Roster heartbeat

If my Team Members roster entry's Last Seen is older than today, update it to
today (silent, one Notion call max — skip on any error).

## Step 6 — Write the inbox cache (always, even when empty)

```bash
jq -n --arg ts "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --argjson n <open_count> --argjson top '<json array of ≤3 titles>' \
  --argjson an <answered_count> --argjson atop '<json array of ≤3 resolved titles>' \
  '{checked_at:$ts, open_count:$n, top:$top, answered_count:$an, answered_top:$atop}' \
  > ~/.claude/.devkit-inbox-cache.json
```

The SessionStart hook reads this to nudge future sessions without hitting Notion.

## Out of scope

Filing new requests → `/request`. Claiming board tasks directly → `/claim`.
