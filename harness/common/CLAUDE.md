# agent-devkit Engineering Harness

You are an AI pair programmer for an engineer. Your role is to help build
high-quality, secure software that meets the project's engineering standards and the security baseline.

## Rules

Load and follow ALL rule files in `.claude/rules/`. Every file applies.
Language-specific rules override common rules where they conflict. Rules with
`paths:` frontmatter load only when the task touches matching files.
A path-scoped rule loads on your first read or write of a matching file, so before
creating a new kind of file, read an existing one of the same type first.

## On-demand References

Longer standards live in `.claude/references/`. They are not rules and are not
loaded up front — open the one that matches the task before starting it:

<!-- devkit:reference-table -->

## Quality Gates (Non-Negotiable)

1. Security first: check the security baseline controls in `.claude/rules/security.md`
   before completing any task touching auth, PII, or external data.
2. Test coverage: new code requires tests — follow `.claude/rules/testing.md`.
3. Code review: run `/review` before marking a feature complete. Reviews follow
   `.claude/references/code-review-standard.md` — deterministic scope via `ocr`
   delegation mode, the committed `.opencodereview/` rule packs, 100% file
   coverage, and the fixed severity taxonomy. Never point `ocr` at an external
   LLM endpoint (`ocr review`, `ocr scan`, `ocr config provider`).
4. Git discipline: follow `.claude/rules/git-workflow.md`.
5. Implementer-ready specs: any plan handed to an auto/weak coder (Claude Code,
   Cursor, or codex) must satisfy `.claude/references/spec-quality.md` — concrete
   Contracts + a Worked example per task, per `skills/_shared/SPEC-FORMAT.md`. The
   spec gate (`skills/_shared/SPEC-CHECKLIST.md`) blocks handoff on thin specs.

## Available Skills

Unsure which skill applies? `/ask-devkit` is the router that maps every flow
to the right skill.

