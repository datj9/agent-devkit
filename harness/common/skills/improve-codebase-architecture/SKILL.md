---
name: improve-codebase-architecture
description: Surfaces architectural friction in a codebase and proposes deepening opportunities — refactors that turn shallow modules into deep ones for testability and AI-navigability. Outputs a self-contained HTML report with before/after diagrams, then grills the chosen candidate into a concrete interface. Use when the user says "improve architecture", "find refactoring opportunities", "this code is hard to test", "consolidate these modules", "where's the architectural debt", or starts an architecture review in node-api / web-app / django-api / agent-service / mcp-server / ai-backoffice.
metadata:
  version: 1.1.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Improve Codebase Architecture

Surface architectural friction and propose **deepening opportunities** — refactors that turn shallow modules into deep ones. The aim is testability and AI-navigability.

## Vocabulary discipline

For the architecture vocabulary — `module`, `interface`, `implementation`, `depth`, `deep`, `shallow`, `seam`, `adapter`, `leverage`, `locality` — Call the Skill tool with "codebase-design". Don't drift into "component", "service", "API", or "boundary". Consistent language is the point.

For domain terms (business vocabulary specific to the area under review), Call the Skill tool with "domain-modeling". For team process nouns (codebase names, environments, ticket prefixes), use `.claude/rules/glossary.md`. Architecture language names the *shape*; domain-modeling and the glossary name the *thing*.

Key heuristics:

- **Deletion test** — imagine deleting the module. If complexity vanishes, it was a pass-through (kill it). If complexity reappears across N callers, it was earning its keep.
- **The interface is the test surface.** Callers and tests cross the same seam.
- **One adapter = hypothetical seam. Two adapters = real seam.** Don't add a port unless something actually varies across it (typically prod + test).

## Reference files

- `codebase-design` — the full architecture vocabulary, principles, rejected framings, dependency categories, and the "Design It Twice" parallel-interview pattern
- [HTML-REPORT.md](HTML-REPORT.md) — the HTML scaffold, diagram patterns, styling

## Process

### 1. Explore

Map the area first. If you don't know it, run `/zoom-out` and use its module / inbound / outbound map as the starting picture — don't re-walk the call graph by hand.

Then note where you experience friction:

- Understanding one concept requires bouncing between many small modules.
- Modules are **shallow** — interface nearly as complex as the implementation.
- Pure functions extracted only for testability, but the real bugs hide in how they're called (no **locality**).
- Tightly-coupled modules leak across their seams.
- Parts that are untested, or hard to test through their current interface.

Apply the **deletion test** to anything you suspect is shallow.

### 2. Present candidates as an HTML report

Write a self-contained HTML file to the OS temp dir — nothing lands in the repo. Resolve `$TMPDIR` (fall back to `/tmp`), write `<tmpdir>/architecture-review-<timestamp>.html`, open it (`open` on macOS, `xdg-open` on Linux), and tell the user the absolute path.

Each candidate is a card: **Files**, **Problem** (one sentence), **Solution** (one sentence), **Wins** (bullets in glossary terms), **Before/After diagram** (the centrepiece), **recommendation strength** badge (`Strong` / `Worth exploring` / `Speculative`), and a dependency-category tag (from `codebase-design`'s DEEPENING.md). End with a **Top recommendation** section.

Use the team's domain vocabulary for the nouns and `codebase-design` vocabulary for the architecture. Full scaffold and diagram patterns in [HTML-REPORT.md](HTML-REPORT.md).

Do NOT propose interfaces yet. After the file is written, ask: *"Which of these would you like to explore?"*

### 3. Grill the chosen candidate

Once the user picks one, drop into a grilling loop — Call the Skill tool with "grilling" for the same one-question-at-a-time discipline. Walk the design tree: constraints, dependencies (classify with `codebase-design`'s DEEPENING.md), the shape of the deepened module, what sits behind the seam, which tests survive.

If the user wants to compare alternative interfaces for the deepened module, use the parallel sub-agent pattern in `codebase-design`'s DESIGN-IT-TWICE.md.

If a candidate's deepened module needs a name that isn't in `.claude/rules/glossary.md` or the area's `CONTEXT.md`, flag the drift — Call the Skill tool with "domain-modeling" to resolve and record it.

## Out of scope

This skill **finds and shapes** deepening opportunities. It does not implement them. Once an interface is agreed, hand off to `/feature` (drive the refactor with `/tdd`) or `/bugfix`. It is not a code review — for line-level review of a diff, use `/review`.
