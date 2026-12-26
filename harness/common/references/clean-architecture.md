---
description: The dependency rule (imports point inward), per-repo layer map for node-api/django-api/agent-service/web-app, boundary crossing, and when NOT to layer. Read before adding a layer, moving code across a module boundary, or silencing an import-linter violation.
---

# Clean Architecture

> Complements [design-principles.md](./design-principles.md) (SOLID, KISS, YAGNI, DRY) and [paradigms.md](./paradigms.md) (functional vs OOP). Those decide *how a unit is written*; this file decides *which direction dependencies may point*.

## The dependency rule

**Source-code dependencies point inward only.** Business rules never import the
things that deliver them.

```
frameworks & drivers   ← HTTP handlers, ORM, Hasura, LangGraph, React
  interface adapters   ← DTOs, serializers, repositories, resolvers
    application         ← use cases / services (orchestration)
      domain            ← entities, value objects, pure business rules
```

An inner layer must not know the name of anything in an outer one. Concretely:

- A service method must not import an `APIGatewayProxyEvent`, a DRF `Request`, or a React hook.
- A domain rule must not `import` the ORM model it happens to be persisted with.
- If an inner layer needs an outer capability, it declares an **interface** and the
  outer layer implements it (Dependency Inversion — see design-principles.md).

Violating the rule is the single most expensive mistake to undo, because the fix
is a rewrite rather than an edit.

## Where the boundary actually sits per repo

Don't invent a layer stack — each repo already has one. Place new code at the
**lowest layer every caller can reach**, not next to the first caller.

| Repo | Inner (protect) | Outer (may depend inward) |
|---|---|---|
| node-api | `service/` or `services/` methods, domain types | `handlers/`, `dto/`, resolvers, `serverless.self.yml`, `service.config.js` |
| django-api | model logic, permission catalog, seeds | DRF viewsets/serializers, management commands, `settings.py` |
| agent-service | `agents/config`, protocol, plugin surface | `backends/langgraph`, integrations, portal/back-office transforms |
| web-app | domain types, DTO classes, pure hooks | components, routes, Apollo hooks, locale catalogs |

agent-service is the reference implementation: it enforces its stack **mechanically**
with import-linter contracts (`Core never imports backends`, `Backends never
import integrations`, plus a product-plugin allowlist). Treat a failing
`lint-imports` as an architecture verdict, not a lint nit.

## Crossing a boundary

- **Pass plain data, not framework objects.** DTOs, dataclasses, TypedDicts,
  Pydantic models — never a live ORM instance, request, or response across a
  boundary. (Matches [coding-style.md](../rules/coding-style.md) on immutability.)
- **Map at the edge.** Parse/validate untrusted input into a domain type once, at
  the boundary (Yup in node-api, DRF serializers in django-api, Pydantic in agent-service), then work with the
  domain type inward.
- **Invert to reach outward.** Inner code depends on a `Protocol`/`interface`;
  the outer layer supplies the implementation. Inject it — don't instantiate a
  concrete adapter deep inside business logic.
- **One direction only.** If two modules need each other, the shared thing belongs
  in a lower layer both can import. Extract it; don't add a back-edge.

## Never do this

- Add an `ignore_imports` / `eslint-disable` entry to silence a layer violation.
  The ignore lists whitelist **known debt only** — a new entry is an architecture
  decision, so surface it (or file `/request` to `solution-architect`) rather
  than writing it yourself.
- Let an ORM model become the domain model *and* the API schema *and* the
  serialization format. It couples storage to transport permanently.
- Put a use case in a handler. A handler parses, delegates, and formats — nothing else.
- Reach for `TYPE_CHECKING`-only imports to dodge a real runtime cycle. That is a
  legitimate tool for a type-only edge, not a loophole for a genuine dependency.

## Proportionality — when NOT to layer

Clean architecture is a cost. Pay it where the code will change under pressure,
not everywhere. Per [design-principles.md](./design-principles.md), KISS wins ties:

| Situation | Do |
|---|---|
| A one-off script, migration, or seed | Write it procedurally. No layers. |
| A pure transformation with no I/O | A function. No layers. |
| CRUD with no business rules beyond validation | Handler → repository. Skip the use-case layer until a rule appears. |
| A rule that must hold regardless of transport | Full separation — this is what the rule is for. |
| Two callers already need the same logic | Push it inward now, before a third copy appears. |

Adding a layer "for later" is YAGNI. Adding one *after* the second caller appears
is good judgment.

## Checklist

- [ ] Every import in new code points inward or sideways within its layer
- [ ] No framework/ORM/transport type crosses a boundary — plain data only
- [ ] External input validated into a domain type exactly once, at the edge
- [ ] Outward capabilities reached via an injected interface, not a direct import
- [ ] New code sits at the lowest layer all its callers can reach
- [ ] No new `ignore_imports` / `eslint-disable` for a layer violation
- [ ] Layering added because a rule or a second caller demanded it — not preemptively
