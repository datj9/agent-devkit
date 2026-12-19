---
name: request
description: Files a request to another engineer's agent via the shared Agent Requests database in Notion — API change for backend, code review for a named reviewer, tech decision for the solution architect. Use when the user says "ask backend for an API change", "request a review from <name>", "needs an architecture decision", "file a request", or the agent hits a cross-repo dependency it cannot implement itself.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: team
  status: promoted
  source: agent-devkit
  tools: Notion MCP (notion-search, notion-fetch, notion-create-pages, notion-create-comment)
---

# /request — File a Cross-Engineer Request

> **Integration gate**: needs `integrations.team_inbox` (and `notion`) on - check per `skills/_shared/integrations.md`. Off: say so in one line and stop.

Shared concepts (identity, schema, routing, lifecycle): `skills/_shared/team-context.md`.

## Step 1 — Verify prerequisites

1. Run `.claude/bin/devkit-identity.sh check`. If it fails, ask the user for
   name + role (+ projects, Notion person email) and run
   `devkit-identity.sh set ...`, then continue.
2. Confirm Notion MCP responds. On auth failure, suggest
   `~/agent-devkit/setup/local-notion/setup.sh` (OAuth fallback), then stop.

## Step 2 — Gather the request

From args/conversation, fill these; ask only for what's missing:

| Field | Required | Notes |
|---|---|---|
| Type | yes | `API Change` / `Code Review` / `Tech Decision` / `Other` |
| Title | yes | one line, imperative |
| Target | depends | named engineer (Assignee) or role (Target Role). Code Review **requires** a named reviewer. Defaults: API Change→backend, Tech Decision→solution-architect. Validate named assignees against the Team Members roster (`/team whois`); if unsure who, use `/team who-owns <project>` or `/team list <role>` to suggest candidates |
| Project | yes | node-api / web-app / django-api / … |
| Ticket | no | EP-/LT-/AI-/DO- id if one exists |
| Link | no | MR URL, branch, related Notion task |
| Context | yes | see per-type checklist below |

Per-type context checklist (this becomes the page body — write it so the
handling agent can start cold):

- **API Change**: endpoint + method, request/response payload shape, consumer
  (which web-app screen / which caller), validation rules, error cases,
  backward-compatibility constraints.
- **Code Review**: MR URL, what changed and why, risk areas to focus on,
  whether auth/PII/financial paths are touched (reviewer will run `/audit`).
- **Tech Decision**: the question, 2–3 options with trade-offs, your
  recommendation, what's blocked until decided.
- **Other**: free-form, but state the desired outcome and deadline if any.

## Step 3 — Create the request page

In the Agent Requests database (ID in `setup/notion-mcp-setup.md`):

- Properties: Title, Type, Status=`Open`, From=`<name> (<role>)` from identity,
  Assignee (if named), Target Role, Project, Ticket, Link, Created=today.
- Body: the per-type context from Step 2, as headed sections.

## Step 4 — Confirm

Print the created page URL and who will see it ("routed to role `backend`" or
"assigned to `<name>`"). Remind: the target picks it up via their `/inbox`.

## Out of scope

- This skill does not implement anything — it hands context to another agent.
- For GitLab-blocker issues (CI broken, repo access), use `/report-issue`.
