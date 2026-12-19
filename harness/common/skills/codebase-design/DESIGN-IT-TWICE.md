# Design It Twice

When the user wants to explore alternative interfaces for a chosen deepening candidate, use this parallel sub-agent pattern. Based on "Design It Twice" (Ousterhout): your first idea is unlikely to be the best.

Uses the vocabulary in [SKILL.md](SKILL.md): **module**, **interface**, **seam**, **adapter**, **leverage**.

## Designing for testability first

Before spawning sub-agents, check the candidate against the basics: accept dependencies, don't create them; return results, don't produce hidden side effects; keep the surface small (fewer methods, fewer parameters, one job per method). For node-api handlers, the testable shape is a pure function that takes a validated DTO and dependencies (db, integrations, clock) and returns a result — the serverless wrapper does the boundary work. For web-app components, prefer prop-driven behaviour and pass effects in rather than reaching into singletons.

## Process

### 1. Frame the problem space

Before spawning sub-agents, write a user-facing explanation of the problem space for the chosen candidate:

- The constraints any new interface would need to satisfy
- The dependencies it would rely on, and which category they fall into (see [DEEPENING.md](DEEPENING.md))
- A rough illustrative code sketch in TypeScript (node-api / web-app) or Python (django-api / mcp-server / ai-backoffice / agent-service) to ground the constraints — not a proposal, just a way to make the constraints concrete

Show this to the user, then immediately proceed to Step 2. The user reads and thinks while the sub-agents work in parallel.

### 2. Spawn sub-agents in parallel

Spawn 3+ sub-agents in parallel via the Agent tool (single message with multiple Agent tool calls — devkit's parallel-execution convention). Each must produce a **radically different** interface for the deepened module.

Prompt each sub-agent with a separate technical brief (file paths, coupling details, dependency category from [DEEPENING.md](DEEPENING.md), what sits behind the seam). Brief them independently of the user-facing Step 1 explanation. Give each a different design constraint:

- **Agent 1** — Minimize the interface. 1-3 entry points max. Maximise leverage per entry point.
- **Agent 2** — Maximise flexibility. Support many use cases and extension.
- **Agent 3** — Optimise for the most common caller. Make the default case trivial.
- **Agent 4** (if applicable) — Design around ports & adapters for cross-seam dependencies (node-api -> partner, django-api -> mcp-server, etc.).

Include both [SKILL.md](SKILL.md) vocabulary and `CONTEXT.md` vocabulary (see `domain-modeling`) in the brief so each sub-agent names things consistently with the architecture language and the project's domain language.

Each sub-agent outputs:

1. Interface (types, methods, params — plus invariants, ordering, error modes)
2. Usage example showing how callers use it
3. What the implementation hides behind the seam
4. Dependency strategy and adapters (see [DEEPENING.md](DEEPENING.md))
5. Trade-offs — where leverage is high, where it's thin

### 3. Present and compare

Present designs sequentially so the user can absorb each one, then compare them in prose. Contrast by **depth** (leverage at the interface), **locality** (where change concentrates), and **seam placement**.

After comparing, give your own recommendation: which design you think is strongest and why. If elements from different designs would combine well, propose a hybrid. Be opinionated — the user wants a strong read, not a menu.

Once a design is chosen, hand off to `/feature` (drive the refactor with `/tdd`) so the new interface is the test surface from cycle one.
