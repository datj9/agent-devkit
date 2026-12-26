# Skill Authoring

How to write a devkit skill so it's discoverable, composable, and stays under maintenance pressure.

## Anatomy

```
skills/<skill-name>/
├── SKILL.md              # required — the workflow, ≤100 lines
├── EXAMPLES.md           # optional — long-form examples
├── REPORT-FORMAT.md      # optional — output schema (for skills that produce reports)
├── CHECKLIST.md          # optional — itemized checks (for review/audit-style skills)
└── scripts/              # optional — only for *deterministic* steps (file generation, etc.)
```

- Directory name = skill name = filename slug used by the slash command.
- File is **`SKILL.md`** (uppercase, exact name) — the loader matches on it.
- Sibling reference files use **ALL-CAPS conventional names**: `LANGUAGE.md`, `EXAMPLES.md`, `REPORT-FORMAT.md`, `CHECKLIST.md`, `OUT-OF-SCOPE.md`. Lowercase descriptive names are also fine for skill-specific files (`forge-access.md`).

## Frontmatter

```yaml
---
name: skill-name
description: <one sentence what it does>. Use when <comma-separated list of trigger phrases the user might say>.
metadata:
  version: 2.0.0
  author: agent-devkit
  bucket: engineering | productivity | team | product
  status: promoted | beta | deprecated
  source: agent-devkit              # required on every skill shipped from this repo
  upstream: mattpocock/skills@c55ee46  # only on skills ported from Matt's repo (MIT, keep attribution)
---
```

**Top level holds only keys Claude Code reads** (`name`, `description`,
`disable-model-invocation`, `argument-hint`, `allowed-tools`, … — the list in
`tests/test_skills_manifest.py`, from code.claude.com/docs/en/skills.md). Claude Code ignores
any other top-level key, and claude.ai / Agent Skills packaging rejects it, so the devkit's own
keys live under `metadata:` as plain strings. `allowed-tools` pre-approves tools (no permission
prompt) — it does not restrict them; never add it to a skill that writes to an external system (forge, tracker, Notion).

Required fields:
- **name** — must equal the directory name
- **description** — *see "Description format" below*
- **metadata.version** — semver. Bump major when you break the slash command's input/output contract; minor for new behavior; patch for fixes
- **metadata.author** — `agent-devkit` for shared skills; `agent-devkit / <team>` for team-scoped (e.g. AI, DevOps)
- **metadata.bucket** — one of `engineering`, `productivity`, `team`, `product`. Project skills (`harness/projects/*/skills/*`) are not required to carry this.
- **metadata.status** — one of `promoted`, `beta`, `deprecated`. Missing `status` on a project skill means `promoted`.
  - `promoted` — installed by default.
  - `beta` — skipped by `install.sh` unless the `--beta` flag is passed; use for a skill still settling before it ships everywhere.
  - `deprecated` — never installed (`install.sh` prints `skip <name> (deprecated)`); the file stays in the repo, its routing content superseded by another skill. Point the first body line at the replacement, e.g. `Deprecated: run /ask-devkit.`

Optional:
- **disable-model-invocation: true** — set on skills that should ONLY run via slash command and never auto-trigger from a description match. Use this for destructive or high-cost workflows (`/audit`, `/feature`), or any **user-invoked** skill (see below).
- **metadata.source** / **metadata.upstream** — provenance. `source: agent-devkit` (required, common and project skills) marks a skill installed and owned by the devkit, so a future updater may replace it; skills written inside a product repo omit it and are never touched; `upstream: <repo>@<commit>` marks one ported from elsewhere and keeps its license attribution live.

## User-invoked vs model-invoked

Every skill is one or the other — decide before writing the description.

- **User-invoked** (`disable-model-invocation: true`): reachable only by the human typing `/<name>`. The description is a **human-facing one-liner** — no "Use when..." trigger list, since nothing auto-fires it.
- **Model-invoked** (flag omitted): reachable by the model deciding it fits, or by the human typing `/<name>`. The description keeps the full "Use when [phrase], [phrase], [phrase]" shape below so auto-invocation actually fires.

