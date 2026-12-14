# Output Patterns

Three shapes, by depth of question. Pick one — don't blend them.

Section headers are English, exactly as written below. Prose may follow whatever
language the engineer is writing in; the headers and the `file:line` evidence do
not change.

## 1. Quick concept

For a simple explanation with no code trace needed.

```markdown
**The Point**
[One sentence.]

**Picture It**
[Small analogy, mini diagram, or concrete example.]

**Worth Remembering**
[2–4 bullets. No data dump.]
```

## 2. Code flow

The default for "how does X work in this codebase".

```markdown
**Quick Picture**
[What happens, one paragraph.]

**Where It Lives**
[Locator table — see below.]

**The Flow**
[Mermaid diagram (3–9 nodes) or numbered execution order. Fold the data path
(inputs, transformed values, persisted state) and the failure path (errors,
retries, early returns) in here when they matter — don't add headers for them.]

**A Concrete Example**
[Walk one real request / event / input through the flow, with actual values.]

**Why It's Built This Way**
[The practical reason, trade-off, or invariant.]

**Look Here Next**
[Files, tests, logs, or commands.]
```

## 3. Architecture or mechanism

For a system shape, cross-service integration, or a technical decision.

```markdown
**Framing**
[Target, current state, constraint.]

**Diagram**
[Small Mermaid / C4-style sketch.]

**The Components**
[Table: component, responsibility, source, boundary.]

**One Real Scenario**
[A concrete event from start to finish.]

**Trade-off / Risk**
[What improves, what worsens, what can fail.]
```

## Locator table

Lead the code sections of patterns 2 and 3 with this unless the question is trivial:

| Piece | Where | Role | Triggered by |
|---|---|---|---|
| Entry point | `path/to/file.ts:42` | What starts the flow | Request / event / command / caller |
| Core function | `path/to/file.ts:88` | Main decision or transformation | Called by entry point |
| Side effect | `path/to/file.ts:130` | DB / API / file / job mutation | Condition that causes it |

## Picking the visual

| Need | Prefer |
|---|---|
| Step-by-step flow | Mermaid flowchart or numbered walkthrough |
| Caller/callee over time | Mermaid sequence diagram |
| Service or module boundaries | Small C4-style Mermaid diagram or component table |
| State changes | State table: before, event, after |
| Trade-offs | Option table: wins, costs, risks |
| Data or metrics | Headline first, then context, then implication |
| Debugging path | Evidence ladder: symptom, source, mechanism, proof |

A filled-in pattern 2 report: [EXAMPLES.md](./EXAMPLES.md).
