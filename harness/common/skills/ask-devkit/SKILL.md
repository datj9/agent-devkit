---
name: ask-devkit
description: Ask which devkit skill or flow fits your situation. A router over every skill in this repo.
disable-model-invocation: true
metadata:
  version: 1.1.1
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Ask Devkit

You don't remember every skill, so ask `/ask-devkit`.

## Main flow: idea to shipped MR

1. `/grill-me` sharpens a vague idea, plan, or PRD by interview, working the
   frontier of open questions one round at a time with a recommended answer
   per question. If a question needs a runnable answer
   (state, business logic, a UI you must see), detour: `/handoff` out, run
   `/prototype` to answer it with throwaway code, then `/handoff` back.
2. **One session** -> `/feature` (full pipeline: plan -> spec gate -> code ->
   test -> review -> security). **Multi-session** -> `/to-issues` splits the
   plan into tracer-bullet tickets, then `/implement` per ticket, `/clear`ing
   context between each one.
3. `/implement` drives `/tdd` internally at each seam, then runs `/review` on
   the diff before committing.
4. Ship: `/review` (auto-runs a security check if it flags auth/PII/financial code) ->
   `/git-workflow` opens the MR -> `/post-gitlab-review` posts findings ->
   `/reverify-mr` re-checks fix commits.

## On-ramps

- Bug or regression -> `/bugfix` (runs `/diagnose` internally at Step 2);
  quick first-look triage before escalating -> `/debugging`.
- A greenfield or huge feature build, too big for one session, where the way
  forward isn't visible yet -> `/wayfinder` charts it as a map of decision
  tickets, then hands off to `/to-issues` when the fog clears.
- Team coordination -> `/inbox`, `/dispatch`, `/claim`, `/request`, `/team`.
- PRD vs implementation drift -> `/gap-check`.
- Unfamiliar code -> `/zoom-out`, then `/visual-grounded-explainer` for one
  flow in depth.
- Codebase feels hard to test or navigate -> `/improve-codebase-architecture`
  surfaces deepening opportunities.

## Vocabulary layer

Model-invoked references other skills pull in; reach for them directly when
the words, not the process, are the problem.

- `/domain-modeling` — sharpen the project's domain terms, `CONTEXT.md`, ADRs.
- `/codebase-design` — deep-module vocabulary (module, interface, depth,
  seam, adapter, leverage, locality) for shaping a module's interface.
- `/grilling` — the interview primitive `/grill-me` and the on-ramps above
  run internally; reach for it directly for a bare interview with no wrapper.

## Standalone

- `/wizard` — authors a script for a step only a human can do (credentials,
  CI variables, cloud secrets, a one-off cutover). Model-invoked.
- `/resolving-merge-conflicts` — finishes an in-progress merge or rebase
  hunk-by-hunk, by intent, never with `--abort`.
- `/handoff` — writes a portable handoff doc for a new harness, directory,
  colleague, or a side task forked mid-phase.
- `/to-questionnaire` — turns a decision blocked on someone else's knowledge
  into a questionnaire for them to fill in.
- `/wait-what` — re-pitches a message of yours that didn't land, plainly.
- `/quota-guard` — pauses long agent work at a task boundary before the
  5-hour usage limit and resumes after the reset.
- `/tdd` — red-green-refactor, test-first, one behavior at a time.
- `/test-driven-development` — test-after checklist for existing code.
- `/prototype` — throwaway code that answers one design question.
- `/book-pdf` — a clean, book-quality PDF from Markdown or HTML.
- `/ui-design-director` — guided jupiter UI design and implementation.
- `/deps` — dependency audit and upgrade (minor/patch, hold majors).
- `/ci-variables` — add/update/delete a CI variable or DEPLOY_CONFIG entry, with backup + verify.
- `/code-simplification` — reduces complexity in code that already works.
- `/no-comments` — deletes comments, flags the code they excuse.
- `/create-verification-skill`, `/create-formal-verification-skill` — generate
  a project skill that drives the real app / formally rechecks one property.
- `/git-collaboration` — MR review-lifecycle etiquette (comments, rebase).
- `/context-engineering` — optimizes an agent's context setup for a project.
- `/quick-review`, `/quick-audit` — informal in-the-moment checks, not the
  formal `/review` / `/audit` gates.
- `/security-audit` — coverage-led vulnerability hunt with adversarial verify
  and `findings.json`; not the ISO 27001 `/audit` gate.
- `/token-report` — per-repo Claude token usage.
- `/prd-authoring`, `/prd-review`, `/test-plan-generator` — author a PRD in
  Notion, gate it for quality, then generate its Testmo test cases.
- `/report-gitlab-issue` — files a classified issue for a real blocker.

## Phase boundaries

At a phase boundary (grilling done, implementation done, QA done) pick one:
continue, `/clear`, `/handoff`, a subagent, or `/compact`. Read
[PHASE-BOUNDARIES.md](PHASE-BOUNDARIES.md) for the ordered tree behind that
choice.
