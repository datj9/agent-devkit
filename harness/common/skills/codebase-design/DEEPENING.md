# Deepening

How to deepen a cluster of shallow modules safely, given its dependencies. Assumes the vocabulary in [SKILL.md](SKILL.md): **module**, **interface**, **seam**, **adapter**.

## Dependency categories

When assessing a candidate for deepening, classify its dependencies. The category determines how the deepened module is tested across its seam (and, for `/improve-codebase-architecture`, which tag the HTML card carries).

### 1. In-process

Pure computation, in-memory state, no I/O. Always deepenable: merge the modules and test through the new interface directly. No adapter needed.

Examples: interest-rate / installment calculators, DTO transformers, frontend render logic with no network.

### 2. Local-substitutable

Dependencies that have local test stand-ins (PGLite for Postgres, in-memory filesystem). Deepenable if the stand-in exists. The deepened module is tested with the stand-in running in the test suite. The seam is internal; no port at the module's external interface.

### 3. Remote but owned (Ports & Adapters)

Your own services across a network boundary. For example: an API -> another internal service, an agent backend -> a tool server over MCP, a back-office app -> an AI service over HTTP. Define a **port** (interface) at the seam. The deep module owns the logic; the transport is injected as an **adapter**. Tests use an in-memory adapter; prod uses HTTP / gRPC / MCP / queue.

Recommendation shape: *"Define a port at the seam, implement an HTTP adapter for prod and an in-memory adapter for tests, so the logic sits in one deep module even though it's deployed across a network."*

### 4. True external (Mock)

Third-party services you don't control — bank / partner integrations, SaaS APIs (forge, docs, tracker), payment partners. The deepened module takes the external dependency as an injected port; tests provide a mock adapter. Validate inbound payloads with Yup at the real boundary — don't mock the validator.

## Seam discipline

- **One adapter means a hypothetical seam. Two adapters means a real one.** Don't introduce a port unless at least two adapters are justified (typically prod + test). A single-adapter seam is just indirection.
- **Internal seams vs external seams.** A deep module can have internal seams (private to its implementation, used by its own tests) as well as the external seam at its interface. Don't expose internal seams through the interface just because tests use them.

## Testing strategy: replace, don't layer

- Old unit tests on shallow modules become waste once tests at the deepened module's interface exist — delete them.
- Write new tests at the deepened module's interface. The **interface is the test surface**.
- Tests assert on observable outcomes through the interface, not internal state.
- Tests should survive internal refactors — they describe behaviour, not implementation. If a test has to change when the implementation changes, it's testing past the interface.

This is the same behavior-over-implementation discipline as `/tdd` — when implementing the deepening, drive it with `/tdd` and the new interface is the test surface from cycle one.
