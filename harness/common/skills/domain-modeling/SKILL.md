---
name: domain-modeling
description: Build and sharpen a project's domain model in CONTEXT.md and ADRs. Use when the user says "what do we call this", "is this a customer or a user", "update the CONTEXT.md", "write an ADR", "record this decision", or discusses codebase terminology.
metadata:
  version: 1.0.1
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Domain Modeling

Actively build and sharpen the project's domain model as you design. This is the *active* discipline: challenging terms, inventing edge-case scenarios, and writing the glossary and decisions down the moment they crystallise. (Merely *reading* `CONTEXT.md` for vocabulary is not this skill — that's a one-line habit any skill can do. This skill is for when you're changing the model, not just consuming it.)

`CONTEXT.md` holds **domain** terms only — the business vocabulary of one repo or one service. Process vocabulary (MR, qc / uat / training / prod, EP- / LT- / AI- / DO- ticket prefixes, codebase names) lives in `.claude/rules/glossary.md` and is never duplicated into `CONTEXT.md`. If a term the user proposes conflicts with `glossary.md`, the glossary wins — flag the conflict rather than adding a shadow definition.

## File structure

Most repos have a single context: `CONTEXT.md` at the repo root, with `docs/adr/NNNN-slug.md` for decisions.

In a multi-service repo, a `CONTEXT-MAP.md` at the repo root points at each service's own context, e.g. `src/services/<svc>/CONTEXT.md`. System-wide ADRs live in the root `docs/adr/`; service-specific ones live under the service.

Create files lazily: only when you have something to write. If no `CONTEXT.md` exists, create one when the first term is resolved. If no `docs/adr/` exists, create it when the first ADR is needed.

## During the session

### Challenge against the glossary

When the user uses a term that conflicts with the existing language in `CONTEXT.md`, call it out immediately. "Your glossary defines 'cancellation' as X, but you seem to mean Y. Which is it?"

### Sharpen fuzzy language

When the user uses vague or overloaded terms, propose a precise canonical term. "You're saying 'account': do you mean the Customer (borrower) or the User (login identity)? Those are different things."

### Discuss concrete scenarios

When domain relationships are being discussed, stress-test them with specific scenarios. Invent scenarios that probe edge cases and force the user to be precise about the boundaries between concepts.

### Cross-reference with code

When the user states how something works, check whether the code agrees. If you find a contradiction, surface it: "Your code cancels entire loan applications, but you just said partial cancellation is possible. Which is right?"

### Update CONTEXT.md inline

When a term is resolved, update `CONTEXT.md` right there. Don't batch these up — capture them as they happen. Use the format in [CONTEXT-FORMAT.md](CONTEXT-FORMAT.md).

`CONTEXT.md` should be totally devoid of implementation details. Do not treat it as a spec, a scratch pad, or a repository for implementation decisions. It is a glossary and nothing else.

### Offer ADRs sparingly

Only offer to create an ADR when all three are true:

1. **Hard to reverse**: the cost of changing your mind later is meaningful
2. **Surprising without context**: a future reader will wonder "why did they do it this way?"
3. **The result of a real trade-off**: there were genuine alternatives and you picked one for specific reasons

If any of the three is missing, skip the ADR. Use the format in [ADR-FORMAT.md](ADR-FORMAT.md).
