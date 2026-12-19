# Team Context — Shared Working Context Between Engineers' Agents

> Optional: active only with `integrations.team_inbox` (and `notion`) enabled in
> `.devkit/config.json` - see `skills/_shared/integrations.md`. Off by default.

Common reference for `/inbox`, `/request`, and `/claim`. These skills let every
engineer's main agent share working context through Notion: route cross-role
requests, show who owns which task, and target specific people (reviewer,
solution architect).

## When to use the team skills

### When to file a request (`/request`)

- You need a change in a repo/layer you shouldn't change yourself (e.g. a
  frontend feature needs a new backend endpoint) → file an `API Change` request
  instead of stubbing or hard-coding around it. Include the desired contract.
- The user names a reviewer for an MR → file a `Code Review` request assigned
  to that reviewer; their agent picks it up via `/inbox` and can run `/review`.
- An architectural call is above this session's pay grade (cross-service
  contracts, data ownership, new infra) → file a `Tech Decision` request
  routed to `solution-architect`. Don't decide unilaterally and don't stall —
  file and continue with non-blocked work.

### When to claim (`/claim`)

- Before starting multi-hour work on a Notion board task, claim it so the team
  sees Assignee + `Agent Working` + the branch. Release or mark done when you
  stop — never leave a stale `Agent Working`.

### When to check the inbox (`/inbox`)

- The SessionStart nudge shows open requests → if the user is between tasks,
  suggest `/inbox` before starting something new.
- After finishing a task, suggest `/inbox` once — cheap, and role-routed
  requests (API changes for backend, decisions for solution-architect) only get
  picked up if someone looks.

### Hygiene

- Never steal a claim: if `Claimed By`/Assignee is someone else and active,
  back off and report.
- Resolve loudly: Done/Declined always carries an outcome comment — the
  requester's agent reads it cold.
- Identity comes from `~/.claude/devkit-identity.json` only. Never infer or
  fabricate identity; if missing, suggest the interactive wizard
  (`! .claude/bin/devkit-identity.sh setup`) — chat-collected `set` is the
  fallback. After identity changes, suggest `/team register` so the roster
  stays true.