A user-invoked skill can call a model-invoked skill, but never the reverse, and never another user-invoked skill — a step that depends on one is phrased "tell the user to run `/<name>`", never as something the agent does itself.

## Description format

Applies to **model-invoked** skills. The description is what makes a skill discoverable — it must let the model decide "is this skill the right tool for what the user just asked?" without reading the body.

**Shape (mandatory)**:

> *First sentence: what it does, in third person.*
> *Second sentence: "Use when [phrase], [phrase], [phrase]."*

Trigger phrases are literal things the user might say or types of work they might describe. List 3–8.

Max **1024 chars**. Aim for ≤300.

**Good**:

> Runs a security baseline audit (access control, data protection, audit logging, secure development) and scans dependencies for CVEs against the project's package manager. Use when the user says "audit this", "security check", "security baseline", "scan for vulnerabilities", or before merging to a protected branch.

**Bad** (your old description — too short, no triggers):

> Security baseline audit + dependency CVE scan

The model can't infer "the user said 'is this safe to ship'" maps to this skill from the bad version.

## Body

Write the skill body for an agent that lands cold and has to execute. Conventions:

- **Lead with the workflow.** First section is the steps, in order. Numbered if linear, bulleted if branching.
- **Glossary if the skill introduces terms.** Either inline at the top, or a separate `LANGUAGE.md` file the SKILL.md links to.
- **Out-of-scope section if confusion is likely.** "This skill does X, not Y. For Y see /other-skill."
- **Compose by reference.** If your workflow's step 3 is "now do a code review", say *"Run `/review` on the changes."* Don't inline the entire review process — it'll drift from `/review`'s own SKILL.md.
- **No example output blocks longer than ~30 lines in SKILL.md.** Move them to `EXAMPLES.md`.
- **Guardrails for skills whose mistakes ship** (they gate a merge, write code, or touch git
  history): end with `## Common Rationalizations` (a table quoting the excuse an agent uses
  to skip a step, and why it is wrong), `## Red Flags` (observable signs the skill is being
  done wrong), and `## Verification` (exit checks, each needing evidence). Write them from
  this skill's real steps, not generic advice. `tests/test_skill_guardrails.py` lists the
  skills that must have them.

## Length budget

- **SKILL.md ≤ 100 lines.** Past that, split into reference files. The three guardrail
  sections don't count toward it — they only work when they are in context at the moment
  an agent is tempted to cut a corner — but together they stay within 30 lines.
- Each reference file should answer one question. `REPORT-FORMAT.md` answers "what does the output look like". `CHECKLIST.md` answers "what specifically gets checked". Don't dump everything into a single `DETAIL.md`.
- If a skill has more than 5 sibling files, it's two skills pretending to be one — split.

## Composing skills

Skills can and should call other skills mid-flow. Phrase the call as an
explicit instruction to invoke the Skill tool with the named skill, not a bare
`/name` mention left for the model to interpret — naming the tool is what
actually fires it:

```markdown
## Step 3 — Review

Call the Skill tool with "review" on the diff. If it returns CRITICAL or HIGH
issues, fix them before continuing to step 4.
```

Two skills needed in one step is two calls, not one call with both names —
say so explicitly: `Call the Skill tool twice, for "grilling" and
"domain-modeling".`

This convention only holds for a **model-invoked** target. A **user-invoked**
skill can never be reached this way — no other skill can call it, including by
naming it to the Skill tool. Phrase that step instead as an instruction for
the human: "tell the user to run `/wizard`."

