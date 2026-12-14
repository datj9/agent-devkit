---
name: grilling
description: Interviews the user relentlessly about a single decision or idea, mapped as a design tree and worked in rounds with a recommended answer per question — a bare interview that writes no plan file. Use when the user says "grill this decision", "interview me about", "stress-test this decision", "talk me through this choice", or wants to pressure-test a choice before committing. For a plan, design, or PRD that needs a consolidated plan for /feature, use /grill-me.
metadata:
  version: 1.1.0
  author: agent-devkit
  bucket: productivity
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Grilling

Interview the user relentlessly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

Work the tree in **rounds**. The **frontier** is every decision whose prerequisites are already settled: the questions you can ask _now_ without guessing at answers you haven't heard yet. Ask the whole frontier in one round: number each question and give your recommended answer. Then wait for the user's answers before the next round.

Format a round like so:

```
Q1 - <question title>: <question body, might be multiple paragraphs, including multiple choices>

Recommended: <your recommended answer>

---

Q2 - <question title>: <question body, might be multiple paragraphs, including multiple choices>

Recommended: <your recommended answer>
```

Each round the user answers reshapes the tree: settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier and ask the next round. A question whose answer depends on another question still open in this round belongs to a _later_ round, not this one.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, glossary drift, etc.), dispatch a sub-agent to find it; don't ask the user for anything you could look up yourself. Don't block on it: a running exploration is an unsettled prerequisite, so only the questions downstream of it wait for the sub-agent to report; ask the rest of the frontier now. The _decisions_ are the user's: put each to them and wait.

The session is done when the frontier is empty: every branch of the design tree visited, nothing left silently assumed. Do not act on it until the user confirms you have reached a shared understanding.

## Out of scope

- Writing a consolidated plan artifact. That is the caller's job — for a
  feature/PRD, tell the user to run `/grill-me` instead, which calls this
  skill for the interview mechanics and adds its own output contract.