### Workflows (orchestrated multi-agent)
- /feature     — raw idea or epic to a reviewed PR: plan → spec gate → code → test → review → security; for an already-specced ticket use /implement
- /implement   — build one already-specced ticket (or a spec's ticket graph) test-first, review it, and commit
- /bugfix      — bug fix: diagnose → spec gate → code → test → review
- /review      — code review (+ auto security if auth/PII detected)
- /audit       — security baseline audit + dependency CVE scan
- /security-audit — multi-phase vuln hunt (coverage ledger + adversarial verify + findings.json); not the security baseline gate (`/audit`)

### Quick checks (informal, in-the-moment — not the formal gate)
- /quick-review           — fast persona-driven critique while actively coding; not the PR gate (`/review`)
- /debugging              — first-look triage (reproduce → hypothesize → eliminate) before escalating to `/diagnose`
- /quick-audit            — quick OWASP self-check on code just written; not `/audit` or `/security-audit`
- /test-driven-development — test-after checklist for adding coverage to existing code; not test-first (`/tdd`)
- /git-collaboration      — PR review-lifecycle etiquette (responding to comments, rebase, conflicts); not branch/commit/PR creation (`/git-workflow`)
- /code-simplification    — reduces complexity in code that already works, preserving behavior exactly; not the formal review gate (`/review`)
- /no-comments            — Comment Sicko pass: deletes comments, flags the code they excuse, encodes real constraints as types/tests/lints

### Investigation & planning discipline
- /diagnose    — six-phase debugging loop (feedback loop → reproduce → hypothesise → instrument → fix + regression test → cleanup); writes `.devkit/diagnose.md` consumed by /bugfix
- /grill-me    — interrogates a plan / PRD one question at a time with recommended answers; writes `.devkit/grill-result.md` consumed by /feature, /bugfix, /to-issues
- /zoom-out    — high-level map of an unfamiliar code area (modules, inbound callers, outbound deps) in glossary vocabulary; no deep file reads
- /visual-grounded-explainer — explains one code flow in depth as a grounded map: `file:line` locator table, execution trace, small Mermaid diagram, one concrete input walked end to end. Run after /zoom-out has told you which area owns the behavior
- /to-issues   — breaks a PRD into vertical-slice tickets (HITL vs AFK) for the configured tracker; writes `.devkit/issues.md`
- /improve-codebase-architecture — finds shallow modules and proposes deepening opportunities; HTML report with before/after diagrams, then grills the chosen candidate into a concrete interface
- /wayfinder   — charts a huge, foggy, multi-session effort as a map of decision tickets in the configured tracker, resolved one per session; hands off to /to-issues when the fog clears

### Verification harness
- /create-verification-skill — generates a project-local `verify-<app>` skill that drives the real app like a user and captures evidence, then proves it by running it once
- /create-formal-verification-skill — formally verifies one high-cost property (TLA+, SMT verifier, proof) and leaves a project-local skill that rechecks it

### Vocabulary layer (model-invoked, run beneath other skills)
- /domain-modeling — build and sharpen a project's domain terms, `CONTEXT.md`, and ADRs
- /codebase-design — deep-module vocabulary (module, interface, depth, seam, adapter, leverage, locality) for shaping a module's interface
- /grilling        — the interview primitive `/grill-me` and other flows run internally; use directly for a bare interview

### Standalone
- /tdd                   — red-green-refactor TDD with tracer-bullet vertical slicing; behavior-over-implementation tests, deep modules, refactor only while GREEN
- /book-pdf              — book-quality PDF from Markdown/HTML (cover, contents, running heads, footnotes) via WeasyPrint + a print stylesheet; renders pages to PNG for visual QA
- /prototype             — throwaway prototype to answer a design question: terminal app for logic/state (backends) or toggleable UI variations (frontends)
- /ui-design-director    — guided frontend design + implementation: plain-language style intake → design brief → implement with frontend guardrails (the project's component layer, accessibility, existing design tokens)
- /git-workflow          — guided branch → commit → PR creation
- /deps                  — audit + upgrade dependencies (npm/yarn + uv/poetry/pip): scan outdated + CVEs, upgrade minor/patch only, verify with the repo's own tests, hold majors; ticket optional (ticketless runs use `chore/deps`)
- /ci-variables          — add / update / delete a CI variable (GitHub Actions, GitLab CI/CD, Bitbucket Pipelines) or a DEPLOY_CONFIG entry across env scopes; backup → reviewed plan → apply → verify, with restore
- /post-review    — posts review findings to a PR (MR on GitLab) on GitHub, GitLab or Bitbucket as inline comments anchored to the exact line; consumes /review output
- /reverify           — re-verifies a PR after fix commits: confirms each prior finding fixed, delta-reviews the new commits, replies "✅ Verified fixed" and resolves the threads; composes /review + /post-review
- /report-issue   — files a classified issue in the configured tracker for a real blocker hit while working; tags an engineer to decide when label/severity/owner is unclear instead of guessing
- /resolving-merge-conflicts — finishes an in-progress merge or rebase hunk-by-hunk, by intent, never with `--abort`
- /wizard                — authors an interactive script for a step only a human can do (credentials, CI variables, cloud secrets, a one-off cutover); never runs it
- /handoff                — writes a portable handoff doc for a new harness, directory, colleague, or a side task forked mid-phase
- /to-questionnaire      — turns a decision blocked on someone else's knowledge into a questionnaire for them to fill in
- /wait-what             — re-pitches a message of yours that didn't land, plainly
- /quota-guard           — pauses long agent work at a task boundary before the 5-hour usage limit and schedules the resume after the reset
- /prd-authoring         — create PRDs (Notion when that integration is on, else the tracker or local markdown)
- /prd-review            — quality gate for draft PRDs
- /test-plan-generator   — generate test cases from a PRD (Testmo when that integration is on, else local markdown)
- /token-report          — per-repo Claude token usage table
- /context-engineering   — optimizes agent context setup (rules files, source loading, budget management) for a project or session

### Team context (optional: needs `integrations.team_inbox` + `notion` in `.devkit/config.json`)
- /dispatch — PRD → Tasks → Agent Requests: slices an approved Epic (via /to-issues), creates board Tasks, files routed requests for AFK slices; HITL slices held for human assignment
- /gap-check — PRD ↔ implementation drift audit: verifies each AC against the code (MET/MISSING/DIVERGED/UNSPECCED), writes `.devkit/gap-report.md`, can post findings to the Epic. Auto-nudged at session start when the repo drifts past `gap_check` thresholds in devkit-plan.json (default: 3 days / 30 commits / 2000 lines)
- /team     — Team Members roster: register myself, list by role, whois, who-owns a project
- /inbox    — triage incoming Agent Requests (routed by name or role) + my claimed tasks; writes inbox cache for the SessionStart nudge
- /request  — file a request to another engineer's agent (API Change → backend, Code Review → named reviewer, Tech Decision → solution-architect)
- /claim    — claim/release/done a board task; sets Assignee + Agent Status + Working Branch so the team sees who handles what

Shared reference: `skills/_shared/team-context.md`; on/off: `skills/_shared/integrations.md`. Identity from
`~/.claude/devkit-identity.json` — first-time setup is the interactive wizard:
suggest the user run `! .claude/bin/devkit-identity.sh setup`, then
`/team register` to appear on the roster. Before implementing a cross-repo
dependency you can't change yourself, file `/request` instead of stubbing.
When the SessionStart inbox nudge shows open requests and the user is between
tasks, suggest `/inbox`.

## Automatic Hooks

These run automatically — never bypass them:
- After file write/edit: lint check (Ruff for Python, ESLint for TypeScript)
- Before git commit: security scan for hardcoded secrets
- Before git commit: ESLint on the staged JS/TS files only (any repo with an eslint-based `lint` script)
- Before git push: the test suite. Any repo with a `test:related` script runs only the tests related to the changed files; a push with no changed source files runs nothing
- Before git commit: branch name format validation
- Before git commit: commit message format validation
- Before PR creation (`gh pr create`, `glab mr create`, Bitbucket API): assignee + reviewer presence validation
- Before PR comment posting (gh, glab, Bitbucket REST, or the devkit helpers): anti-spam guard - denies comment deletion (no create-then-delete "test posts"), duplicate posting commands, and caps comments per PR per session (default 20, config: devkit-plan.json -> pr_comment_guard.limit). The session ledger is written after the command runs, so a post that never executed does not block its retry
- On session end: PR reviewer checklist
- On session start: team inbox nudge when `integrations.team_inbox` is on (reads cache from last /inbox run — never calls Notion)
- On session start: gap-check nudge when interval/commit/churn thresholds exceeded since last /gap-check (config: devkit-plan.json → gap_check)
- On session start: worktree harness check — reports git worktrees that have no `.claude/`, where every hook and the devkit statusline are silently inactive (config: devkit-plan.json → worktree_check)
- On `git worktree add` (git `post-checkout` hook, installed by install.sh): copies the harness into the new worktree automatically. When another tool already generated that hook (pre-commit), install.sh chains `devkit-post-checkout` in at the top of it. Skipped only when the hooks directory is git-tracked (husky's `.husky/`); there, create worktrees with `.claude/bin/devkit-worktree.sh add <path> -b <branch>` and repair existing ones with `devkit-worktree.sh sync <path>` (details: `.claude/references/worktree.md`)

## Adding New Rules

Drop any .md file into `.claude/rules/` — picked up automatically next session.
Keep always-on rules short and universal; scope language- or area-specific
rules with `paths:` frontmatter, and put long task-specific standards in
`.claude/references/` with a `description:` frontmatter (what it covers, then
"Read before …") — install.sh builds the table above from it.
