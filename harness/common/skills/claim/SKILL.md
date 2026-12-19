---
name: claim
description: Claims, releases, or completes a Notion task-board task so the whole team (humans and agents) can see who is handling what and on which branch. Use when the user says "claim this task", "I'm taking LT-...", "mark my task done", "release this task", "who is working on X", or before starting multi-hour work on a board task.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: team
  status: promoted
  source: agent-devkit
  tools: Notion MCP (notion-search, notion-fetch, notion-update-page, notion-create-comment)
---

# /claim — Task Ownership on the Notion Board

> **Integration gate**: needs `integrations.team_inbox` (and `notion`) on - check per `skills/_shared/integrations.md`. Off: say so in one line and stop.

Shared concepts (identity, schema): `skills/_shared/team-context.md`.
Tasks database ID: `setup/notion-mcp-setup.md`.

## Subcommands

```
/claim <task-url-or-ticket-or-title>     # take ownership
/claim status <task>                      # who has it, which branch
/claim release <task>                     # give it back
/claim done <task>                        # mark agent work finished
```

## Step 0 — Prerequisites

1. `.claude/bin/devkit-identity.sh check` — on failure collect identity and
   `set` it first.
2. Notion MCP reachable. On auth failure suggest
   `~/agent-devkit/setup/local-notion/setup.sh`, then stop.

## Resolve the task

Accept a Notion URL, a ticket id (LT-/EP-/AI-/DO-), or a title fragment.
Search the Tasks database; if multiple matches, show a short list and ask.

## claim

1. Fetch the task. If Assignee is set to someone else AND Agent Status is
   `Agent Working` — **stop** and report who has it; don't steal. Otherwise:
2. Update: Assignee=me (Notion person from identity), Agent Status=`Agent Working`,
   Working Branch=`$(git branch --show-current)` (empty if not in a repo).
3. Re-fetch and verify Assignee is me (race check). Report claimed + branch.

## status

Fetch and print: Assignee, Status, Agent Status, Working Branch, last-edited
time. One task per line if several matched.

## release

Only if Assignee is me. Clear Agent Status (or set `Needs Human`), clear
Working Branch, post a comment with the current state (what's done, what's
left, branch name) so the next owner starts warm.

## done

Set Agent Status=`Agent Done`, post a comment: branch, MR URL if one exists,
summary of what was delivered. Leave board Status changes (In Review / Done)
to the human — agents don't move the board column.

## Out of scope

Requests between engineers → `/request` / `/inbox`. This skill touches the
existing Tasks board only.
