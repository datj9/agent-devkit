# Trackers

Where the map, its child tickets, blocking, and frontier queries physically
live. Controlled by `tracker` in `.devkit/config.json`: unset or a forge's
issues (`github-issues`, `gitlab-issues`, `bitbucket-issues`) -> forge issues;
`jira` / `linear` / `notion` -> that tracker through its MCP server; `none` ->
local markdown.

## Forge issues (default)

Forge access per `skills/_shared/forge-access.md`. If it is missing or not
authenticated, offer `local` instead of failing.

- **Create map**: `devkit-forge create-issue --title "Wayfinder: <destination>"
  --label wayfinder:map --body-file <body>` - body per `MAP-FORMAT.md`.
- **Child ticket**: an issue whose description starts with `Part of #<map>`,
  labelled `wayfinder:map-<map number>` and `wayfinder:<research|prototype|
  grilling|task>` (Bitbucket has no labels: put both tags on the first line
  of the description instead).
- **Blocking**: a `Blocked by: #a, #b` line at the top of the ticket
  description - it works on every forge. Where the forge has native issue
  links (GitLab blocking links, GitHub sub-issues / tracked-by), you may add
  them too, but the description line stays the source of truth.
- **Frontier query**: list the map's children (open, by label or by the
  `Part of #<map>` line); drop any with an open blocker or an assignee. First
  in map order wins.
- **Claim**: assign the ticket to yourself - the session's first write.
- **Resolve**: comment the answer on the ticket, close it, then append the
  context-pointer line to the map's Decisions so far.

## Jira / Linear / Notion

Same model through that tracker's MCP server: map = a parent issue (epic,
project or page), tickets = children, blocking = the tracker's native "is
blocked by" link when it has one, else the `Blocked by:` line. No MCP server
connected -> ask the user, or offer `local`.

## Local (`tracker: none`, fallback, or opt-out)

Markdown files under `.devkit/wayfinder/<slug>/`.

- **Create map**: `.devkit/wayfinder/<slug>/MAP.md`, body per
  `MAP-FORMAT.md`.
- **Child ticket**: `.devkit/wayfinder/<slug>/tickets/NN-<slug>.md`,
  numbered from `01`, with the question in the body and a `Status:` line -
  `open` | `claimed:<name>` | `closed`.
- **Blocking**: a `Blocked by: NN, NN` line near the top of the ticket. A
  ticket is unblocked when every ticket it lists is `closed`.
- **Frontier query**: scan `tickets/` for files that are `open`, unclaimed,
  and unblocked; first by number wins.
- **Claim**: set `Status: claimed:<name>` and save, before any work.
- **Resolve**: append the answer under an `## Answer` heading, set
  `Status: closed`, then append the context-pointer line to the map's
  Decisions so far in `MAP.md`.

## Notion pointer (optional, only with `integrations.notion` enabled)

Controlled by `wayfinder.notion_pointer` in `.claude/devkit-plan.json`: `ask`
(default - ask once per map), `always`, or `never`. When chosen, create exactly
one Task linking the map's URL via the Notion MCP. Never mirror individual
tickets into Notion - the map issue (or `MAP.md`) stays the single source of
truth. With the integration off, skip this step with a one-line note.
