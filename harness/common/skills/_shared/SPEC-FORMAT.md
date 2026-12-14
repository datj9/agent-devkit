# Spec Format — The Implementer-Ready Spec Contract

The shape every per-task spec must take before an implementer (human or model)
touches code. This file is **tool-neutral**: it's plain markdown read off disk by
the Claude Code coder agent, Cursor, `codex:rescue`, or any other tool. Nothing
here depends on a specific runner.

## Why this exists

A weak or low-context model can't reconstruct intent from a one-line task. If the
spec only says *"add loan summary endpoint"*, the model fills the gaps with the
most common interpretation — which is usually wrong for our domain. A spec is
implementer-ready when a model with **no prior context** can build the task from
it without guessing. The cure for "the idea is too common to understand" is a
**worked example** and **explicit contracts**, not more prose.

## Per-task structure

Every task in a plan (`.devkit/plan.md`) uses these seven fields. A field that
genuinely does not apply is written `N/A (reason)` — never silently omitted.

```
### Task <n>: <imperative name>

**Goal:** One sentence — what this task produces and why it matters.

**Files:**
- `path/to/file` — create | modify; the role this file plays in the task.

**Contracts:**            (the part weak models cannot invent)
- Function / method signatures with parameter and return types.
- Request / response shapes — field name, type, required?, example value.
- Pydantic / Yup schema: every field, its type, and its validation rule.
- Enum values (UPPER_CASE), DB columns + migration, error codes returned.

**Behavior & edge cases:**  (each line = one test later)
- Happy path: <input> → <expected result>.
- Empty / null: <what happens>.
- Malformed input: <expected error + status code>.
- Unauthorized: <expected 401/403>.
- Downstream down / boundary value: <retry? surface? page?>.
  (Mirrors the "Cover:" list in rules/testing.md — same vocabulary.)

**Worked example:**         (the anchor against "too common to understand")
One concrete trace: a real input value → the exact output value, including the
intermediate shape. Show, don't describe.

**Acceptance:**
- Testable criteria, each phrased so it becomes a Jest / pytest case verbatim.

**Out of scope:**
- What this task must NOT change (files, behaviors, contracts to leave alone).
```

## Rules for a good spec

- **Contracts are concrete or the spec is not ready.** "Returns the loan data" is
  not a contract. "Returns `{ loanId: string, status: LoanStatus, balanceCents:
  number }`, 200 on success, 404 when no loan" is.
- **At least one worked example per task** with real values. This single field
  does more for a weak model than three paragraphs of description.
- **At least three edge cases per behavior-bearing task** — happy path alone is
  never enough (see rules/testing.md).
- **Fold in resolved ambiguity.** If `.devkit/grill-result.md` exists, its scope,
  ACs, edge cases, and auth/PII answers belong *inside* the relevant task's
  fields — not left in a separate file the implementer never opens.
- **Glossary-clean** (rules/glossary.md): `MR` not PR, `master` not main, real
  codebase names, correct ticket prefixes.

## How implementers consume this (any tool)

1. Read the task's seven fields — that is the whole brief.
2. If a **Contracts** or **Worked example** field needed to build the task is
   missing or vague, **stop and request a spec amendment**. Do not guess and do
   not infer the "common" interpretation. Failing loud is cheaper than a wrong
   implementation.
3. Implement only what the fields describe; respect **Out of scope**.

## Gate

A plan is checked against this format by `SPEC-CHECKLIST.md` before any code is
written. That checklist is the same whether it's run by hand in Cursor, by a
`codex:rescue` pass, or by the Claude Code spec-reviewer agent.
