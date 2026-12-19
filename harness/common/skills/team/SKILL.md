---
name: team
description: Manages the shared Team Members roster in Notion — register yourself, list teammates by role, look up who owns a project or who to assign a request to. Use when the user says "register me on the team", "who's on the team", "who is backend", "who owns node-api", "who should review this", "update my role", or another team-context skill needs a valid assignee.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: team
  status: promoted
  source: agent-devkit
  tools: Notion MCP (notion-search, notion-fetch, notion-create-pages, notion-update-page)
---

# /team — Team Members Roster

> **Integration gate**: needs `integrations.team_inbox` (and `notion`) on - check per `skills/_shared/integrations.md`. Off: say so in one line and stop.

Shared concepts (identity, Notion fallback): `skills/_shared/team-context.md`.
Team Members database schema + ID: `setup/notion-mcp-setup.md`.

The roster is the source of truth for **who exists, in which role, on which
projects**. `/request` validates assignees against it; `/inbox` routing relies
on roles registered here matching local identity files.

## Subcommands

```
/team register          # publish/refresh my identity onto the roster
/team list [role]       # everyone, or filtered: /team list backend
/team whois <name>      # one member's role, projects, status
/team who-owns <project> # members whose Projects include <project>
```

## Step 0 — Prerequisites

1. `.claude/bin/devkit-identity.sh check` — on failure, run the interactive
   wizard via the user's terminal: suggest `! .claude/bin/devkit-identity.sh setup`
   (the `!` prefix runs it in-session). Fall back to asking the questions in
   chat and calling `devkit-identity.sh set ...` if they prefer.
2. Notion MCP reachable. On auth failure suggest
   `~/agent-devkit/setup/local-notion/setup.sh`, then stop.

## register

1. Read identity (`devkit-identity.sh get`).
2. Search Team Members for a page with Name == identity name.
   - **Found** → update Role, Projects, Notion Person, Status=`Active`,
     Last Seen=today. Report what changed (old → new).
   - **Not found** → create page: Name, Role, Projects, Notion Person,
     Status=`Active`, Last Seen=today.
3. Confirm with the roster page URL.

`/inbox` and `/claim` should silently refresh `Last Seen` (≤1x/day) when they
run — cheap heartbeat showing whose agents are active.

## list

Query Team Members (Status=`Active`), optional Role filter. Render:

```
👥 Team (6 active)
  name            role                projects            last seen
  dat.nguyen      backend             node-api, django-api     today
  rina.s          frontend            web-app             2d ago
  budi.p          solution-architect  —                   5d ago
```

## whois / who-owns

`whois`: fetch the member page, print role, projects, notion person, status,
last seen. Suggest close matches when not found.
`who-owns`: filter members whose Projects contain the given codebase; this is
how `/request` finds a default reviewer or assignee for a project.

## Out of scope

Filing or triaging requests → `/request`, `/inbox`. Editing someone *else's*
roster entry — each engineer registers themselves; flag stale entries to the
team lead instead.
