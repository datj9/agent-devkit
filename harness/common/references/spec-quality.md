---
description: The implementer-ready spec rule (seven fields, concrete Contracts, a Worked example). Read before writing a plan or ticket for another implementer.
---

# Spec Quality

Any plan handed to an implementer — a weak/low-context model, an unsupervised
agent, or an engineer working cold — must be **implementer-ready**: buildable
without re-deriving intent. This is what stops a small model from filling gaps
with the most common (and usually wrong-for-our-domain) interpretation.

> The shape of an implementer-ready spec: [skills/_shared/SPEC-FORMAT.md](../skills/_shared/SPEC-FORMAT.md).
> The yes/no gate: [skills/_shared/SPEC-CHECKLIST.md](../skills/_shared/SPEC-CHECKLIST.md).
> This file is the *rule*; those two are the *standard* and the *test*. All three
> are tool-neutral — they apply whether the implementer runs in Claude Code,
> Cursor, or codex.

## The rule

A per-task spec is implementer-ready only when it carries all seven SPEC-FORMAT
fields: **Goal, Files, Contracts, Behavior & edge cases, Worked example,
Acceptance, Out of scope**. An inapplicable field is written `N/A (reason)`,
never omitted.

The two fields a weak model cannot invent are non-negotiable for any
behavior-bearing task:

- **Contracts** — concrete signatures, request/response shapes, schema fields
  with types, enum values, error codes. "Returns the data" is not a contract.
- **Worked example** — one concrete input → exact output trace with real values.

## When it's required

- **Before any auto/weak coder starts.** The spec gate runs the checklist and
  blocks handoff on `SPEC NEEDS WORK`.
- **Before filing an AFK ticket** (`/to-issues`, `/dispatch`) — an
  agent-completable slice must be implementer-ready, or it isn't AFK.
- **Whenever resolved ambiguity exists.** If `.devkit/grill-result.md` is present,
  its answers belong folded into the task fields, not in a file the implementer
  never opens.

## Enforcement

`/review` and the spec gate flag a thin spec:

- **MEDIUM** — missing Contracts, edge cases, or Worked example on an internal
  task.
- **HIGH** — the same gaps on a **public-API** task: DRF view, GraphQL schema,
  phobos `en_*` tool, exported function, or a Pydantic/Yup model at a trust
  boundary. Wrong contracts here break callers.

A 4-field stub (Files / Tests / Acceptance only) is never implementer-ready.
