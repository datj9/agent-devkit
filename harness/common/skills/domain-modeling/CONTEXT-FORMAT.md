# CONTEXT.md Format

## Structure

```md
# {Context Name}

{One or two sentence description of what this context is and why it exists.}

## Language

**Customer**:
A person applying for a loan.
_Avoid_: account, client, borrower

**Loan application**:
A single request for financing, from submission through disbursement or rejection.
_Avoid_: application, request, deal
```

## Rules

- **Be opinionated.** When multiple words exist for the same concept, pick the best one and list the others under `_Avoid_`.
- **Keep definitions tight.** One or two sentences max. Define what it IS, not what it does.
- **Only include terms specific to this project's context.** General programming concepts (timeouts, error types, utility patterns) don't belong even if the project uses them extensively. Before adding a term, ask: is this a concept unique to this context, or a general programming concept? Only the former belongs.
- **Never duplicate `.claude/rules/glossary.md`.** Process vocabulary (PR, environment names, ticket prefixes, codebase names) lives there and in `.devkit/config.json`, not here.
- **Group terms under subheadings** when natural clusters emerge. If all terms belong to a single cohesive area, a flat list is fine.

## Single vs multi-context repos

**Single context (most repos):** One `CONTEXT.md` at the repo root.

**Multiple contexts (multi-service repo):** A `CONTEXT-MAP.md` at the repo root lists the services, where they live, and how they relate to each other:

```md
# Context Map

## Contexts

- [Dione](./src/services/dione/CONTEXT.md): loan origination and underwriting
- [Mimas](./src/services/mimas/CONTEXT.md): disbursement and repayment

## Relationships

- **Dione -> Mimas**: Dione emits `LoanApproved` events; Mimas consumes them to start disbursement
```

The skill infers which structure applies:

- If `CONTEXT-MAP.md` exists, read it to find contexts
- If only a root `CONTEXT.md` exists, single context
- If neither exists, create a root `CONTEXT.md` lazily when the first term is resolved

When multiple contexts exist, infer which one the current topic relates to. If unclear, ask.
