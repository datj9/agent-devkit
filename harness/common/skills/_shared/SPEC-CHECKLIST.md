# Spec Checklist — The Implementer-Readiness Gate

Run this against `.devkit/plan.md` **before** any code is written. It is the gate
that decides whether a plan is safe to hand to a weak implementer. The checklist
is **tool-neutral**: run it by hand in Cursor, as a `codex:rescue` pass, or via
the Claude Code spec-reviewer agent — the pass/fail criteria are identical.

Defines "implementer-ready" together with `SPEC-FORMAT.md` (the shape) and
`references/spec-quality.md` (the rule). This file is the *yes/no test*.

## Per-task checks

For **each** task in the plan, confirm:

- [ ] **Goal** — one sentence, states what + why.
- [ ] **Files** — every file listed as create/modify with its role.
- [ ] **Contracts** — concrete signatures / request-response shapes / schema
      fields with types / enum values / error codes. Not "returns the data".
- [ ] **Behavior & edge cases** — ≥3 cases for any behavior-bearing task: happy
      path plus at least two of {empty/null, malformed, unauthorized, downstream
      down, boundary}, each with an expected result.
- [ ] **Worked example** — one concrete input → exact output trace with real
      values. Missing this is an automatic fail for any non-trivial task.
- [ ] **Acceptance** — each criterion phrased so it becomes a test verbatim.
- [ ] **Out of scope** — states what not to touch.
- [ ] **No silent omission** — any inapplicable field reads `N/A (reason)`.

## Cross-cutting checks

- [ ] If `.devkit/grill-result.md` exists, its resolved scope / ACs / edge cases /
      auth-PII answers are folded **into the tasks**, not left external.
- [ ] Glossary-clean (rules/glossary.md): MR not PR, master not main, real
      codebase + ticket-prefix names.
- [ ] Public-API tasks (DRF view, GraphQL schema, phobos `en_*` tool, exported
      function, Pydantic/Yup model at a trust boundary) have their full contract —
      these are HIGH severity when thin.

## Verdict

- **SPEC OK** — every task passes all per-task checks and the cross-cutting
  checks hold. Safe to hand to the implementer.
- **SPEC NEEDS WORK** — list each failing task and the exact missing field(s),
  e.g. `Task 2: no Contracts, no Worked example`. Send back for amendment before
  any code is written.

A thin 4-field stub (Files / Tests / Acceptance only, no Contracts, no Worked
example, no edge cases) is **always** SPEC NEEDS WORK — that is precisely the
shape this gate exists to stop.
