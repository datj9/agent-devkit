---
name: wait-what
description: "Stop. That last message did not land: re-pitch it plainly."
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: productivity
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Wait, What?

The user's last message from you did not land. Re-pitch it: give a little
context, then say the same thing again, more plainly.

## Rules

- Use the terms in `.claude/rules/glossary.md` and the environment names in `.devkit/config.json`
  not staging, ticket prefixes as written there. If a domain `CONTEXT.md` (or
  `CONTEXT-MAP.md` pointing at one, when the repo has more than one) exists,
  prefer its ubiquitous language for domain terms over any synonym you used
  before.
- Say no new information. This is a clarity pass on what you already said,
  not a chance to add scope, hedge differently, or reconsider the answer.
- Keep it shorter than the original message. If the original was three
  paragraphs, the re-pitch is one.
- Short sentences, one idea per sentence, plain verbs. Avoid nested clauses
  and jargon the user hasn't used themselves.

## Out of scope

- Re-opening the decision. If the user's confusion turns out to be genuine
  disagreement rather than a wording problem, say so and treat it as a new
  question, not a re-pitch.
