# agent-devkit

**Team-specific** engineering rules, workflows, and guard rails for AI coding tools. Works with Claude Code, OpenAI Codex CLI, DeepSeek Harness (`dsh`), Google Gemini CLI, and Hermes Agent.

### What this is NOT

This is not a replacement for Claude Code's built-in skills, agents, or context management. Those are general-purpose and work great out of the box. **agent-devkit adds the team layer on top:**

- **Team conventions** — git branch format (`feat/PROJ-123`), commit style, PR requirements, configurable ticket prefixes, environments and protected branches (`.devkit/config.json`), glossary terms
- **Security posture** — security baseline controls (access control, data protection, audit logging, secure development), schema validation at API boundaries, JWT signature verification, CSRF on state-changing requests
- **Project knowledge** — optional stack packs under `harness/packs/<stack>/` and per-repo project skills under `harness/projects/<name>/`
- **Workflows** — `/feature`, `/bugfix`, `/review`, `/audit` orchestrate agents through a plan → code → test → review → security pipeline
- **Guard rails** — block pushes to protected branches (`main`/`master` by default), enforce branch naming, scan for hardcoded secrets before commit

No AI tool ships with any of this. That's why you need it.

### Why one devkit across tools

| Problem | How devkit solves it |
|---|---|
| Engineer A uses Claude Code, Engineer B uses Codex, Engineer C uses Gemini — all produce different code style | One `install.sh` generates the right config format for each tool, same rules everywhere |
| New engineer joins, spends a day configuring their AI tool | `install.sh typescript` and they're done |
| AI doesn't know your stack (Hasura remote schemas, antd wrappers, DRF) or your environment names | Stack packs and `.devkit/config.json` teach it — no per-session prompting needed |
| Someone accidentally force-pushes to `main` or commits a `.env` file | Hooks block it before it happens (automatic on Claude Code and Codex; manual gates on Hermes) |
| Polyglot project (TypeScript + Python) gets half the rules | `install.sh typescript python` installs both without conflicts |

### Supported tools

| Tool | What gets installed | Command |
|---|---|---|
| **Claude Code** | Full harness: rules + hooks + skills + agents + bin | `install.sh typescript` |
| **OpenAI Codex CLI** | `AGENTS.md` + `.agents/skills` + `.codex/{rules,hooks,agents,bin}` | `install.sh typescript --target codex` |
| **DeepSeek Harness (`dsh`)** | `AGENTS.md` + `.agents/{skills,rules,hooks,agents,bin}` + `hooks.json` | `install.sh typescript --target deepseek` |
| **Google Gemini CLI** | `.gemini/GEMINI.md` — all rules in one file | `install.sh typescript --target gemini` |
| **Hermes Agent** | `.hermes/` harness + explicit workflow gates | `install.sh typescript --target hermes` |

> Claude Code gets the richest experience (automated hooks, orchestrated workflows, guard rails).
> Codex gets first-class Codex surfaces: repo `AGENTS.md`, repo skills, custom subagents, hooks, rules, and bin helpers.
> DeepSeek Harness reads `AGENTS.md` and `.agents/skills/` natively; its hooks run through the
> `dsh-hooks-claude-code` bridge, so they stay off until `.agents/hooks.cordis.yml` is composed in.
> Gemini gets the same engineering rules without the automation layer.
> Hermes Agent uses explicit workflow gates: run `.hermes/hooks/pre-commit.sh` and
> `.hermes/hooks/pre-push.sh` manually before commit/push (option B per design).

---

## What's included

