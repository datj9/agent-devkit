---
description: Signal-to-pattern catalog grounded in real-codebase precedents, Repository, and pattern anti-patterns. Read before introducing a design pattern, registry, decorator chain, or factory.
---

# Design Patterns

> Complements [design-principles.md](./design-principles.md) (SOLID, KISS, YAGNI, DRY), [paradigms.md](./paradigms.md) (functional vs OOP), and [clean-architecture.md](./clean-architecture.md) (dependency direction). This file is the catalog: which pattern, when, and what it costs.

## Default: no pattern

A pattern is a response to pressure that already exists. Until then it is
indirection with a nice name.

- **Three similar lines beat a premature abstraction.** Duplicate twice; abstract on the third.
- **Name the pressure before naming the pattern.** "We'll need to swap this later"
  is not pressure. "There are two implementations today" is.
- **If it needs a comment to explain the indirection, it's the wrong shape.**

Per [design-principles.md](./design-principles.md): OCP loses to YAGNI. Don't add
an extension point until a second variant exists.

## Catalog — signal → pattern

Pick by the pressure you actually have, not by the noun in the ticket.

### Creational

| Signal | Pattern | Precedent |
|---|---|---|
| Callers must pick one of N implementations at runtime by a key | **Registry / Factory** | agent service `@register_builder("type")` — new agent types register themselves; `builder.py` is never modified (textbook OCP) |
| A variant is chosen by environment/config and must load lazily | **Factory + lazy loader** | web-app `createCountryComponent` — resolves `index.sa.tsx` vs `index.base.tsx`, forwarding refs |
| An object needs many optional construction params | **Builder** | Prefer a typed options object/`TypedDict` first — a builder earns its place only with ordering or validation between steps |
| "There must be exactly one" | **Singleton — avoid** | Use module-level state or injection. A singleton is global mutable state with a pattern name; it wrecks tests |

### Structural

| Signal | Pattern | Precedent |
|---|---|---|
| A third-party/legacy shape must satisfy an interface we own | **Adapter** | django-api/web-admin: mapping generated OpenAPI + kubb types onto hand-owned domain schemas |
| A subsystem exposes 12 calls but callers need 2 | **Facade** | node-api `service/` methods over repositories + external clients |
| Behavior must wrap a call without changing its signature | **Decorator** | node-api handler chain — `@Parser.eventParser()` → `@Auth.authenticate()` → `@Transform.request()` → `@ActionLog.logAction()`; order is part of the contract |
| Many calls should collapse into one batched round-trip | **Batching / DataLoader** | node-api `create-dataloader` — N+1-safe loaders |
| A tree of things must be treated like one thing | **Composite** | Rare here. Don't reach for it for a two-level structure |

### Behavioral

| Signal | Pattern | Precedent |
|---|---|---|
| An `if/elif` chain grows one arm per new business case | **Strategy** | Replace the chain with a map of key → handler function; the map is the extension point |
| A value moves through named states with legal transitions | **State machine** | Loan/application status flows — model transitions explicitly, don't scatter status checks |
| Several parties must react to one event, none blocking the others | **Observer / pub-sub** | node-api SQS consumers, webhook receivers |
| An operation needs queue/retry/audit/undo | **Command** | Queue payload as an explicit command object, not loose kwargs |
| Steps are fixed, one step varies | **Template Method — prefer composition** | Pass the varying step in as a function; inheritance couples you to the base forever |
| Data access must be swappable and testable | **Repository** | node-api `scaffold-model` generates model + repository + DTO; business logic depends on the repository, never the ORM |

## Repository — the one we use most

Business logic depends on a repository interface, not on the ORM/query layer.

- Standard surface: `findAll`, `findById`, `create`, `update`, `delete` — extend
  with domain-meaningful finders (`findActiveByCompany`), not with leaked query builders.
- The repository returns **domain types or DTOs**, never live ORM instances across
  a layer boundary ([clean-architecture.md](./clean-architecture.md)).
- No business rules inside the repository. It is storage translation only.
- This is what makes a use case unit-testable without a database.

## Anti-patterns

| Smell | Why it hurts | Fix |
|---|---|---|
| Class with only static methods | A namespace pretending to be OOP | Module with exported functions |
| Factory that builds exactly one type | Indirection with no variance | Construct directly |
| Abstract base with one implementation | Premature abstraction | Delete the abstract (YAGNI) |
| Inheritance used purely for code reuse | Coupling with no polymorphism | Extract a function; compose |
| Singleton holding request state | Cross-request leakage, untestable | Inject per-request context |
| Manager / Helper / Util class | The name admits it has no single responsibility | Split by actual responsibility; name it what it does ([meaningful-names.md](../rules/meaningful-names.md)) |
| Pattern applied to satisfy a checklist | Cost with no pressure | Delete the indirection |
| Observer where a direct call would do | Untraceable control flow | Call the function |

## Language notes

- **TypeScript** — prefer discriminated unions + a handler map over class
  hierarchies for variant behavior; `interface` for the contract, `type` for unions
  (`.claude/rules/typescript/type-safety.md`).
- **Python** — prefer `Protocol` (structural) for interface boundaries; `ABC` only
  when you need shared implementation. Discriminated unions + `match` +
  `assert_never` beat a class hierarchy for variants
  (`.claude/rules/python/type-safety.md`).
- Decorators (both languages) are the idiomatic Decorator pattern here — respect
  documented ordering; it is behavior, not style.

## Checklist

- [ ] The pressure that justifies each pattern is real and nameable today
- [ ] No abstraction introduced for a hypothetical second implementation
- [ ] Variant behavior uses composition/maps, not inheritance for reuse
- [ ] Data access sits behind a repository; no ORM types cross a boundary
- [ ] No `Manager`/`Helper`/`Util` catch-alls introduced
- [ ] Decorator/middleware ordering preserved where it is contractual
