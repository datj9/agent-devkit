---
name: visual-grounded-explainer
description: Explains one code flow in depth as a grounded map — `file:line` locator table, execution trace, Mermaid diagram, one real input walked end to end. Use when the user says "walk me through", "trace this", "show me the flow", "explain how X works end to end", or wants line-level detail — not UI design.
metadata:
  version: 1.0.1
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Visual Grounded Explainer

The engineer needs a concrete map, not a loose explanation: make the mechanism
visible, show where it lives in the real codebase, hand back an example they can
mentally run.

Use `.claude/rules/glossary.md` terms exactly: `MR` (not PR), codebase
names lowercase (node-api, web-app, django-api, agent-service, mcp-server, ai-backoffice),
environments (qc / uat / training / prod), ticket prefixes (EP- / LT- / AI- / DO-).

## Workflow

1. **Clarify the target.** What is the engineer trying to understand, and at what
   level of detail do they need it to act? Ask only when the answer changes the
   output shape.

2. **Ground it in real source.** Never describe code behavior from memory. With a
   `.codegraph/` index, take the tool the question calls for from the selection
   table in `.claude/rules/codegraph.md` — `codegraph_trace` for
   "how does A reach B", `codegraph_callers` / `codegraph_callees` for "what calls
   X", `codegraph_context` then ONE `codegraph_explore` to survey an area. Never
   invent a parallel protocol. No index: read the entry points — routes, resolvers,
   jobs, hooks, tests, config.

   Cover whatever the question touches, in execution order: entry point →
   guardrails (auth, feature flags, config, validation, preconditions) → main path
   → data in and out → failure path (errors, retries, fallbacks, early returns) →
   when it actually runs and what starts it.

3. **Pick one pattern** from [REPORT-FORMAT.md](./REPORT-FORMAT.md) — quick concept,
   code flow (the default), or architecture — and fill that template's sections.
   Build the map before the prose. Don't blend patterns or invent headers.

4. **Walk one real example through it.** A concrete request, event, command, or
   user action with actual values — not an abstract description.

5. **Close with orientation.** What matters, what is still uncertain, and the exact
   files, tests, logs, or commands to look at next.

## Never fake precision

If a claim cannot be traced to source you actually inspected, label it conceptual
and name the evidence that would make it source-grounded. No invented `file:line`,
no guessed function names, no assumed call order. "Verified from source" and
"inference" are different claims — keep them visibly apart.

## Quality bar

- Lead with the most useful mental model, not background trivia.
- One concrete scenario beats five abstract paragraphs.
- Keep diagrams to 3–9 nodes. If one would be huge, split "high-level map" from
  "one concrete path" instead of drawing the whole graph.
- Define jargon locally or drop it.
- Don't dump every file or branch — explain the path that was asked about first.
- If the question is "where", give the location before the interpretation.

## Out of scope

| Ask | Use instead |
|---|---|
| "I don't know this area at all — give me a map" | `/zoom-out` — module-level seams, no deep reads |
| "Where does X get called from", "what depends on this" | `/zoom-out` — inbound / outbound callers at map level |
| "Why is this broken / slow / flaky" | `/diagnose` — six-phase debugging loop |
| "Which modules are too shallow" | `/improve-codebase-architecture` |
| UI styling, design tokens, component aesthetics | `/ui-design-director` |

This skill explains a mechanism **in depth**, anchored to `file:line`; `/zoom-out`
orients you when you don't yet know the area — run it first, then this. Explaining
the implementation *behind* a UI flow is in scope; choosing how it looks is not.

A filled-in report: [EXAMPLES.md](./EXAMPLES.md).