| Component | Purpose |
|-----------|---------|
| Harness (CLAUDE.md + rules + hooks) | Active in every Claude Code session |
| /ask-devkit | Router: maps every flow to the right devkit skill for the situation at hand |
| **Workflows** | |
| /feature | Raw idea or epic to a reviewed PR: plan → spec gate → code → test → review → security; for an already-specced ticket use `/implement` |
| /implement | Builds one already-specced ticket (or a spec's ticket graph) test-first, reviews it, and commits |
| /bugfix | Bug fix: diagnose → spec gate → code → test → review |
| /review | Code review against the deterministic scope + committed rule packs (+ auto security if auth/PII detected) |
| /audit | Security baseline audit + dependency CVE scan, using the security-only rule pack |
| /security-audit | Coverage-led vulnerability hunt (vendored Cloudflare workflow) with adversarial verify and `findings.json` — not the security baseline gate (`/audit`) |
| **Quick checks (informal, in-the-moment)** | |
| /quick-review | Fast persona-driven critique while actively coding — not the PR gate (`/review`) |
| /debugging | First-look triage (reproduce → hypothesize → eliminate) before escalating to `/diagnose` |
| /quick-audit | Quick OWASP self-check on code just written — not the security baseline gate (`/audit`) |
| /test-driven-development | Test-after checklist for adding coverage to existing code — not test-first (`/tdd`) |
| /git-collaboration | PR review-lifecycle etiquette — responding to comments, rebase, conflicts — not branch/commit/PR creation (`/git-workflow`) |
| /code-simplification | Reduces complexity in code that already works, preserving behavior exactly — not the formal review gate (`/review`) |
| /no-comments | Comment Sicko pass (adapted from pstack): deletes comments, flags the code they excuse, encodes real constraints as types/tests/lints |
| **Investigation & planning discipline** | |
| /diagnose | Six-phase debugging discipline (build feedback loop → reproduce → hypothesise → instrument → fix + regression test → cleanup). Output: `.devkit/diagnose.md` |
| /grill-me | Interrogates a plan / PRD one question at a time with recommended answers until ambiguity collapses. Output: `.devkit/grill-result.md` |
| /zoom-out | Maps an unfamiliar codebase area at a higher level — modules, inbound callers, outbound deps — in glossary vocabulary |
| /visual-grounded-explainer | Explains one code flow in depth as a grounded map — `file:line` locator table, execution trace, small Mermaid diagram, one concrete input walked end to end |
| /to-issues | Breaks a PRD into vertical-slice tickets (HITL vs AFK) for the configured tracker. Output: `.devkit/issues.md` |
| /improve-codebase-architecture | Finds shallow modules, proposes deepening opportunities. Output: self-contained HTML report in `$TMPDIR` with before/after diagrams |
| /wayfinder | Charts a huge, foggy, multi-session effort as a map of decision tickets in the configured tracker, resolved one per session; hands off to `/to-issues` when the fog clears |
| **Verification harness (adapted from pstack)** | |
| /create-verification-skill | Generates a project-local `verify-<app>` skill that drives the real app like a user and captures evidence, proven by one end-to-end run |
| /create-formal-verification-skill | Formally verifies one high-cost property (TLA+, SMT verifier, proof) and leaves a project-local skill that rechecks it |
| **Vocabulary layer (model-invoked, run beneath other skills)** | |
| /domain-modeling | Builds and sharpens a project's domain terms, `CONTEXT.md`, and ADRs |
| /codebase-design | Deep-module vocabulary (module, interface, depth, seam, adapter, leverage, locality) for shaping a module's interface |
| /grilling | The interview primitive `/grill-me` and other flows run internally; use directly for a bare interview |
| **Standalone Skills** | |
| /tdd | Red-green-refactor TDD with tracer-bullet vertical slicing; behavior-over-implementation tests, deep modules, refactor only while GREEN |
| /book-pdf | Builds a clean, book-quality PDF from Markdown or HTML — cover, contents with page numbers, running heads, page-bottom footnotes, callouts — then renders pages to PNG for visual QA |
| /prototype | Throwaway prototype to answer a design question — terminal app for logic/state (backends) or toggleable UI variations (frontends) |
| /ui-design-director | Guided frontend design + implementation — plain-language style intake → design brief → implement with frontend guardrails (`@ui/*` wrappers, RTL-safe CSS, country-specific component pattern) |
| /git-workflow | Guided branch → commit → PR |
| /deps | Audit + upgrade dependencies (npm/yarn + uv/poetry/pip): scan outdated + CVEs, upgrade minor/patch only, verify with the repo's own tests, hold majors; ticket optional (ticketless runs use `chore/deps`) |
| /ci-variables | Adds, updates, or deletes a CI variable (GitHub Actions, GitLab CI/CD, Bitbucket Pipelines) or one entry inside DEPLOY_CONFIG across chosen env scopes; mandatory backup, reviewed plan, post-write verify, and restore |
| /post-review | Posts review findings to a PR (MR on GitLab) on GitHub, GitLab or Bitbucket as inline comments anchored to the exact line that needs changing; consumes /review output |
| /reverify | Re-verifies a PR after fix commits — confirms each prior finding fixed, delta-reviews the new commits, replies "✅ Verified fixed" and resolves the discussion threads; composes /review + /post-review |
| /report-issue | Files a classified issue in the configured tracker for a real blocker hit while working; tags an engineer to decide when label / severity / owner is unclear |
| /resolving-merge-conflicts | Finishes an in-progress merge or rebase hunk-by-hunk, by intent, never with `--abort` |
| /wizard | Authors an interactive script for a step only a human can do (credentials, CI variables, cloud secrets, a one-off cutover); never runs it |
| /handoff | Writes a portable handoff doc for a new harness, directory, colleague, or a side task forked mid-phase |
| /to-questionnaire | Turns a decision blocked on someone else's knowledge into a questionnaire for them to fill in |
| /wait-what | Re-pitches a message of yours that didn't land, plainly |
| /quota-guard | Pauses long agent work at a task boundary before the 5-hour usage limit, schedules a resume after the reset, and arms a safety net for a mid-task stop |
| /prd-authoring | Create PRDs in Notion |
| /prd-review | Quality gate for draft PRDs |
| /token-report | Per-repository Claude token usage report |
| /test-plan-generator | PRD → Testmo test cases |
| /context-engineering | Optimizes agent context setup — rules files, source loading, error output, and context budget management — for a project or session |
| **Team context (shared working context between engineers' agents)** | |
| /dispatch | PRD → Tasks → Agent Requests: slices an approved Epic via /to-issues, creates board Tasks under it, files routed Agent Requests for AFK slices (HITL held for humans). Re-run = delta only |
| /gap-check | PRD ↔ implementation drift audit: each AC verified against code (MET / MISSING / DIVERGED / UNSPECCED) with `file:line` evidence → `.devkit/gap-report.md` + optional Epic comment. Auto-nudged at session start after 3 days / 30 commits / 2000 changed lines (configurable in `devkit-plan.json` → `gap_check`) |
| /team | Team Members roster: register myself, list by role, whois, who-owns a project |
| /inbox | Triage incoming Agent Requests (routed by name or role) + my claimed tasks. Writes inbox cache for the SessionStart nudge |
| /request | File a request to another engineer's agent: API Change → backend, Code Review → named reviewer, Tech Decision → solution-architect. Page body carries full working context |
| /claim | Claim/release/done a Notion board task — sets Assignee + Agent Status + Working Branch so the team sees who handles what |

### Rules (applies to all tools: Claude, Codex, DeepSeek, Gemini)

These short, always-on rules ship to every target:

| Rule | What it enforces |
|---|---|
| `coding-style.md` | Immutability, file organization (<800 lines), error handling, input validation |
| `meaningful-names.md` | No `tmp`/`val`/`data`/single letters, booleans prefixed `is`/`has`, collections plural |
| `agent-behavior.md` | Think before coding, surgical changes (minimal diffs), goal-driven execution |
| `security.md` | Security baseline controls, no hardcoded secrets, input validation, XSS/CSRF/injection prevention |
| `testing.md` | TDD workflow, 80% coverage minimum, unit + integration + E2E |
| `git-workflow.md` | Branch naming, commit message format, PR requirements |
| `context-hygiene.md` | Session focus — recommends `/clear` or `/compact` when topic shifts |
| `glossary.md` | Canonical team terms — prevents drift across docs and code |
| `dangerous-actions.md` | Blocked operations: `sudo`, `rm -rf`, force push, credential file edits |
| `codegraph.md` | CodeGraph-first tool selection for structural code questions (when a `.codegraph/` index exists) |

Language-specific rules extend these with stack-neutral patterns (TypeScript: type safety, React testing; Python: type hints, Pydantic). Most carry `paths:` frontmatter, so Claude Code loads each one only when the task reads or writes a matching file; `testing.md` stays always-on because where a new test file goes must be known before it is written (e.g. `typescript/react-testing.md` only for test files). [evals/rule-loading](evals/rule-loading/README.md) pins this behaviour; [evals/](evals/README.md) also holds skill-routing evals — re-run both after a Claude Code upgrade.

### On-demand references

Longer, task-specific standards live in `harness/common/references/` (installed to `.claude/references/`, `.codex/references/`, …) instead of `rules/`. Claude Code never auto-loads that directory, so they cost no context until a skill, agent, or the lookup table points the agent at them. Each file carries a skill-style `description:` frontmatter (what it covers, then "Read before …"), and `install.sh` renders the lookup table in CLAUDE.md / AGENTS.md / GEMINI.md from it:

| File | Read when |
|---|---|
| `design-principles.md` | SOLID, KISS, YAGNI, DRY — before adding an abstraction |
| `paradigms.md` | Functional-first default, when OOP earns its place |
| `clean-architecture.md` | The dependency rule (imports point inward), per-repo layer map — before adding a layer or crossing a module boundary |
| `design-patterns.md` | Signal → pattern catalog grounded in real-codebase precedents — before introducing a pattern |
| `code-review-standard.md` | The agent-run review process (scope, rule packs, 100% coverage, severity taxonomy, PASS/FAIL) plus PR author/reviewer checklists |
| `ci-security-triage.md` | Reading the `vulnerability_scan` (Trivy) artifacts — the job is green by construction, and its secret/misconfig findings surface in no forge security tab |
| `spec-quality.md` | Implementer-ready spec rule for plans handed to another coder |
| `worktree.md` | Worktree harness hygiene (husky repos, `devkit-worktree.sh`) |

Gemini and Hermes have no skills, so their instruction file gets the always-on rules in full plus a **rule index** for the rest: a trigger table (file globs / task keywords → file path) that tells the agent which file to open. How to write a new skill: [references/skill-authoring.md](references/skill-authoring.md).

### Stack packs (optional, all targets)

Stack-specific conventions are not installed by default. Add them with `--pack <name>`
(repeatable); each pack ships path-scoped rules into `rules/packs/<name>/` and review
rules that `install.sh` prepends to `.opencodereview/rule.json`.

| Pack | For |
|---|---|
| `react-antd` | React apps wrapping Ant Design behind `@ui/*`, RTL-safe CSS, per-country component overrides |
| `hasura` | Hasura GraphQL gateway with per-service Apollo remote schemas, codegen + `remote_schemas.yaml` workflow |
| `serverless-yup` | Serverless Framework Node.js backends validating DTOs with Yup |
| `django-drf` | Django + DRF: permission classes, simple-history audit trail, `/api/v1` + drf-spectacular |
| `python-ai` | LangChain / LangGraph agent services and Python MCP tool servers |
| `iso27001` | Optional compliance pack: ISO 27001 control mapping (Access Control → A.9.4.1/A.9.4.2, Data Protection → A.10.1.1, Audit Logging → A.12.4.1, Secure Development → A.14.2.5); tells `/audit` and `/review` to cite the control id on every security finding |

```bash
./install.sh typescript --pack react-antd --pack hasura
./install.sh python --pack django-drf
./install.sh typescript --pack iso27001
```

### Project-specific skills (Claude and Codex targets)

On top of the common skills, a repo can get a layer of **project skills** that encode that repo's repeated engineering chores — scaffolds, registration points, and conventions extracted from the real code. They live under `harness/projects/<repo>/skills/` and install with `--project <name>` (or auto-detection — see Installation). No project skill sets ship with the devkit; add your own directory per repo.

Project skills override common skills of the same name (last write wins). Claude installs them into `.claude/skills/`; Codex and DeepSeek Harness install them into `.agents/skills/`. Gemini and Hermes targets do not install project skills.

---

## Flows

Not sure which skill fits? Run `/ask-devkit` — it routes any situation (a raw
idea, a bug, a foggy multi-session effort, a merge conflict, a stuck decision)
to the right skill, and lists every flow it knows about.

---

## Workflow composition

The skills compose into pipelines via markdown artifacts written to `.devkit/`. Pick your entry point based on what you already have, then let the artifacts flow downstream — no skill re-asks the user for context already captured by an upstream skill.

### Where to start

| You have… | Start with | Why |
|---|---|---|
| A vague idea or under-specified PRD | `/grill-me` | Resolves ambiguity before code is written. One question at a time, with a recommended answer, walking 9 axes (glossary drift, scope, ACs, edge cases, auth/PII, BC, country variants, rollout, done). |
| An approved PRD ready to ship | `/to-issues` | Slices it into vertical tickets each cutting every layer end-to-end (schema + API + UI + tests). Each slice is tagged HITL or AFK. |
| A bug or regression | `/bugfix` | Runs `/diagnose` as Step 2 (six-phase loop: feedback loop → reproduce → hypothesise → instrument → fix + regression test → cleanup), then coder → tester → reviewer. |
| Unfamiliar code | `/zoom-out` | Module map + inbound/outbound seams in glossary vocabulary. Run before `/feature` or `/bugfix` when you don't yet know the area. |
| A specific flow you have to actually understand | `/visual-grounded-explainer` | `file:line` locator table, execution trace, a small diagram, and one real input walked end to end. Run after `/zoom-out` has told you which area owns the behavior. |
| A finalized plan and clear scope | `/feature` | Full orchestrated pipeline: plan → spec gate → code → test → review → security. A spec gate blocks handoff to the coder until each task is implementer-ready (concrete Contracts + a Worked example), so a weak/low-context model can build it without re-deriving intent. Standard: `skills/_shared/SPEC-FORMAT.md`; rule: `.claude/references/spec-quality.md`. |
| Code ready to ship | `/review`, then `/git-workflow` | `/audit` auto-runs if `/review` flags auth, PII, or financial code paths. |

### Composition graph

```mermaid
flowchart LR
    subgraph Investigate ["Investigation & planning (no code yet)"]
        ZO["/zoom-out"]
        VG["/visual-grounded-explainer"]
        GM["/grill-me"]
        TI["/to-issues"]
    end

    subgraph Execute ["Orchestrated workflows"]
        FE["/feature"]
        BU["/bugfix<br/>(runs /diagnose<br/>at Step 2)"]
    end

    subgraph Ship ["Ship"]
        RV["/review"]
        AU["/audit"]
        GW["/git-workflow"]
    end

    GM -->|".devkit/grill-result.md"| TI
    GM -->|".devkit/grill-result.md"| FE
    GM -->|".devkit/grill-result.md"| BU
    TI -->|".devkit/issues.md<br/>(per slice)"| FE
    ZO -.->|"chat-only context"| FE
    ZO -.->|"chat-only context"| BU
    ZO -.->|"which area owns it"| VG
    VG -.->|"chat-only context"| FE
    VG -.->|"chat-only context"| BU

    FE --> RV
    BU --> RV
    RV -->|"if auth/PII"| AU
    RV --> GW
    AU --> GW
    GW -->|"creates"| PR((PR open))
```

### Artifacts

| Skill | Artifact | Lifetime |
|---|---|---|
| `/grill-me` | `.devkit/grill-result.md` | Keep until the feature ships — `/feature`, `/bugfix`, and `/to-issues` all read it. |
| `/diagnose` | `.devkit/diagnose.md` | Keep until the fix ships — `/bugfix` Step 4 (Tester) reads the regression seam from Phase 5. |
| `/to-issues` | `.devkit/issues.md` | Paste-ready ticket bodies; engineers file them by hand to keep ownership clear. |
| `/zoom-out` | (chat output only) | Ephemeral by design — it's a map, not a contract. |
| `/visual-grounded-explainer` | (chat output only) | Ephemeral by design — it's an explanation, not a contract. |

`.devkit/` is gitignored. If you stop mid-flight, re-running the same skill picks up where you left off.

### Common patterns

**Net-new feature from a vague request:**
```
/grill-me  →  /to-issues  →  /feature (per slice)  →  /review  →  /git-workflow
```

**Net-new feature from an approved PRD:**
```
/to-issues  →  /feature (per slice)  →  /review  →  /git-workflow
```

**Bug fix in known code:**
```
/bugfix   (Step 2 internally runs /diagnose)
   ↓
/git-workflow
```

**Bug fix in unfamiliar code:**
```
/zoom-out  →  /bugfix  →  /git-workflow
```

**Understanding a flow before you change it:**
```
/zoom-out  →  /visual-grounded-explainer  →  /feature
```

**Pre-merge sanity check on someone else's PR:**
```
/review  (auto-fires /audit if it detects auth / PII / financial code)
```

> When in doubt, run the planning/investigation skill first. The artifact it writes (`.devkit/grill-result.md`, `.devkit/diagnose.md`, `.devkit/issues.md`) is a cheap insurance against the orchestrated workflow going down the wrong path — and it makes the eventual PR description self-explanatory.

---

## Onboarding (New Engineer)

If you are new to the devkit, follow these steps in order:

### 1. Install Claude Code or CCS

```bash
# Claude Code (official Anthropic CLI)
npm install -g @anthropic/claude-code

# Or CCS (community harness — github.com/kaitranntt/ccs)
npm install -g ccs
```

### 2. Install agent-devkit

```bash
git clone <your-git-remote>/agent-devkit.git ~/agent-devkit
cd ~/your-project          # the repo you want the harness in

# Claude Code (full harness — rules, hooks, skills, agents, bin)
~/agent-devkit/install.sh typescript                     # TypeScript repos
~/agent-devkit/install.sh python                         # Python repos
~/agent-devkit/install.sh typescript python              # polyglot repos

# OpenAI Codex CLI (AGENTS.md + skills + hooks + custom subagents)
~/agent-devkit/install.sh typescript --target codex
~/agent-devkit/install.sh typescript python --target codex  # polyglot

# DeepSeek Harness (AGENTS.md + .agents/{skills,rules,hooks,agents,bin})
~/agent-devkit/install.sh typescript --target deepseek       # alias: --target dsh

# Google Gemini CLI (rules only → .gemini/GEMINI.md)
~/agent-devkit/install.sh typescript --target gemini

# Hermes Agent (explicit workflow gates → .hermes/)
~/agent-devkit/install.sh typescript --target hermes

# Preview without writing anything
~/agent-devkit/install.sh typescript python --dry-run
```

The language is the only required argument. Full option reference: [Installation](#installation).

> **Multi-language:** Pass multiple languages for polyglot projects. Language-specific
> rules are installed into subdirectories (`rules/typescript/`, `rules/python/`) so
> they don't overwrite each other. Common rules stay at the root.
>
> **Project skills:** you don't normally pass `--project` — it's auto-detected from the
> directory name. Pass it only when the checkout is named differently from the skill set
> (e.g. an `API/` checkout needs `--project api`).
>
> **Multi-tool:** Codex installs Codex-native repo instructions, skills,
> hooks, custom subagents, rules, and bin utilities. Gemini installs rules only
> (concatenated into a single instruction file). Hermes installs rules plus
> explicit, manually-run workflow gates.

### 3. Set up MCP servers (optional but recommended)

```bash
# Forge access for /review, /audit, /post-review, /reverify on PRs:
#   GitHub: gh auth login   GitLab: glab auth login   Bitbucket: export BITBUCKET_TOKEN
# See setup/forge-github.md, setup/forge-gitlab.md, setup/forge-bitbucket.md

# Optional integrations (off by default): setup/ has Notion and Testmo MCP configuration
```

### 3b. Install the review scope tool

`/review` and `/audit` resolve which files to review — and which checklist applies to each —
with [open-code-review](https://github.com/alibaba/open-code-review) (Apache-2.0). Without it
they still run, but fall back to plain `git diff` scope and say so in their output.

```bash
npm install -g @alibaba-group/open-code-review
ocr --version
```

**Delegation mode only.** The devkit uses `ocr delegate preview` / `ocr delegate rule`, which
never call an LLM — `ocr` enumerates files and resolves rules, and the agent already in your
session does the reading and judging. That keeps private source off any third-party model
endpoint and means there is no second API key to provision. Never run `ocr review`, `ocr scan`,
or `ocr config provider` against a private repo. Full rule: `.claude/references/code-review-standard.md`.

Check what a review would cover, without spending a token:

```bash
ocr delegate preview --format json --from develop --to HEAD
ocr rules check src/api/views.py     # which pattern and layer won for this file
```

### 4. Verify

Open Claude Code in any installed project and type `/review` — you should see the harness respond with the review checklist.

### 5. Learn the workflow

Typical daily workflow:
```
1. /git-workflow       → create branch from QC
2. Write code          → hooks auto-lint on every save
3. /feature            → full feature: plan → code → test → review → security
4. /review             → code review (+ auto security if auth/PII detected)
5. /audit              → security baseline audit + dependency CVE scan
6. /git-workflow       → commit and create PR
```

---

## Installation

```bash
git clone <your-git-remote>/agent-devkit.git ~/agent-devkit
```

### Usage

```
install.sh <language...> [/path/to/project] [--project <name>] [--target <tool>] [--dry-run]
```

Run `~/agent-devkit/install.sh --help` for the same reference on the command line.

| Argument | Required | Values | Default |
|---|---|---|---|
| `<language...>` | **yes** — at least one | `typescript`, `python` (repeat for polyglot) | — |
| `/path/to/project` | no | any **existing** directory | current directory |
| `--project <name>` | no | any dir under `harness/projects/` | auto-detected from the target dir's basename |
| `--target <tool>` | no | `claude`, `codex`, `deepseek` (alias `dsh`), `gemini`, `hermes` | `claude` |
| `--dry-run` | no | — | off (writes files) |
| `--help` / `-h` | no | — | — |

Order doesn't matter — flags and positionals can interleave. Two rules the parser
enforces strictly:

- **A bare word is either a supported language or an existing directory.** Anything
  else aborts (`Unknown argument: web`). Repo *names* are not arguments — pass the
  repo's **path**, or `cd` into it first.
- **`--project` names a skill set, not a directory.** It must match a
  `harness/projects/<name>/` directory or the install aborts.

### Examples

```bash
# Claude Code (default target) — run from inside the repo
cd ~/Documents/Projects/acme/web
~/agent-devkit/install.sh typescript                     # single language
~/agent-devkit/install.sh typescript python              # polyglot repo

# Same thing without cd — pass the path
~/agent-devkit/install.sh typescript ~/Documents/Projects/acme/web
~/agent-devkit/install.sh python    ~/Documents/Projects/acme/api

# Other tools
~/agent-devkit/install.sh typescript --target codex      # AGENTS.md + skills + hooks + subagents
~/agent-devkit/install.sh typescript --target deepseek    # AGENTS.md + .agents/ harness for dsh
~/agent-devkit/install.sh typescript --target gemini     # .gemini/GEMINI.md, rules only
~/agent-devkit/install.sh typescript --target hermes     # .hermes/ + manual workflow gates

# Project skills — auto-detected: dir basename `web` matches harness/projects/web/
~/agent-devkit/install.sh typescript ~/Documents/Projects/acme/web

# ...pass --project explicitly when the dir name doesn't match (odd casing, worktrees)
~/agent-devkit/install.sh python ~/Documents/Projects/acme/API --project api
~/agent-devkit/install.sh typescript ~/Documents/Projects/acme/web-cov-wt --project web --target codex

# Preview without writing anything
~/agent-devkit/install.sh typescript python --dry-run
```

> **Project skills:** `--project <name>` copies `harness/projects/<name>/skills/*` over
> the common skills (same-name dirs override). When omitted it is **auto-detected** from
> the install dir's basename — installing into a dir named `web/` picks up
> `harness/projects/web/` with no flag. The flag wins over detection; pass it when
> the checkout is named something else (e.g. `API/` → `--project api`).
> Only the `claude`, `codex`, and `deepseek` targets install project skills — `gemini` and `hermes` skip them.

### What the installer writes

| Target | Writes |
|---|---|
| `claude` | `.claude/{rules,hooks,skills,agents,bin,statusline}`, `CLAUDE.md`, `settings.json`, `settings.local.json` (statusline — merged into an existing file when `jq` is available), `devkit-plan.json` (kept if already present) |
| `codex` | root `AGENTS.md`, `.agents/skills/`, `.codex/{rules,hooks,agents,bin}`, `.codex/hooks.json`, `.codex/devkit-plan.json` |
| `deepseek` | root `AGENTS.md`, `.agents/{skills,rules,hooks,agents,bin}`, `.agents/hooks.json`, `.agents/hooks.cordis.yml`, `.agents/devkit-plan.json` |
| `gemini` | `.gemini/GEMINI.md` — every rule concatenated into one instruction file |
| `hermes` | root `AGENTS.md`, `.hermes/{rules,workflows,agents,hooks,bin}`, plus `pre-commit.sh` / `pre-push.sh` gates |
| *(all targets)* | `.opencodereview/{rule.json,security-rule.json}` — the review rule packs, merged from the common pack plus the language packs you installed |

Unlike `.claude/`, the `.opencodereview/` packs are meant to be **committed**. The review
standard only holds if every engineer and CI resolve the same globs to the same checklist;
a gitignored copy drifts silently with whichever devkit version each person installed.
Edit the packs in the devkit (`harness/*/opencodereview/rule.json`) and reinstall — never
hand-edit the generated copy, the next install overwrites it.

Two side effects on the `claude` target, both intentional:

1. **`.gitignore`** gains `.claude/` and `.devkit/` — the harness is engineer-local, so a
   branch switch can't wipe it. If `.claude/` is *already* tracked, the installer prints
   a one-time `git rm -r --cached` fix rather than running it for you.
2. **`.git/hooks/post-checkout`** is installed so new worktrees self-provision. Skipped
   with a warning where a hook manager (husky) owns the hooks dir; there, create worktrees via
   `.claude/bin/devkit-worktree.sh add <path> -b <branch>`.

> `codex`, `deepseek`, and `hermes` all write the root `AGENTS.md`, and `codex` and `deepseek`
> share `.agents/skills/` with different rule paths baked into the skill bodies. Installing one
> after the other overwrites the previous — pick one target per repo. (Codex and DeepSeek back up
> a non-devkit `AGENTS.md` first.)

**Update:** pull latest and re-run the same command:
```bash
cd ~/agent-devkit && git pull
~/agent-devkit/install.sh typescript ~/Documents/Projects/acme/web
~/agent-devkit/install.sh python    ~/Documents/Projects/acme/api
```

Re-running is safe and idempotent: `rules/`, `hooks/`, `agents/`, and `bin/` are replaced
wholesale, while `devkit-plan.json` and your `settings.local.json` customizations are preserved.

### Verify

Open Claude Code in the project — the harness is active immediately.

---

## Configuration

All keys are optional. With no config file at all, a repo whose `origin` is on
github.com, gitlab.com (or any host containing `gitlab`) or bitbucket.org works
with neutral defaults.

Two JSON files are merged, per-repo wins (objects merge per key, lists replace):

| File | Scope |
|---|---|
| `~/.config/agent-devkit/config.json` (or `$XDG_CONFIG_HOME/agent-devkit/config.json`, or `$DEVKIT_GLOBAL_CONFIG`) | every repo on this machine |
| `<repo>/.devkit/config.json` | this repo |

| Key | Type | Default | Meaning |
|---|---|---|---|
| `forge` | `github` \| `gitlab` \| `bitbucket` | auto-detect from `git remote get-url origin` | Code host used for PRs (MRs on GitLab), review comments, issues and CI variables |
| `forge_host` | string | the remote's host | Self-hosted host (GitHub Enterprise, self-managed GitLab). Required when the host name does not reveal the forge |
| `tracker` | `github-issues` \| `gitlab-issues` \| `bitbucket-issues` \| `jira` \| `linear` \| `notion` \| `none` | the forge's own issues | Where `/report-issue`, `/to-issues`, `/wayfinder` and PRD skills file work. `none` writes local markdown under `.devkit/` |
| `ticket_prefixes` | list of strings | `[]` | Empty: any `[A-Z][A-Z0-9]+-<n>` ticket id (or none) is accepted. Set: only these prefixes |
| `environments` | list of names or `{"name": ..., "protected": true}` | `[]` | Deploy environments / CI variable scopes. Empty means no environment-specific behaviour. `protected` asks for a typed confirmation before writes |
| `protected_branches` | list of strings | `["main", "master"]` | Branches the push guard refuses to push to directly |
| `integrations` | object | all off | `notion`, `testmo`, `team_inbox`: each active only with `{"enabled": true, ...}` |

Example:

```json
{
  "forge": "gitlab",
  "forge_host": "git.example.com",
  "tracker": "jira",
  "ticket_prefixes": ["PROJ", "OPS"],
  "environments": ["dev", "staging", {"name": "production", "protected": true}],
  "protected_branches": ["main", "develop"],
  "integrations": { "notion": { "enabled": true } }
}
```

One loader reads this everywhere: `harness/common/lib/devkit_config.py` (Python) and
`devkit_config` in `hooks/_lib.sh` (shell). Run
`python3 .claude/lib/devkit_config.py remote` to see the detected forge, host and repo.

Forge credentials: GitHub uses an authenticated `gh`, GitLab an authenticated `glab`,
Bitbucket Cloud `BITBUCKET_TOKEN` or `BITBUCKET_USERNAME` + `BITBUCKET_APP_PASSWORD`.
See `setup/forge-github.md`, `setup/forge-gitlab.md`, `setup/forge-bitbucket.md`.

## Workflows

Workflows are orchestrated multi-agent sequences that combine planning, coding, testing, review, and security into a single command.

### /feature

Full feature implementation: plan → code → test → review → security.
```
/feature
```

Launches the planner agent, then TDD guide, code reviewer, and security reviewer in sequence. Produces implementation with tests and a review report.

### /bugfix

Bug fix workflow: debug → code → test → review.
```
/bugfix
```

Starts with root cause analysis, then fix implementation with TDD, followed by code review.

### /review

Code review with automatic security analysis:
```
/review
/review https://github.com/acme/app/pull/23      # or a GitLab MR / Bitbucket PR URL
```

Reviews code against team conventions. Automatically triggers security review if changes touch auth, PII, or financial data. Output: CRITICAL / HIGH / MEDIUM issues with `file:line` references and a PASS/FAIL verdict.

### /audit

Security baseline audit + dependency CVE scan:
```
/audit
/audit https://github.com/acme/app/pull/23
```

Per-category (access control, data protection, audit logging, secure development) PASS/FAIL with findings. Auto-detects package manager and scans for CVEs. Can post to Notion task or PR comment.

---

## Standalone Skill Examples

### /git-workflow

Guided branch → commit → PR:
```
/git-workflow
```

Prompts for ticket ID, change type, and summary. Creates branch (`feat/PROJ-123`, `fix/login-timeout`), validates commit message, and can create the PR (MR on GitLab) directly with `gh` / `glab` / the Bitbucket API.

### /deps

Audit + upgrade dependencies:
```
/deps PROJ-152   # with a ticket
/deps            # no ticket — branches chore/deps
```

Detects the package manager from the lockfile (npm/yarn + uv/poetry/pip), scans for outdated packages and CVEs, then upgrades minor/patch only — one at a time, verifying each with the repo's own tests before committing on `chore/PROJ-152`. Majors are held as manual. The ticket argument is optional — package upgrades often have no ticket, and a bare `/deps` branches `chore/deps` and drops the `[<ticket>]` brackets from commits and the PR title. Hand off to `/git-workflow` to open the PR.

### /ci-variables

Change a CI/CD variable or a DEPLOY_CONFIG entry, per environment scope:
```
/ci-variables update COMPRESS_FILES_QUEUE_NAME in billing DEPLOY_CONFIG to ${env}-api-compress-documents for dev, staging
```

Backs up every scope of the variable to `~/.agent-devkit-backups/<project>/` (mode 600), prints a per-scope plan and waits for approval, then applies, re-reads the forge and checks changed scopes match the plan and untouched scopes match the backup. Supports add / update / delete for both DEPLOY_CONFIG entries and plain variables; `restore <backup>` rolls back.

### /reverify

Re-verify a PR after the author pushed fixes:
```
/reverify https://bitbucket.org/acme/app/pull-requests/5352
```

Reads the open inline review threads (or `.devkit/review.md`), checks each finding against the current source branch, delta-reviews only the commits pushed since the last review, then replies "Verified fixed in `<sha>`" and resolves each fixed thread. Still-open findings get a reply explaining why and stay unresolved. New issues introduced by the fixes are posted inline via `/post-review`. Works on GitHub, GitLab and Bitbucket through the forge adapter — see `skills/_shared/forge-access.md`.

### /visual-grounded-explainer

Explain one flow as a grounded map instead of prose:
```
/visual-grounded-explainer how does a loan submission reach the bank adapter?
```

Also fires on natural phrasing — "walk me through X", "trace this", "show me the flow", "explain how X works end to end".

Output is a `file:line` locator table, the execution trace (entry point → guardrails → main path → data path → failure path), a 3–9 node Mermaid diagram, and one real input walked end to end — then where to look next. Grounding uses whichever tool `rules/codegraph.md` names for the question — `codegraph_trace` for "how does A reach B", `codegraph_callers` / `codegraph_callees` for call sites — and falls back to reading entry points when the repo has no `.codegraph/` index; anything it could not inspect is labelled conceptual rather than given fake line numbers. Templates: `skills/visual-grounded-explainer/REPORT-FORMAT.md`.

Use `/zoom-out` first if you don't yet know which area owns the behavior — it answers "where does X get called from" and "what depends on this" at map level — and `/diagnose` instead if the question is "why is this broken".

### /book-pdf

Turn Markdown (or HTML) into a PDF that reads like a well-typeset book:
```
/book-pdf turn docs/onboarding.md into a PDF handbook
```

Also fires on natural phrasing — "make a PDF", "export this as a PDF", "a nicely formatted PDF report".

Builds with WeasyPrint and `skills/book-pdf/assets/book.css`: front matter becomes a cover, two or more `#` chapters get a contents page with page numbers, plus running heads, page-bottom footnotes, `::: note|tip|warning|danger` callouts and repeated table headers. It then renders pages to PNG and checks them against `skills/book-pdf/CHECKLIST.md` before handing the PDF over. Falls back to headless Chrome, or to a self-contained HTML file to print, when WeasyPrint can't run. Design rules and how to change fonts, accent colour or page size: `skills/book-pdf/DESIGN.md`.

### /ui-design-director

Guided frontend design + implementation:
```
/ui-design-director
/ui-design-director redesign the loan application summary screen
```

Four modes (Shape / Build / Redesign / Polish). Asks a short plain-language style intake when direction is missing, produces a design brief, then implements with frontend guardrails: `@ui/*` wrappers only, RTL-safe CSS (`ms-`/`me-`/`ps-`/`pe-`), country-specific component pattern (`index.base.tsx` / `index.sa.tsx`).

### /prd-authoring

Create PRDs in Notion:
```
/prd-authoring
```

Requires Notion MCP. See `setup/notion-mcp-setup.md`.

### /prd-review

Quality gate for draft PRDs:
```
/prd-review
```

Requires Notion MCP. See `setup/notion-mcp-setup.md`.

### /test-plan-generator

Generate Testmo test cases from a PRD:
```
/test-plan-generator
```

Requires Testmo MCP. See `setup/testmo-mcp-setup.md`.

### /token-report

Per-repository Claude token usage breakdown:
```
/token-report
```

Prints a table sorted by 7-day usage, covering 5h / 7d / 30d / all-time windows for every registered company project. Backed by `harness/common/bin/devkit-projects.py`.

**First-time setup:**
```bash
~/agent-devkit/harness/common/bin/devkit-projects.py register --parent ~/Documents/Projects/acme
```

This registers the parent directory holding all your repos. From then on, every Claude Code or CCS session whose `cwd` is under that parent is attributed to its immediate child directory (`web`, `mobile`, `api`, …).

**Other CLI subcommands:**
```bash
devkit-projects.py register --path /path/to/repo   # explicit path (overrides parent attribution)
devkit-projects.py list                            # show registered entries
devkit-projects.py remove /path/to/entry           # remove a parent or path
devkit-projects.py report --sort-by 30d            # sort by 30-day usage
devkit-projects.py report --json                   # machine-readable
devkit-projects.py report --no-cache               # bypass 10s cache
```

Registry lives at `~/.claude/devkit-projects.json`. Design doc: `references/2026-05-07-per-repo-token-tracking-design.md`.

---

## Team Context — shared working context between engineers' agents

Every engineer runs their own AI agent. The team-context layer connects them
through Notion so agents stop being silos:

| Problem | Solution |
|---|---|
| Frontend's agent needs a backend API change — backend's agent never hears about it | `/request` files an `API Change` into the shared **Agent Requests** Notion database, routed to role `backend`. Backend engineers' agents pick it up via `/inbox` |
| Nobody can tell who (and which agent) is handling a board task | `/claim` sets Assignee + `Agent Status` + `Working Branch` on the existing Tasks database |
| Review needs a *specific* reviewer; decisions need the solution architect | `/request` with a named Assignee (Code Review) or `Target Role: solution-architect` (Tech Decision). The reviewer's `/inbox` offers "start" → delegates to their agent via `/review` |

**Team structure** lives in two places: each engineer's local identity file
(`~/.claude/devkit-identity.json` — who am I) and the shared **Team Members**
Notion database (who is everyone: name, role, projects, last seen). `/request`
validates assignees against the roster; role routing only reaches registered
engineers.

**Setup (team lead, once):** create the Team Members + Agent Requests databases
and add the two Tasks-database properties — schemas in
`setup/notion-mcp-setup.md`. Record both database IDs in that file.

**Setup (each engineer, once):**
```bash
.claude/bin/devkit-identity.sh setup    # interactive wizard: name, role menu, projects
                                        # (defaults pulled from git config)
```
then in Claude Code: `/team register` — publishes your identity to the roster.

Non-interactive alternative (scripts/agents):
```bash
.claude/bin/devkit-identity.sh set --name dat.nguyen --role backend \
    --projects web,api --notion-person jane.doe@example.com
```

**Daily flow:**
```
session starts → SessionStart hook shows "📥 3 open requests · ✅ 1 answered" (from cache, no Notion call)
/inbox         → triage: claim / start / done / decline
/request       → when your work needs another team (API change, review, decision)
/claim PROJ-8451 → before multi-hour work on a board task
/team list     → who's on the team; /team who-owns web → who to assign
/dispatch PROJ-754 → (lead) fan an approved PRD out: board Tasks + routed Agent Requests
```

**Notify-back loop:** when a request is resolved, the resolver's Done/Declined
comment @mentions you in Notion (native push notification); your next `/inbox`
shows it under "✅ Answers to my requests"; and the SessionStart nudge surfaces
the answered count ambiently. Filing a request is fire-and-forget — the answer
finds you.

Routing, lifecycle, and race rules: `harness/common/skills/_shared/team-context.md`.

**Notion MCP auth trouble?** Use the local OAuth fallback:
```bash
~/agent-devkit/setup/local-notion/setup.sh
```
It mints an OAuth token and writes it into the project `.mcp.json`
(`mcpServers.Notion`). One-time prerequisites in `setup/local-notion/README.md`.
Restart Claude Code afterwards. Never commit `.env` or `.mcp.json`.

---

## Automatic Hooks

| Trigger | Action | What happens on failure |
|---------|--------|------------------------|
| After Claude writes/edits a file | Lint check (Ruff or ESLint) | File flagged, must fix before continuing |
| Before any Bash command | Block destructive commands: `sudo`, `rm -rf` outside allowlist, `git reset --hard`, `git clean -fd`, `git branch -D <protected>`, `git checkout .` when dirty, `curl\|sh`, `wget\|bash` | Tool call rejected |
| Before any Bash command | Block `git push` to `protected_branches` (default main/master), block `--force` pushes anywhere | Tool call rejected |
| Before `git push` | Detect and run tests (`npm run test:fast\|test`, `pytest`, `manage.py test`) with 90s timeout | Push blocked on test failure; escape hatch `DEVKIT_PREPUSH_SKIP=1` |
| Before Write/Edit | Block writes to `.env*` (except templates), `secrets.yml`, `credentials.json`, `*.pem/.key`, `~/.ssh/*`, `~/.aws/*`, `~/.gnupg/*`, `~/.kube/config` | Tool call rejected |
| Before git commit | Security scan for hardcoded secrets | Commit blocked |
| Before git commit | Branch name format validation | Commit blocked with format hint |
| Before git commit | Commit message format validation | Commit blocked with format hint |
| End of session | PR reviewer checklist | Reminder printed (non-blocking) |
| Session start | Team inbox nudge (only with `integrations.team_inbox` on) — open-request count from the cache written by the last `/inbox` run (never calls Notion) | Silent on any error (non-blocking) |
| Session start | Gap-check nudge — suggests `/gap-check` when ≥3 days, ≥30 commits, or ≥2000 changed lines since the last PRD↔implementation audit (`devkit-plan.json` → `gap_check`) | Silent on any error (non-blocking) |

Every block is logged to `.claude/.devkit/hook-log.jsonl` (capped at 500 entries). Run `.claude/bin/devkit-doctor.sh` to see the last 20 hook decisions.

**Customizing**:
- Protected-branch list — `protected_branches` in `.devkit/config.json` (default `["main", "master"]`), read by `block-protected-push.sh` and `block-dangerous-bash.sh`
- rm -rf allowlist — edit the `case "$resolved" in ...` block in `.claude/hooks/block-dangerous-bash.sh`
- Credential file allowlist — edit `.claude/hooks/block-credential-writes.sh`
- Pre-push test skip — `export DEVKIT_PREPUSH_SKIP=1` to disable for the session, or `DEVKIT_PREPUSH_TIMEOUT=180` for a longer timeout
- Ticket format for branch/commit validation — `ticket_prefixes` in `.devkit/config.json` (unset: any `[A-Z][A-Z0-9]+-<n>` id or none). Branch/commit types and examples live in the `git_workflow` block of `.claude/devkit-plan.json`; an explicit `ticket_pattern` there (ERE for the ticket-id part) overrides both.
- Worktree `.claude/` sync — see `harness/common/references/worktree.md`. When you create a new worktree, copy the parent's `.claude/` directory into it so the harness loads there too: `rsync -a --exclude='worktrees/' .claude/ <worktree-path>/.claude/`.

---

## Statusline

The devkit installs a statusline that shows live usage every prompt:

```
[web] feat/PROJ-754 │ Opus 5.5 (1M context)·effort:high │ ctx 42% │ sess 18% │ week 67%
```

| Field | Meaning |
|-------|---------|
| `[project]` branch | Project dir + current git branch |
| Model | From Claude Code `model.display_name`. `1M` detected automatically for Opus 1M sessions |
| `effort:<level>` | The session's effort level (`effort.level` from Claude Code's statusline input); hidden when absent |
| `ctx N%` | Last-turn input+cache tokens / model context window (200K or 1M) |
| `sess N%` | Tokens in rolling 5-hour window / configured session budget |
| `week N%` | Tokens in rolling 7-day window / configured weekly budget |

Colors: green <60%, yellow 60–85%, red ≥85%.

### Data source

The statusline prefers native rate-limit fields from the wrapping CLI's statusline JSON when they exist — these are the exact numbers Anthropic's `/usage` reports:

| Metric | Native field (preferred) | Fallback |
|---|---|---|
| `ctx` | `.context_window.used_percentage` | transcript-tail vs model context size |
| `sess` | `.rate_limits.five_hour.used_percentage` | transcript aggregation vs `devkit-plan.json` |
| `week` | `.rate_limits.seven_day.used_percentage` | transcript aggregation vs `devkit-plan.json` |

**CCS** exposes all three natively. Vanilla Claude Code currently exposes `context_window` but not `rate_limits`, so `sess`/`week` fall back to transcript aggregation there.

Run `.claude/bin/devkit-doctor.sh` to see which source each metric is currently using, and whether any git worktree is missing the harness.

### In git worktrees

`statusLine.command` is `$CLAUDE_PROJECT_DIR`-anchored, like every hook command: Claude Code expands that variable but otherwise passes the string verbatim, so a relative path breaks whenever the session's cwd isn't the project root.

`$CLAUDE_PROJECT_DIR` resolves to the **worktree root**, so a provisioned worktree runs its own copy of the script. A worktree still needs the harness copied in — `.claude/` is gitignored, so `git worktree add` has nothing to check out. An installed `post-checkout` hook does that automatically; where a hook manager owns the hooks dir, use `.claude/bin/devkit-worktree.sh add|sync|status`. See [Troubleshooting](#statusline-changed-shape-or-hooks-stopped-firing-in-a-git-worktree).

### Budget calibration (fallback only)

When native rate-limit fields are absent, `sess` and `week` compare transcript totals against budgets in `.claude/devkit-plan.json`:

```json
{ "session_tokens": 44000000, "weekly_tokens": 880000000 }
```

Defaults approximate Claude Max 5x. Adjust if the fallback estimate drifts from `/usage`. If you're on CCS you can ignore this file entirely — native fields override it.

### Precedence (if you use other harnesses)

The devkit writes its `statusLine` into `.claude/settings.local.json` — the highest-precedence non-enterprise Claude Code settings file. This guarantees it beats any user-level `~/.claude/settings.json` statusLine (e.g. GSD's). To keep your own user-level statusLine instead, install with `DEVKIT_STATUSLINE=global ./install.sh ...` (put `export DEVKIT_STATUSLINE=global` in your shell profile so reinstalls remember it); a reinstall with it set also removes a previously installed devkit statusLine. If something still looks off, run:

```bash
.claude/bin/devkit-doctor.sh
```

It lists every `statusLine` declaration found, shows which one Claude Code will use, and does a dry-run so you can see whether frames advance.

### Reactive updates & animation

Claude Code re-invokes the statusline on conversation updates (throttled ~300ms). We exploit that for animation and freshness:

| Element | Update cadence |
|---|---|
| Spinner (`⠋⠙⠹⠸⠼⠴⠦⠧`) next to the project name | Every refresh — frame picked from monotonic time |
| Bar shimmer (leading-edge sub-block glyph) | Every refresh |
| `ctx %` | Fresh every call — tails current session's JSONL |
| `sess %` / `week %` | 10s cache (windows don't shift meaningfully faster than that) |

To disable animation: `export DEVKIT_STATUSLINE_ANIMATE=0`.

### Pixel pet (optional)

A small pixel pet can sit beside the statusline. Twelve ship in `statusline/pets/` as JSON themes — a character grid plus a palette:

| Pet | Name | |
|---|---|---|
| `cat` | Miu | an orange cat |
| `house` | Rumi | a little home whose windows are its eyes |
| `blob` | Bloop | a green slime |
| `bunny` | Mochi | a fluffy bunny with pink cheeks |
| `penguin` | Pingu | a round penguin that waddles |
| `frog` | Kero | a frog with bulging eyes |
| `ghost` | Boo | a shy little ghost |
| `shiba` | Kuro | a shiba with cream eyebrows and a curled tail |
| `axolotl` | Wupi | a pink axolotl with a little smile |
| `duck` | Quack | the rubber duck you debug with |
| `capybara` | Capy | a capybara with a yuzu on its head |
| `monkey` | Bobo | a code monkey whose screen shows how things are going |

The first interactive `install.sh` run asks **"Add a pixel pet to your statusline? [y/N]"** — no (or Enter) opts out without showing anything; yes shows a preview of every pet and asks which one, then lists how the pet reacts to Claude Code, asks for the motion (`subtle` / `lively`) and offers to add the pet-typing mod (below) to `~/.claude/settings.json`. The choice is stored as `statusline_pet` in `.claude/devkit-plan.json`, so reinstalls keep it and never ask again. Non-interactive installs don't prompt. Change it any time:

```bash
.claude/bin/devkit-pet.py preview
.claude/bin/devkit-pet.py pick --plan .claude/devkit-plan.json
```

To add or refresh just the pet and its hooks in a repo that already has the devkit — without touching rules, skills or any other hook — run `--pet-only` (no language needed; the path defaults to the current directory):

```bash
./install.sh --pet-only ~/code/my-app
cd ~/code/my-app && ~/agent-devkit/install.sh --pet-only
```

With a pet, the statusline becomes four rows: the pet on the left, the header and the `ctx` / `sess` / `week` meters beside it. The `ctx` row also shows the prompt cache: the session hit ratio (`◎ cache 99%`), a countdown once it will go cold within 5 minutes (`⏱ 4m`), or `❄ cold`, and `week` shows whether usage is ahead of the share of the week already gone.

The pet shows one mood and at most one note, the most urgent first:

| Mood | When | Note |
|---|---|---|
| 💦 stressed | the 5-hour window runs out before its reset at the last 30 minutes' pace, or it passes 90% with the reset more than 30 minutes away, or the week passes 90% | `runs out ~15:40 at this pace, before the reset` · `near the 5-hour limit` · `near the weekly limit` |
| 😪 tired | the week is 15+ points ahead of pace, a cache miss in the last 2 minutes, or context past 70% | `~1.4 days left at this pace` · `cache miss: <cause>` · `/compact at the next natural stop` |
| ⏳ tired | the prompt cache goes cold within 5 minutes | `cache cools in 4m · next turn rewrites 345k tokens` |
| 💤 sleepy | no transcript write for 60 seconds | — |
| ♪ happy | nothing to act on | — |

A worse mood shows at once; a calmer one must last 30 seconds before the pet relaxes, so it doesn't flicker. Bobo's screen takes the mood's colour.

While the pet is happy, `.claude/hooks/pet-event.sh` shows what is going on right now. The hook prints nothing (no tokens), takes about 18 ms, and does nothing in a repo without a pet:

| Hook | Pet | Header |
|---|---|---|
| `UserPromptSubmit` | waves for 3 seconds | `!` |
| `PreToolUse` Read · Grep · Glob · WebFetch · WebSearch | reads on a still screen | `📖 Read` |
| `PreToolUse` any other tool | types | `⌨ Bash` |
| `PostToolUseFailure` (not Esc) | red eyes and sweat for 3 seconds, note `Bash failed` | `✗` |
| `Notification` permission prompt | waves until the transcript moves on, note `waiting for you` | `✋` |
| `Stop` | waves for 3 seconds | `🎉` |
| `SubagentStart` / `SubagentStop` | — | `⚙ 2` running subagents |

A tool run or a permission prompt keeps the pet awake past 60 seconds. Pets without frames of their own hold still for each of these (or hop, to wave).

To have the pet type along while **you** type a prompt, load the `pet-typing` mod: it hooks the prompt box's `prompt.edit` event and writes only the time — never the draft — to `~/.claude/devkit-pet/devkit-pet-typing-<session>.txt`, at most twice a second. Add it to `~/.claude/settings.json`:

```json
{ "env": { "CLAUDE_CODE_PLUGIN_DIRS": "~/agent-devkit/statusline/pet-typing-mod" } }
```

or try it for one session with `claude --plugin-dir ~/agent-devkit/statusline/pet-typing-mod`. The pet's state files live in `$CLAUDE_CONFIG_DIR/devkit-pet` (default `~/.claude/devkit-pet`, mode 700); set `DEVKIT_PET_STATE_DIR` to put them elsewhere. The mod's `.claude-plugin/types/` is generated and gitignored; the mod tooling regenerates it. Mods are early-access in Claude Code; without the mod the pet simply doesn't type for you. `statusline_pet_motion` in `devkit-plan.json` is `subtle` (default: still, changing only with the mood) or `lively` (also bobs, blinks and sweats on every refresh).

Each pet/mood picture is rendered once and cached in `.claude/.devkit/pet-cache/`, so a refresh with a pet costs about the same as one without. If anything about the pet fails, the plain statusline prints instead. New pets: add a theme (8 rows, 10–14 columns; `state_colors` recolours pixels per mood; `"bob": false` keeps a scene like Bobo's desk from bobbing) to `statusline/pets/` — `tests/test_devkit_pet.py` checks the format.

### Transcript sources

Aggregation automatically scans both vanilla Claude Code and CCS transcript stores:

- `~/.claude/projects/**/*.jsonl` — vanilla Claude Code
- `~/.ccs/shared/context-groups/*/projects/**/*.jsonl` — CCS (all context groups)

To point at additional stores, set `DEVKIT_TRANSCRIPT_PATHS` (colon-separated absolute paths).

### Performance

- Context tail-read: ~5ms (reads last 2MB of the current session file only).
- Windows aggregation: cached 5s in `/tmp/devkit-usage-windows.json`. Cold scan ~100–200ms depending on transcript volume.
- Animation adds zero overhead — frame index is derived from `time.time()` inside the Python call that was running anyway.

---

## Adding New Rules

Drop any `.md` file into `.claude/rules/` in a Claude project, `.codex/rules/` in a Codex project, or `.agents/rules/` in a DeepSeek Harness project. Re-run the tool from the project root so the root instructions can point the agent at the new rule.

To add a compliance standard to the harness (e.g. SOC 2):
1. Create `harness/soc2/rules/` with rule files
2. Update `install.sh` to accept the new flag
3. Engineers re-run `install.sh`

---

## MCP Setup

- **Forge access** (PRs, review comments, issues, CI variables): `setup/forge-github.md`, `setup/forge-gitlab.md`, `setup/forge-bitbucket.md`
- **Notion MCP** (optional, PRD + team skills, `integrations.notion`): see `setup/notion-mcp-setup.md`
- **Testmo MCP** (optional, test-plan-generator, `integrations.testmo`): see `setup/testmo-mcp-setup.md`

---

## Contributing

### Adding a new skill

1. Create `harness/common/skills/<skill-name>/SKILL.md` with YAML frontmatter:
   ```markdown
   ---
   name: skill-name
   description: What this skill does — shown in skill listing
   metadata:
     version: 1.0.0
     author: agent-devkit
     bucket: engineering
     status: promoted
     source: agent-devkit
   ---

   # Skill Name

   ## Step 1 — ...
   ```

2. Add the skill to `harness/common/CLAUDE.md` under "Available Skills"; Codex and DeepSeek Harness install the same skill under `.agents/skills/<skill-name>/`
3. Add the skill to this README (What's included table + Skills section + usage example)
4. Test it: open Claude Code and run `/skill-name`; open Codex and invoke `$skill-name`; open dsh and run `/skill-name`
5. Commit: `git commit -m "feat: add /skill-name skill"`

### Adding a new rule

1. Decide the scope:
   - **Common** (all languages): `harness/common/rules/<rule-name>.md`
   - **Language-specific**: `harness/<language>/rules/<rule-name>.md`
2. Language-specific rules should start with:
   ```
   > Extends common/rules/<rule-name>.md for <project names>.
   ```
3. Update `install.sh` if the rule file has a new name (existing names are copied automatically)
4. Commit: `git commit -m "feat: add <rule-name> rule"`

### Adding a new hook

1. Create the script in `harness/common/hooks/<hook-name>` (no `.sh` extension for plugin compatibility)
2. Also create `harness/common/hooks/<hook-name>.sh` (for `install.sh` compatibility)
3. Make both executable: `chmod +x harness/common/hooks/<hook-name>*`
4. Register in `harness/common/hooks/hooks.json` under the appropriate event (`PreToolUse`, `PostToolUse`, `Stop`, `SessionStart`)
5. Update `harness/common/CLAUDE.md` under "Automatic Hooks"
6. Commit: `git commit -m "feat: add <hook-name> hook"`

### Adding a new language

1. Create `harness/<language>/rules/` directory
2. Add language-specific rule files (at minimum: `coding-style.md`, `security.md`, `testing.md`)
3. Update `install.sh` to accept the new language flag
4. Commit: `git commit -m "feat: add <language> harness rules"`

### Commit conventions

Follow the git conventions enforced by this very toolkit:
- Format: `<type>(scope?): [<ticket-id>] <subject>`
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`
- Ticket ID in square brackets right after the colon; omit brackets when no ticket applies
- Examples:
  - `feat(code-review): [PROJ-754] add support for inline PR comments`
  - `fix: handle empty config file`
  - `chore: bump README version` (no ticket → no brackets)

### Versioning

- Update `version` in `.claude-plugin/plugin.json` and `package.json`
- Tag releases: `git tag -a v1.2.0 -m "feat: <summary>"`

---

## Troubleshooting

### Hooks not firing

**Symptom:** No lint check after editing a file, or no security scan before commit.

**Check:**
1. Devkit installed? Check `.claude/settings.json` exists and has the hooks section
3. jq installed? Hooks parse JSON — install with `brew install jq`
4. Scripts executable? Run `ls -la .claude/hooks/` — all should be `rwxr-xr-x`

**Fix (project scope):** Re-run install:
```bash
../agent-devkit/install.sh typescript   # or python
```

### Statusline changed shape (or hooks stopped firing) in a git worktree

**Symptom:** In a worktree the devkit bar is replaced by a plainer one — or nothing — and no hooks fire.

**Cause:** `.claude/` is gitignored on purpose, so it is not part of any tree and `git worktree add` produces a worktree with no harness at all. Claude Code then falls back to whatever user-level statusLine you have, which is why this reads as a cosmetic change rather than a broken harness. The real loss is every hook: secret scan, protected-push block, branch/commit validation, PR assignee/reviewer check.

**Check:**
```bash
.claude/bin/devkit-worktree.sh status    # every worktree, harness present or not
.claude/bin/devkit-doctor.sh             # also reports bare worktrees
```

**Fix:**
```bash
.claude/bin/devkit-worktree.sh sync <worktree-path>
```

**Usually it won't happen again.** `install.sh` installs a `post-checkout` git hook, and git runs it after `git worktree add` with the working directory set to the new worktree — so the harness lands before any session opens there.

The exception is repos where a hook manager owns the hooks directory: `git rev-parse --git-path hooks` honours `core.hooksPath`, and husky points it at the **git-tracked** `.husky/`, where writing our hook would create a committable diff that runs for teammates and CI. Install skips such repos with a warning. There, create worktrees through the helper:
```bash
.claude/bin/devkit-worktree.sh add .claude/worktrees/<name> -b feat/PROJ-754
```

A SessionStart hook reports bare worktrees whenever you open a checkout that *does* have the harness (silence it with `worktree_check.enabled: false` in `.claude/devkit-plan.json`).

### /review shows wrong branch or too many files

**Symptom:** Review says `→ main` but the PR targets another branch, or reviews 300+ files.

**Cause:** The workflow couldn't fetch PR metadata from the forge and fell back to diffing against the default branch.

**Fix:** Set up forge access and check it:
```bash
.claude/bin/devkit-forge remote          # which forge / host / repo
.claude/bin/devkit-forge meta <pr-url>   # can it read the PR?
# GitHub: gh auth login   GitLab: glab auth login --hostname <host>
# Bitbucket Cloud: export BITBUCKET_TOKEN=...   (see setup/forge-*.md)
```

### Lint hook fails with "command not found"

**Symptom:** `ruff: command not found` or `npx: command not found` after editing a file.

**Fix:**
```bash
# Python projects
pip install ruff

# TypeScript projects — npx comes with Node.js
node --version   # should be >= 18
```

### Security scan false positive

**Symptom:** Hook blocks commit saying "potential hardcoded secret" but the value is not a real secret.

**Check:** The regex looks for patterns like `API_KEY = 'long_string'`. False positives happen with:
- Test fixtures with dummy values
- Config templates with example values

**Fix:** The hook already excludes patterns containing `test`, `mock`, `example`, `placeholder`, `your_`, `os.environ`, `getenv`, `get_settings`. If your case isn't covered, update `harness/common/hooks/pre-commit-security.sh` (or the extensionless `harness/common/hooks/pre-commit-security`) — add your pattern to the `grep -vEi` exclusion line.

### Statusline (or the whole harness) disappears after switching branches

**Symptom:** After `git checkout <branch>` (often switching to the base branch before branching), the statusline goes blank and skills/agents/rules stop working — even though `.claude/settings.local.json` is still on disk.

**Cause:** The `.claude/` harness got **committed** on your working branch, but the branch you switched to predates the install and lacks those commits. `git checkout` deletes every tracked `.claude/` path absent on the target branch — including `.claude/bin/devkit-statusline.sh`, which the statusLine command points at. The setting survives (`settings.local.json` is globally ignored) but its target script is gone, so the statusline renders empty and the rest of the harness is silently wiped.

**Fix:** The harness is engineer-local tooling — install it per checkout with `install.sh`, don't commit it. `install.sh` now adds `.claude/` and `.devkit/` to the project's `.gitignore` so branch switches never touch it. If `.claude/` was **already committed** before you upgraded, `.gitignore` alone won't untrack it — run this once:
```
git rm -r --cached --ignore-unmatch .claude .devkit && git commit -m "chore: untrack engineer-local devkit harness"
```
Then re-run `install.sh` (or just restore the files) and the harness stays put across every checkout. The installer prints this same warning when it detects an already-tracked `.claude/`.

### Branch name rejected

**Symptom:** `Invalid branch name: 'my-branch'`

**Fix:** The branch format is `<type>/<ticket-id>` or `<type>/<lowercase-slug>`. Examples:
```
feat/PROJ-123         # with a ticket
fix/login-timeout     # no ticket
```

With `ticket_prefixes` set in `.devkit/config.json`, a ticket with one of those prefixes is required; the exception is a chore matched by `git_workflow.ticketless_branch_pattern` (default `chore/deps(-[a-z0-9._-]+)?`), e.g. `chore/deps` for a `/deps` upgrade. See `.claude/rules/glossary.md`.

Valid types: `feat`, `cr`, `fix`, `bugfix`, `test`, `chore`, `docs`, `devops`, `release`, `refactor`, `hotfix`

`hotfix/*` is additionally restricted to branching off `master`/`main` — creating one from `develop` (or anything else) is rejected. Use `fix`/`bugfix` for non-production-urgent work.

### Commit message rejected

**Symptom:** `Invalid commit message: 'Updated the login page'`

**Fix:** Use conventional commits format with bracketed ticket ID:
```
feat(auth): [PROJ-123] add JWT refresh token endpoint
fix(loan): [PROJ-456] handle null bank code in submission
docs: update README with install instructions       # no ticket → no brackets
```

Format: `<type>(scope?): [<ticket-id>] <subject>` — present tense, not capitalized, no period, max 72 chars. Drop the brackets when the commit genuinely has no ticket.

### MCP server not connecting

**Symptom:** Skills that need Notion/Testmo (when enabled) or a forge MCP server fail with "no MCP tools available".

**Fix:**
1. Check MCP status: `/mcp` in Claude Code
2. Restart MCP servers: `/mcp restart`
3. Verify config: check `.claude/mcp-configs/mcp-servers.json`
4. See setup guides in `setup/` directory