Router prose that just names skills for a human to pick from (`ask-devkit`,
this file's own examples) isn't invoking anything, so it keeps `/name`-style
labels rather than "Call the Skill tool with".

This keeps each skill focused and ensures behavior stays in sync. If `/review` evolves, every skill that composes it inherits the change.

Don't compose by copying the other skill's body inline. That's drift waiting to happen.

**Never link into another skill's folder** (`../other-skill/FILE.md`). A
skill only links to its own sibling files (`[EXAMPLES.md](EXAMPLES.md)`); a
dependency on another skill's reference material is expressed by calling the
Skill tool with that skill, not by reading its files directly.

**Rule references use the installed path**, `.claude/rules/<file>.md` — never
a relative path back into this repo's `harness/common/rules/`. `install.sh`
rewrites that path for the Codex/DeepSeek targets, so the relative form breaks
outside Claude Code.

Long, task-specific standards (review process, spec quality, design
principles) live in `harness/common/references/`, not `rules/`, so they load
only when something points at them. Reference them the same way as a rule,
swapping `rules/` for `references/` (e.g. `[references/spec-quality.md](../references/spec-quality.md)`
from an agent). A new one needs a `description:` frontmatter in the same shape
as a skill's: what it covers, then "Read before …". `install.sh` builds every
lookup table (CLAUDE.md, AGENTS.md, GEMINI.md) from it.

## Naming

- **Skill name** = lowercase kebab-case, ≤3 words: `audit`, `git-workflow`, `prd-authoring`. Avoid `do-`, `run-`, `check-` prefixes — the slash itself implies action.
- **Slash command** = same as skill name: `/audit`, `/git-workflow`.
- **Reference files** = ALL-CAPS for conventional ones (`EXAMPLES.md`), lowercase descriptive for skill-specific (`forge-access.md`).

## Terminology

Use [glossary.md](../harness/common/rules/glossary.md) terms exactly. Especially:

- `PR` as the neutral term ("MR" only when quoting GitLab)
- the actual default branch name, not an assumed `main` / `master`
- environment names exactly as listed in `environments` in `.devkit/config.json`
- Ticket prefixes: whatever `ticket_prefixes` in `.devkit/config.json` allows (any `[A-Z][A-Z0-9]+-<n>` when unset)

## Adding a new skill

1. Create `skills/<name>/SKILL.md` with the frontmatter shape above. Start
   `status: beta` if it needs a settling period — `install.sh` skips it by
   default and only ships it to sessions run with `install.sh ... --beta`.
   Flip to `status: promoted` once it's proven out.
2. Add the skill to `harness/common/CLAUDE.md` under "Available Skills", and
   to `ask-devkit/SKILL.md` if it's a new user-reachable flow.
3. Add the skill to `README.md` (the table at top + a usage example section).
4. If the model can invoke it, add `evals/skill-triggers/cases/<name>.json` (≥3 positives, ≥2 negatives owned by its closest look-alike) and run `scripts/skill-trigger-evals.py run --skill <name>`; CI rejects a new routable skill without one. If a later description change makes routing worse, revert it and record the attempt in `evals/skill-impact.md`.
5. Test: open Claude Code and run `/<name>`. Then describe the task in natural language without typing the slash — confirm the skill auto-invokes from your trigger phrases. `beta`/`disable-model-invocation` skills skip the auto-invoke check.
6. Commit: `git commit -m "feat(skills): [PROJ-<id>] add /<name> skill"`.

## When to deprecate a skill

If two skills overlap >50% in body, merge them. If a skill hasn't been invoked in a quarter and has no clear use case, delete it. Stale skills are worse than missing skills — they show up in skill listings and dilute the agent's matching.

## Anti-patterns

- **Slash-command-only skills with no trigger phrases.** Discoverable only by typing `/<name>` exactly. Add triggers.
- **Frontmatter copied from another skill without updating `name`.** The loader will silently misroute.
- **SKILL.md body ≥200 lines.** It's not a skill anymore, it's a tutorial. Split.
- **Inlining another skill's logic instead of `/calling` it.** Drift is guaranteed.
- **Vague descriptions like "Helps with X".** Description is the matching surface — be specific.
- **Skipping the version bump on a behavior change.** Devkit updates rely on version comparisons during install.
