---
name: wayfinder
description: Plan a huge, foggy effort (more than one session) as a map of decision tickets on GitLab issues, resolved one per session until the way is clear.
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

A loose idea has arrived, too big for one session, wrapped in fog: the way
from here to the **destination** isn't visible yet. Wayfinding charts that way
as a **map** of **decision tickets** (questions whose resolution is a decision,
not a build slice) on the repo's issue tracker, then resolves them one at a
time until the route is clear.

The destination varies: a spec ready for `/to-issues`, a decision to lock
before planning starts, a change made in place. Name it first — it fixes the
scope of everything that follows.

## Plan, don't do

Wayfinder is planning by default: each ticket resolves a decision; the map is
done when nothing is left to decide before someone builds. The pull to just
build is the signal you've reached the map's edge — hand off instead (see
Hand-off), don't build inside wayfinder.

## Refer by name

Every map and ticket is an issue with a title. Refer to it by that name in
narration and in Decisions so far — never a bare id or number.

## The map

One issue, labelled `wayfinder:map`, tickets as its child issues. The map is
an index: it gists and links each closed ticket, never restates the decision.
Map body, ticket body, ticket types (research/prototype/grilling/task), and
the fog-of-war / out-of-scope rules: see `MAP-FORMAT.md`.

Tracker: `wayfinder.tracker` in `.claude/devkit-plan.json` — `gitlab`
(default) or `local`. `glab` missing, or `glab auth status` fails -> offer
`local`, don't fail. Full tracker operations: `TRACKERS.md`.

Notion Task pointer: per `wayfinder.notion_pointer` (`ask`/`always`/`never`),
one Task on the board linking the map URL, created via the Notion MCP per
`skills/_shared/team-context.md` — never mirror tickets into Notion.

## Invocation

Never resolve more than one ticket per session (research tickets excepted).

### Chart the map

User invokes with a loose idea.

1. **Name the destination.** Call the Skill tool twice, for "grilling" and
   "domain-modeling", to pin down what this map is finding its way to.
2. **Map the frontier**, breadth-first: surface open decisions and the first
   steps takeable now. No fog surfaces -> stop, tell the user a map is
   unnecessary, suggest `/grill-me` then `/feature`.
3. **Create the map** per `MAP-FORMAT.md`: Destination and Notes filled in,
   the fog sketched into Not yet specified.
4. **Create the tickets** you can specify now, then wire blocking edges in a
   second pass (`TRACKERS.md`).
5. **Fire research subagents** (read-only), one per research ticket, in
   parallel; cited findings go in the resolution note on the ticket.
6. Stop — charting is one session's work; it resolves nothing.

### Work through the map

User invokes with a map (issue number or URL).

1. Load the map: the low-res view, not every ticket body.
2. Pick the ticket: the one the user named, or the first frontier ticket in
   map order. Already assigned to someone else -> don't steal it; pick the
   next frontier ticket and say so. **Claim it** before any work.
3. Resolve it, per its ticket type (`MAP-FORMAT.md`). Re-read the map before
   appending — other sessions may be editing it concurrently.
4. Record the resolution: post the answer, close the ticket, append a
   context-pointer line to Decisions so far.
5. Graduate newly-specifiable fog into fresh tickets. If a ticket (this one
   or another) turns out to sit past the destination, close it and add a
   line to Out of scope instead of resolving it on the route.

## Hand-off

When the map clears, tell the user to run `/to-issues`, then `/feature` or
`/implement`. Never build inside wayfinder.

## Worked example

`/wayfinder migrate saturn notifications from SNS to EventBridge`. Chart:
destination "a spec for the EventBridge migration ready for /to-issues". Map
"Wayfinder: EventBridge migration spec". Tickets: research "Which saturn
Lambdas publish to SNS today?"; grilling "Keep SNS fan-out during cutover?",
blocked by the research ticket. Next session: frontier is the research
ticket (unblocked) — claim, resolve, close, map gets `- [Which saturn
Lambdas publish to SNS today?](url): 7 handlers in dione+mimas`.
