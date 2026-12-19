# Map format

The map is a single issue on the repo's issue tracker, labelled
`wayfinder:map`. Its tickets are child issues of the map. The map is an
**index**, not a store: it lists the decisions made and points at the tickets
that hold their detail — a decision lives in exactly one place, its ticket —
so the map never restates it, only gists it and links.

## Map body

The whole map at low resolution, loaded once per session. Open tickets are
**not** listed: they are open child issues, found by frontier query
(`TRACKERS.md`).

```markdown
## Destination

<what reaching the end of this map looks like: the spec, decision, or change
this effort is finding its way to. One or two lines; every session orients
to it before choosing a ticket.>

## Notes

<domain; skills every session should consult; standing preferences for this
effort>

## Decisions so far

<!-- the index: one line per closed ticket, then zoom the link for detail -->

- [<closed ticket title>](link): <one-line gist of the answer>

## Not yet specified

<!-- see Fog of war: in-scope fog you can't ticket yet -->

## Out of scope

<!-- see Out of scope: work ruled beyond the destination; closed, never
graduates -->
```

## Ticket body

Each ticket is a child issue of the map, sized to one 100K-token session:

```markdown
## Question

<the decision or investigation this ticket resolves>
```

The answer isn't part of the body; it's recorded on resolution. Assets
created while resolving a ticket are linked from the issue, not pasted in.

## Ticket types

Every ticket carries a `wayfinder:<type>` label, one of:

- **research** (AFK): a read-only subagent reads primary sources (official
  docs, source code, first-party APIs) and cites each claim, to surface a fact a decision
  waits on. Use when knowledge outside the current working
  directory is required.
- **prototype** (HITL): a cheap, rough, concrete artifact to react to, via
  `Call the Skill tool with "prototype"`. Links the prototype as an asset.
  Use when "how should it look/behave" is the key question.
- **grilling** (HITL, the default case): `Call the Skill tool twice`, for
  "grilling" and "domain-modeling".
- **task** (HITL or AFK): manual work that must happen before a decision can
  be made — nothing to decide, prototype, or research, but the discussion is
  blocked until it's done (provisioning access, signing up for a service, a
  human step). May call the Skill tool with "wizard" when a human must
  provision something (AWS/GCP secrets, CI/CD variables). Resolved when the
  work is done; the answer records what was done and any resulting facts
  later tickets depend on.

HITL types only resolve through a live exchange with a human — the agent
never answers for them. AFK types the agent drives alone.

## Fog of war

The map is deliberately incomplete: don't chart what you can't yet see.
**Not yet specified** holds the dim view of decisions and investigations you
can tell are coming but can't yet pin down. Resolving a ticket clears the fog
ahead of it, graduating whatever's now specifiable into fresh tickets, one at
a time, until no tickets remain.

**Fog or ticket?** The test is whether you can state the question precisely
now, not whether you can answer it now. Ticket when the question is already
sharp, even if blocked. Not yet specified when you can't phrase it that
sharply — don't pre-slice the fog into ticket-sized pieces.

## Out of scope

The destination fixes the scope; work beyond it is out of scope, not fog.
When a ticket turns out to sit past the destination, close it and leave one
line in Out of scope: the gist plus why, linking the closed issue. It stays
out of Decisions so far, which records the route actually walked.
