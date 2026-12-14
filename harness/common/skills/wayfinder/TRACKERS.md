# Trackers

Where the map, its child tickets, blocking, and frontier queries physically
live. Controlled by `wayfinder.tracker` in `.claude/devkit-plan.json`:
`gitlab` (default) or `local`.

## GitLab (default)

Use the `glab` CLI. If `glab` is missing, or `glab auth status` fails, offer
`local` instead of failing.

- **Create map**: `glab issue create --title "Wayfinder: <destination>"
  --label wayfinder:map --description <body>` — body per `MAP-FORMAT.md`.
- **Child ticket**: an issue whose description starts with `Part of #<map>`,
  labelled `wayfinder:map-<map iid>` and `wayfinder:<research|prototype|
  grilling|task>`.
- **Blocking**: `glab issue note <child> --message "/blocked_by #<blocker>"`
  — GitLab's native blocking quick action, the canonical, UI-visible
  representation.
  - **Step 0 smoke test**, once per project: create one blocking link this
    way, then `glab api projects/:id/issues/<child>/links` and check for an
    entry with `link_type == "is_blocked_by"`. Missing, or a 403, means
    native blocking isn't available on this tier — fall back to a
    `Blocked by: #a, #b` line at the top of the ticket description, and note
    the fallback in the map's Notes so later sessions don't repeat the
    smoke test.
- **Frontier query**: `glab issue list -F json` scoped to the map's
  children; drop any with an open blocker (native link via
  `glab api projects/:id/issues/:iid/links`, or an open issue in a
  `Blocked by:` line) or an assignee. First in map order wins.
- **Claim**: `glab issue update <n> --assignee @me` — the session's first
  write.
- **Resolve**: `glab issue note <n> --message "<answer>"`, then
  `glab issue close <n>`, then append the context-pointer line to the map's
  Decisions so far.

## Local (fallback / opt-out)

Markdown files under `.devkit/wayfinder/<slug>/`.

- **Create map**: `.devkit/wayfinder/<slug>/MAP.md`, body per
  `MAP-FORMAT.md`.
- **Child ticket**: `.devkit/wayfinder/<slug>/tickets/NN-<slug>.md`,
  numbered from `01`, with the question in the body and a `Status:` line —
  `open` | `claimed:<name>` | `closed`.
- **Blocking**: a `Blocked by: NN, NN` line near the top of the ticket. A
  ticket is unblocked when every ticket it lists is `closed`.
- **Frontier query**: scan `tickets/` for files that are `open`, unclaimed,
  and unblocked; first by number wins.
- **Claim**: set `Status: claimed:<name>` and save, before any work.
- **Resolve**: append the answer under an `## Answer` heading, set
  `Status: closed`, then append the context-pointer line to the map's
  Decisions so far in `MAP.md`.

## Notion pointer (optional, either tracker)

Controlled by `wayfinder.notion_pointer`: `ask` (default — ask once per map),
`always`, or `never`. When chosen, create exactly one Task on the board
linking the map's URL, via the Notion MCP per `skills/_shared/
team-context.md`. Never mirror individual tickets into Notion — the map
issue (or `MAP.md`) stays the single source of truth.