- Team structure questions ("who is backend", "who owns web", "who can
  review this") → answer from the Team Members roster via `/team`, not from
  memory.
- If Notion MCP auth fails, suggest `~/agent-devkit/setup/local-notion/setup.sh`
  (OAuth fallback), not ad-hoc token hacks.

## Identity file

All three skills need to know who the engineer is. Identity lives at
`~/.claude/devkit-identity.json`:

```json
{
  "name": "jane.doe",
  "role": "backend",
  "projects": ["web", "api"],
  "notion_person": "jane.doe@example.com"
}
```

Valid roles: `backend`, `frontend`, `solution-architect`, `ai`, `devops`, `qa`.

Manage it with `.claude/bin/devkit-identity.sh`:

```bash
.claude/bin/devkit-identity.sh setup                # interactive wizard (TUI: role menu, git-config defaults)
.claude/bin/devkit-identity.sh check                # exit 0 if valid identity exists
.claude/bin/devkit-identity.sh get                  # print identity JSON
.claude/bin/devkit-identity.sh set --name jane.doe --role backend \
    --projects web,api --notion-person jane.doe@example.com   # non-interactive (agents/scripts)
```

**If `check` fails**, suggest the user run the wizard themselves —
`! .claude/bin/devkit-identity.sh setup` (the `!` prefix runs it in-session,
giving them the numbered role menu). If they'd rather answer in chat, collect
name + role (+ projects, notion person) and call `set`. Never guess identity.

## Team Members roster (who exists)

The local identity file says who *I* am; the **Team Members** Notion database
says who *everyone* is — the team structure. Managed by `/team`:

- `/team register` — publish local identity to the roster (run once after the
  identity wizard, and after any role/project change).
- `/team list [role]`, `/team whois <name>`, `/team who-owns <project>` —
  lookups other skills use.

Contracts that depend on the roster:
- `/request` validates a named Assignee against the roster and uses
  `who-owns` to suggest assignees for a project.
- Role routing only reaches engineers whose roster Role matches — an
  unregistered engineer is invisible to the team.
- `/inbox` and `/claim` refresh my roster `Last Seen` (≤1x/day heartbeat).

## Notion MCP prerequisite

These skills require the Notion MCP (see `setup/notion-mcp-setup.md`).

**If Notion MCP calls fail with auth errors** (token expired, 401, "not
connected"), suggest the OAuth fallback:

```bash
~/agent-devkit/setup/local-notion/setup.sh
```

It mints an OAuth token and writes it into the project `.mcp.json` under
`mcpServers.Notion`. Restart Claude Code afterwards.

## Agent Requests database (the bus)

One shared Notion database, created once by the team lead (schema in
`setup/notion-mcp-setup.md`). Each page = one request. Properties:

| Property | Type | Values / meaning |
|---|---|---|
| Title | title | short request summary |
| Type | select | `API Change`, `Code Review`, `Tech Decision`, `Other` |
| Status | select | `Open`, `Claimed`, `In Progress`, `Done`, `Declined` |
| From | rich_text | requester as `name (role)` |
| Assignee | rich_text | target engineer name; empty = role-routed |
| Target Role | select | backend, frontend, solution-architect, ai, devops, qa |
| Project | select | your codebase names (e.g. web, api, …) |
| Ticket | rich_text | EP-/LT-/AI-/DO- id when one exists |
| Link | url | MR / branch / related Notion task |
| Claimed By | rich_text | `engineer-name/agent` when an agent works it |
| Created | date | set on creation |
| Resolved | date | set when Done/Declined |

**Page body = the working context.** The requesting agent writes everything the
handling agent needs to start cold: desired API contract, MR diff link,
decision options with trade-offs. The handling agent reads the body before
touching code.

## Routing rules

1. **Explicit Assignee** → appears only in that engineer's `/inbox`.
2. **Target Role only** (Assignee empty) → appears in the inbox of every
   engineer whose identity `role` matches. First `/claim` wins.
3. **Defaults by Type** when the requester doesn't specify a target:
   - `API Change` → Target Role `backend`
   - `Tech Decision` → Target Role `solution-architect`
   - `Code Review` → **requires** an explicit Assignee (a named reviewer)
4. **Claim race**: claiming sets `Claimed By` + `Status=Claimed`. Before doing
   any work, re-fetch the page and verify `Claimed By` is still you. If someone
   else claimed first, back off and pick another item.

## Request lifecycle

```
Open ──claim──▶ Claimed ──start work──▶ In Progress ──▶ Done
  │                                                       ▲
  └──decline (with reason comment)──▶ Declined            │
                            result posted as page comment ┘
```

- **Done**: set Status=Done + Resolved date + post a comment with the outcome
  (MR URL, review verdict, decision made).
- **Declined**: always include a reason comment.

## Notify-back loop (requester hears the answer)

Resolution must reach the requester through three channels — the resolving
agent is responsible for the first, the requester's devkit handles the rest:

1. **Notion @mention (push)**: the Done/Declined comment MUST @mention the
   requester's Notion person (look them up on the Team Members roster via the
   `From` field name). Notion then notifies them natively (app/email) — works
   even if they never open Claude Code.
2. **`/inbox` answers section (pull)**: every `/inbox` run queries requests I
   filed (`From` starts with my name) resolved in the last 7 days and renders
   them under "✅ Answers to my requests".
3. **SessionStart nudge (ambient)**: `/inbox` writes `answered_count` (and up
   to 3 titles in `answered_top`) into the inbox cache; the team-inbox hook
   surfaces "✅ N of your requests answered" at the start of later sessions.

If the requester can't be resolved to a Notion person (not on the roster),
still post the comment with their plain name and note in the comment that the
mention failed — channels 2 and 3 still reach them.

## Tasks board ownership (existing Tasks DB)

Two additive properties on the team Tasks database (schema in
`setup/notion-mcp-setup.md`):

| Property | Type | Values |
|---|---|---|
| Agent Status | select | `Agent Working`, `Agent Done`, `Needs Human` |
| Working Branch | rich_text | git branch the work lives on |

`/claim <task>` sets Assignee=me, Agent Status=`Agent Working`,
Working Branch=current branch. Anyone (human or agent) can now answer "who is
handling task X and where".

## Inbox cache (for the SessionStart nudge)

Every `/inbox` run MUST write a summary cache so the SessionStart hook can show
a count without calling Notion:

```bash
# ~/.claude/.devkit-inbox-cache.json
{
  "checked_at": "2026-06-04T08:30:00Z",
  "open_count": 3,
  "top": ["[Code Review] api MR !5352", "..."],
  "answered_count": 1,
  "answered_top": ["[Tech Decision] cache strategy → Done"]
}
```

Write it with `jq -n` (or plain printf) after rendering the inbox. Keep `top`
and `answered_top` to at most 3 titles each. `answered_count` = my filed
requests resolved in the last 7 days (the notify-back loop's ambient channel).

## Platform note

Notion is the first backend. Keep all Notion-specific identifiers (database
IDs, property names) in this file and `setup/notion-mcp-setup.md` only — skills
reference the concepts (request, claim, inbox), so a GitLab or other backend
can be added later by extending this doc, not rewriting the skills.
