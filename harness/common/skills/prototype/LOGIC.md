# Logic Prototype

A tiny interactive terminal app that lets the user drive a state model by hand. Use this when the question is about **business logic, state transitions, or data shape** — the kind of thing that looks reasonable on paper but only feels wrong once you push it through real cases.

Fits node-api handlers, django-api / mcp-server services, ai-backoffice flows, and agent-service logic. For web-app UI exploration use [UI.md](UI.md) instead.

## When this is the right shape

- "I'm not sure if this state machine handles the edge case where X then Y."
- "Does this DTO shape actually let me represent a takeover-with-topup application that's missing a bank code?"
- "I want to feel out what the node-api endpoint should look like before writing it."
- Anything where the user wants to **press buttons and watch state change**.

If the question is "what should this look like" — wrong branch. Use [UI.md](UI.md).

## Process

### 1. State the question

Before writing code, write down the state model and the question being prototyped. One paragraph, in the prototype's `NOTES.md` or a comment at the top of the file. A logic prototype that answers the wrong question is pure waste — make the question explicit so it can be checked later, whether the user is watching now or returning to it AFK. Use `.claude/rules/glossary.md` vocabulary for the nouns.

### 2. Pick the language

Use whatever the host codebase uses:

- **node-api / web-app** → TypeScript via `npm` / `npx tsx <path>`
- **django-api / mcp-server / ai-backoffice / agent-service** → Python via `python <path>` or `pytest`

Match existing conventions for tooling — don't add a new package manager or runtime just for the prototype.

### 3. Isolate the logic in a portable module

Put the actual logic — the bit answering the question — behind a small, pure interface that could be lifted into the real codebase later. The TUI around it is throwaway; the logic module shouldn't be.

The right shape depends on the question:

- **A pure reducer** — `(state, action) => state`. Good when actions are discrete events and state is a single value.
- **A state machine** — explicit states and transitions. Good when "which actions are even legal right now" is part of the question.
- **A small set of pure functions** over a plain data type. Good when there's no implicit current state — just transformations.
- **A class or module with a clear method surface** when the logic genuinely owns ongoing internal state.

Pick whichever shape best fits the question being asked, *not* whichever is easiest to wire to a TUI. Keep it pure: no I/O, no terminal code, no `console.log` for control flow. The TUI imports it and calls into it; nothing flows the other direction.

This is what makes the prototype useful past its own lifetime — when the question is answered, the validated reducer / machine / function set lifts straight into the real module as a deep module (Call the Skill tool with "codebase-design"). The TUI shell gets deleted.

### 4. Build the smallest TUI that exposes the state

Build it as a **lightweight TUI** — on every tick, clear the screen (`console.clear()` / `print("\033[2J\033[H")` / equivalent) and re-render the whole frame. The user always sees one stable view, not ever-growing scrollback.

Each frame has two parts, in this order:

1. **Current state**, pretty-printed and diff-friendly (one field per line, or formatted JSON). Use **bold** for field names or section headers and **dim** for less important context (timestamps, IDs, derived values). Native ANSI escape codes are fine — `\x1b[1m` bold, `\x1b[2m` dim, `\x1b[0m` reset. No styling library needed unless one is already in the codebase.
2. **Keyboard shortcuts** at the bottom: `[a] add applicant  [s] submit  [r] reject  [t] tick clock  [q] quit`. Bold the key, dim the description (or vice versa) — whatever reads cleanly.

Behaviour:

1. **Initialise state** — a single in-memory object/struct. Render the first frame on start.
2. **Read one keystroke (or one line)** at a time, dispatch to a handler that mutates state.
3. **Re-render** the full frame after every action — don't append, replace.
4. **Loop until quit.**

The whole frame fits on one screen.

### 5. One command to run

Add a script to the codebase's existing task runner — `package.json` scripts for node-api / web-app, `pyproject.toml` / `Makefile` / `justfile` for Python repos. The user runs `npm run prototype:<name>` or `python -m prototype.<name>` — never need to remember a path. If the host repo has no task runner, put the command at the top of the prototype's `NOTES.md`.

### 6. Hand it over

Give the user the run command. They drive it; the interesting moments are when they say "wait, that shouldn't be possible" or "huh, I assumed X would be different" — those are the bugs in the *idea*, which is the whole point. If they want new actions added, add them. Prototypes evolve.

### 7. Capture the answer

When the prototype has done its job, the answer is the only thing worth keeping. If the user is around, ask what it taught them. If not, leave a `NOTES.md` so the answer can be filled in (by them, or by you if you watched the session) before the prototype gets deleted. The captured answer should land in the eventual commit message or the LT- / AI- ticket driving the real implementation.

## Anti-patterns

- **Don't add tests.** A prototype that needs tests is no longer a prototype — that's `/tdd` territory, after the answer is locked.
- **Don't wire it to a real database.** Use in-memory state unless the question is specifically about persistence — and even then, never qc / uat / training / prod.
- **Don't generalise.** No "what if we wanted to support X later." The prototype answers one question.
- **Don't blur the logic and the TUI together.** If the reducer / state machine references `console.log`, prompts, or terminal escape codes, it's no longer portable. The TUI is a thin shell over a pure module.
- **Don't ship the TUI shell into production.** The shell is optimised for being driven by hand from a terminal. The logic module behind it is the bit worth keeping.
