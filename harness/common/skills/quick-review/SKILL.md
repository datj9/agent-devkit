---
name: quick-review
description: Gives a fast, persona-driven critique of the code you're actively writing — a gut-check before you commit, not a substitute for the formal PR gate. Use when the user says "does this look right", "critique this", "sanity check this code", "quick review before I commit", or wants informal feedback on a function/file they just wrote. For the deterministic PR-scoped review with security baseline escalation and coverage tracking, use `/review` instead.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Quick Code Critique

An informal, in-the-moment review of code you're actively writing — not the
formal PR gate. Use this while coding; use `/review` (`references/code-review-standard.md`)
before opening a PR.

## Review Principles

- **Substance > style**: skip formatting nits (the linter handles those). Find
  bugs, logic flaws, and design errors.
- **Questions > commands**: ask "does this handle null?" instead of "fix this."
- **Findings first**: lead with risks, not a summary of what the code does.

## Checklist

- [ ] **Logic**: requirements met, edge cases handled.
- [ ] **Security**: no injection, secrets, or auth/authz gaps — see `rules/security.md`.
- [ ] **Efficiency**: no N+1 queries, unbounded loops, or obvious re-render/leak issues.
- [ ] **Clean code**: matches `rules/coding-style.md` and `rules/meaningful-names.md`.

## Output Format

For each finding: severity (`[BLOCKER]` / `[MAJOR]` / `[NIT]`), a one-line
explanation of the risk, and a suggested fix.

If the code is about to go into a PR, tell the user to run `/review` before
requesting human review — this skill doesn't check coverage, doesn't escalate
to a security audit, and doesn't produce a verdict artifact.
