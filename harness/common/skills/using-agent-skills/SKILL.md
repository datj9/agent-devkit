---
name: using-agent-skills
description: Discovers and invokes the right agent-devkit skill for the task at hand, and enforces the operating behaviors that apply across all of them. Use when starting a session, unsure which skill or slash command applies, or handing off between skills mid-task. This is the meta-skill that governs how all other skills are discovered and invoked.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: productivity
  status: deprecated
  source: agent-devkit
---

# Using Agent Skills

Deprecated: run `/ask-devkit`.

## Overview

The agent-devkit is a fixed set of skills under `.claude/skills/` (workflows,
quick checks, investigation/planning, standalone, and team-context — see
`.claude/CLAUDE.md` under "Available Skills" for the full catalogue with
one-line summaries and trigger phrases). This meta-skill does not re-list them —
that list lives in exactly one place so it can't drift. It tells you how to pick
among them and the behaviors that apply no matter which one is active.

## Skill Discovery

Route by what's actually happening, not by an invented development phase:

```
Full feature, end to end ───────────→ /feature
Bug report / regression ────────────→ /bugfix
Hard bug, need root cause first ────→ /diagnose        (feeds /bugfix)
Quick triage before escalating ─────→ /debugging
Plan or PRD feels underspecified ───→ /grill-me
Unfamiliar code area ───────────────→ /zoom-out → /visual-grounded-explainer
PRD ready, need tickets ────────────→ /to-issues → /dispatch
Writing tests, test-first ──────────→ /tdd
Adding tests to existing code ──────→ /test-driven-development
Frontend UI work ───────────────────→ /ui-design-director
Throwaway design question ──────────→ /prototype
Context setup feels off ────────────→ /context-engineering
Architecture feels shallow ─────────→ /improve-codebase-architecture
Formal MR review gate ──────────────→ /review            (+ /audit if auth/PII)
Informal review while coding ───────→ /quick-review, /quick-audit
Code works but is too complex ──────→ /code-simplification
Branch / commit / MR mechanics ─────→ /git-workflow
MR review-lifecycle etiquette ──────→ /git-collaboration
Post findings to a GitLab MR ───────→ /post-gitlab-review
Re-check fixes on a reviewed MR ────→ /reverify-mr
Dependency audit / upgrade ─────────→ /deps
PRD vs implementation drift ────────→ /gap-check
Blocked, need to file an issue ─────→ /report-gitlab-issue
Team coordination ──────────────────→ /team, /inbox, /request, /claim
```

If nothing matches, don't force one — proceed without a skill rather than
stretching the closest match over an unrelated task.

## Core Operating Behaviors

These apply at all times, across every skill:

1. **Surface assumptions.** Before implementing anything non-trivial, state
   what you're assuming about scope, behavior, and constraints. Don't silently
   fill in ambiguity — per `.claude/rules/agent-behavior.md`.
2. **Manage confusion actively.** Inconsistent requirements or conflicting
   signals: stop, name the specific confusion, present the tradeoff or ask —
   don't guess and proceed.
3. **Push back when warranted.** Point out concrete downsides (quantify when
   you can), propose an alternative, and accept the decision once the human
   has the full picture. Sycophancy is a failure mode.
4. **Enforce simplicity.** Prefer the boring, obvious solution — see
   `.claude/references/design-principles.md` (KISS/YAGNI) before adding abstraction.
5. **Maintain scope discipline.** Touch only what the task requires — see
   `.claude/rules/agent-behavior.md` ("Surgical Changes"). Don't clean up,
   refactor, or rename adjacent code as a side effect.
6. **Verify, don't assume.** A task isn't complete until its verification step
   passes — tests, build output, or runtime data, not "looks right." Each
   skill defines its own Verification section (or equivalent checklist); that
   is the bar for that task — check it before reporting done.

## Skill Rules

1. Check for an applicable skill before starting work — skills encode
   processes that prevent common mistakes.
2. Skills are workflows, not suggestions. Follow their steps in order; don't
   skip a verification step.
3. Multiple skills chain naturally, e.g. `/grill-me` → `/to-issues` →
   `/feature` → `/review`. Compose by invoking the next skill, never by
   inlining its logic — that's how this file drifted from the real catalogue
   in the first place.
4. When in doubt on a non-trivial task with no plan yet, start with
   `/grill-me` or `/feature` rather than guessing at scope.
