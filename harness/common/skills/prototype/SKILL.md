---
name: prototype
description: Builds a throwaway prototype to flesh out a design before committing to it. Routes between two branches — a runnable terminal app for state / business-logic questions (node-api, django-api, mcp-server, ai-service), or several radically different UI variations toggleable from one route (web-app). Use when the user wants to prototype, sanity-check a data model or state machine, mock up a screen, explore design options, or says "prototype this", "let me play with it", "try a few designs", "what should this look like".
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Prototype

A prototype is **throwaway code that answers a question**. The question decides the shape.

This is the deliberate exception to the harness's "no half-finished implementations / no speculative abstractions" rules — prototype code is throwaway *by design* and must be marked, then deleted or absorbed. It is NOT feature work. For real delivery use `/feature`; for a real fix use `/bugfix`.

## Pick a branch

Identify which question is being answered — from the user's prompt, the surrounding code, or by asking if the user is around:

- **"Does this logic / state model feel right?"** → [LOGIC.md](LOGIC.md). A tiny interactive terminal app that pushes a state machine through cases hard to reason about on paper. Fits node-api / django-api / mcp-server / ai-service work.
- **"What should this look like?"** → [UI.md](UI.md). Several radically different UI variations on a single web-app route, switchable via a `?variant=` URL search param and a floating bottom bar.

Getting the branch wrong wastes the whole prototype. If genuinely ambiguous and the user isn't reachable, default by surrounding code (a backend / serverless module → logic; a web-app page or component → UI) and state the assumption at the top of the prototype.

## Rules that apply to both

1. **Throwaway from day one, clearly marked.** Locate it next to the module or page it prototypes for so context is obvious — but name it so a casual reader sees it's a prototype, not production (include `prototype` in the path / filename). For web-app routes, obey the existing routing convention; don't invent a new top-level structure.
2. **One command to run.** Whatever the codebase already uses — `npm run <name>` (node-api / web-app), `python <path>` / `pytest` (django-api / mcp-server / ai-service / agent-service). The user starts it without thinking.
3. **No persistence by default.** State lives in memory. Persistence is the thing the prototype is *checking*, not something it depends on. **Never point a prototype at a shared or deployed environment (the names in `environments` in `.devkit/config.json`)** — if the question is specifically about persistence, use a local scratch store named `PROTOTYPE — wipe me`.
4. **Skip the polish.** No tests, no error handling beyond what makes it runnable, no abstractions. Learn fast, then delete.
5. **Surface the state.** After every action (logic) or on every variant switch (UI), render the full relevant state so the user sees what changed.
6. **Delete or absorb when done.** Once the question is answered, either delete the prototype or fold the validated decision into the real code — don't leave it rotting.

## When done

The *answer* is the only thing worth keeping. Capture it somewhere durable — the commit message, a ticket, or a `NOTES.md` next to the prototype — along with the question it answered. Devkit has no ADR system; the commit message or ticket is the record. If the user is around, that capture is a quick conversation; if AFK, leave the `NOTES.md` placeholder for them (or you, next pass) to fill the verdict before deleting.

## Composition

A prototype answers a design question *before* committing to an approach. Once it has, the validated logic module or winning UI variant feeds straight into `/feature` (drive the real build with `/tdd`, where the prototype's pure module becomes the first test surface). If the prototype surfaced an unresolved design tree rather than a clean answer, run `/grill-me` on it.
