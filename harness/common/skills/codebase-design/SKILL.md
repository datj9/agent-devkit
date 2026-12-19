---
name: codebase-design
description: Shared vocabulary for designing deep modules. Use when the user says "where should the seam go", "make this testable", "is this module too shallow", "design this interface", "deepen this module", or when another skill needs the deep-module vocabulary.
metadata:
  version: 1.0.1
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Codebase Design

Design **deep modules**: a lot of behaviour behind a small interface, placed at a clean seam, testable through that interface. Use this language wherever code is being designed or restructured — leverage for callers, locality for maintainers, testability for everyone.

## Glossary

Use these terms exactly — never substitute "component," "service," "API," or "boundary."

**Module**: anything with an interface and an implementation. Scale-agnostic — a function, class, package, or tier-spanning slice (a node-api serverless handler, a web-app component). _Avoid_: unit, component, service.

**Interface**: everything a caller must know to use the module correctly — type signature, invariants, ordering constraints, error modes, required config, performance characteristics. _Avoid_: API, signature (too narrow).

**Implementation**: what's inside a module. Distinct from **Adapter**: a thing can be a small adapter with a large implementation (a Postgres repo) or a large adapter with a small implementation (an in-memory fake).

**Depth**: leverage at the interface — behaviour a caller (or test) can exercise per unit of interface they must learn. **Deep** = a lot of behaviour behind a small interface. **Shallow** = interface nearly as complex as the implementation.

**Seam** _(Michael Feathers)_: where a module's interface lives — a place you can alter behaviour without editing there. Choosing the seam is its own design decision. _Avoid_: boundary (overloaded with DDD's bounded context).

**Adapter**: a concrete thing satisfying an interface at a seam. Describes *role*, not substance. Cross-codebase calls (node-api -> bank partner, django-api -> mcp-server over MCP, ai-backoffice -> agent-service over HTTP) are seams; two adapters (prod + in-memory test) make them real ones.

**Leverage**: what callers get from depth — one implementation pays back across N call sites and M tests.

**Locality**: what maintainers get from depth — change, bugs, and verification concentrate in one place. Fix once, fixed everywhere.

## Deep vs shallow

Deep = small interface + a lot of hidden implementation. Shallow = large interface that is nearly a pass-through for a thin implementation (avoid).

Ask: can I reduce the number of methods? simplify the parameters? hide more complexity inside?

## Principles

- **Depth is a property of the interface, not the implementation.** A deep module can be internally composed of small, swappable parts that aren't part of the interface. It can have internal seams (private, used by its own tests) as well as its external seam.
- **The deletion test.** Imagine deleting the module. If complexity vanishes, it was a pass-through. If complexity reappears across N callers, it was earning its keep.
- **The interface is the test surface.** Callers and tests cross the same seam. Testing *past* the interface means the module is the wrong shape — this is also why deep modules need fewer tests for equivalent coverage: few entry points, complexity exercised through them.
- **One adapter means a hypothetical seam. Two adapters means a real one.** Don't introduce a seam unless something actually varies across it.

## Designing for testability

Accept dependencies, don't create them; return results, don't produce side effects; keep the surface small.

```typescript
// node-api handler — testable: dependencies passed in, result returned
function processOrder(order: Order, paymentGateway: PaymentGateway): OrderResult { /* ... */ }
```

```python
# django-api service — same shape: accept collaborators, return a value
def process_order(order: Order, payment_gateway: PaymentGateway) -> OrderResult: ...
```

For web-app, prefer prop-driven components: pass effects in (handlers, fetchers) instead of reaching into singletons; RTL then exercises the component through user-visible interactions.

## Relationships

A **Module** has one **Interface**. **Depth** is measured against that interface. A **Seam** is where the interface lives; an **Adapter** sits at the seam. Depth produces **Leverage** for callers and **Locality** for maintainers.

## Rejected framings

- **Depth as implementation-to-interface line ratio** (Ousterhout): rewards padding the implementation. We use depth-as-leverage instead.
- **"Interface" as a TypeScript `interface` or a class's public methods**: too narrow — it includes every fact a caller must know.
- **"Boundary"**: overloaded with DDD's bounded context. Say **seam** or **interface**.

## Going deeper

- **Deepening a cluster given its dependencies**: [DEEPENING.md](DEEPENING.md) — dependency categories, seam discipline, replace-don't-layer testing.
- **Exploring alternative interfaces**: [DESIGN-IT-TWICE.md](DESIGN-IT-TWICE.md) — parallel sub-agents design several radically different interfaces, then compare on depth, locality, seam placement.
