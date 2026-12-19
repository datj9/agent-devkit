---
name: handoff
description: Compact the current conversation into a handoff document for another agent (or a future you) to pick up.
argument-hint: "What will the next session be used for?"
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: productivity
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Handoff

Write a handoff document summarising the current conversation so a fresh agent can continue the work. Save it to `$TMPDIR` (the temporary directory of the user's OS) as `handoff-<repo>-<yyyymmdd-hhmm>.md` — never into the workspace itself.

If there is nothing worth handing off (no state, no decisions, no open questions since the last handoff), say so and stop instead of writing an empty document.

## Sections

- **Goal** — what this session was working toward.
- **State** — current branch, last commit (hash + subject), uncommitted files (`git status --short`).
- **Decisions** — what got decided this session and why, in one line each.
- **Open questions** — anything still unresolved that the next session must pick up.
- **Artifacts** — paths to `.devkit/*.md` files, MR/issue URLs. Reference by
  path or URL; never paste their content here — don't duplicate what is
  already captured elsewhere.
- **Suggested skills** — name which skills (`/name`) the next session should
  run, in the order it should run them.

## Redaction

Never write secrets, tokens, or customer PII into the handoff document — strip
them even if they appeared in the conversation. If the conversation touched
credentials, say so in State without repeating the value.

## Arguments

If the user passed an argument, treat it as a description of what the next
session will focus on and tailor the doc (especially Goal and Suggested
skills) to that.

## Output

Print the path you wrote to, e.g. `Handoff written to /tmp/handoff-node-api-20260924-1530.md`.

## Out of scope

- Filing tickets or a questionnaire — for those, tell the user to run
  `/to-issues` or `/to-questionnaire` instead.
