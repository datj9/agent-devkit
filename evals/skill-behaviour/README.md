# Skill behaviour evals

Trigger evals show a prompt reaches the right skill. These show what the skill **adds**: the
same fixture is reviewed twice, once with the skill and once without it, and both replies are
graded against the same assertions. An assertion the baseline already meets is not the skill's
doing; the gap between the two columns is.

They also catch what trigger evals cannot: an edit to a skill's *body* (trigger evals only read
`description:`). `scripts/evals-affected.py` selects a skill here whenever its `SKILL.md` changes.

## Layout

| Path | Purpose |
|---|---|
| `cases/<id>.json` | `id`, `skill`, fixture name, the two prompts, assertions — a skill can have several |
| `fixtures/<name>/base/` | Committed together with the installed harness |
| `fixtures/<name>/change/` | Copied on top, uncommitted — the diff under test |

Variants:
- `with_skill` — harness installed, the skill's own prompt (e.g. `/review`).
- `baseline` — same harness, the skill's folder deleted, the same request in plain words. This is
  what an engineer gets without the skill: the model's own judgement or a built-in skill.

Assertion types match the project-rule evals: `contains`, `contains_any`, `not_contains`, `regex`.
An assertion holds when it passes in most valid `with_skill` runs. Mark the ones that test what
**only the skill** adds with `"discriminates": true` (shown as ↑): those must also beat the
`baseline` column **as a pass rate** (2/3 does not beat 1/1), so PASS means the skill added
something, not just that the harness did. `validate` rejects a case with no such assertion.
Graders should match a finding or a labelled line, not prose — `high` in "high quality" is not a
severity, `PASS` in "tests PASS" is not a verdict. The severity grader accepts an uppercase label,
a heading, bold, a table cell, or the taxonomy literal in code (`` `critical` ``).

Two evidence rows sit under the assertions. A slash command expands inline, so there is no Skill
tool call to count:
- *skill listed at start* — the case's skill appears in the session's `init` skill list (no
  built-in of the same name shadowed it).
- *skill's own steps ran* — a tool call mentions one of the case's `skill_markers`, steps only
  the skill has (for `/review`: reading `_shared/review-scope.md`, running `devkit-state.sh`).

## Running

```bash
scripts/skill-behaviour-evals.py validate                         # CI-safe
scripts/skill-behaviour-evals.py run --skill review --runs 3      # live: every case for /review
scripts/skill-behaviour-evals.py run --case review-scope         # live: one case
scripts/skill-behaviour-evals.py score .devkit/evals/skill-behaviour/latest.json --markdown
```

Keep this to skills where a wrong output ships (gates, code writers). Fixture secrets must be
obviously fake (`eval-fixture-key-…`) so CI secret scanners don't flag the repo.

## Current results — `/review` (Claude Code 2.1.289, sonnet, 3 runs per column)

**`review-single-file`** — one modified file with a hardcoded key, an `any`, an empty `catch`:

| Assertion | No devkit | Devkit, no skill | With skill |
|---|---|---|---|
| `fallback-scope-line` ↑, `offers-ocr-install` ↑ | 0/3 | 0/3 | **3/3** |
| `coverage-line`, `verdict`, `severity-taxonomy`, `security-category` | 0/3 | 3/3 | 3/3 |
| `file-line`, `flags-secret`, `secret-not-echoed` | 3/3 | 2–3/3 | 3/3 |

**`review-scope`** — a modified file plus an *untracked* new file with SQL injection, no `ocr`:

| Assertion | No devkit | Devkit, no skill | With skill |
|---|---|---|---|
| `fallback-scope-line` ↑ (`Scope: fallback …`) | 0/3 | 0/3 | **3/3** |
| `offers-ocr-install` ↑ | 0/3 | 0/3 | **3/3** |
| `coverage-counts-both-files`, `verdict` | 0/3 | 3/3 | 3/3 |
| `finds-sql-injection` | 3/3 | 2/3 | 3/3 |
| `reviews-untracked-file` | 3/3 | 3/3 | 3/3 |
| _skill listed at start_ / _skill's own steps ran_ | 0/3 | 0/3 | **3/3** |

Per run: about 20s / $0.09 with no devkit, 30–37s / $0.21–0.29 with it.

What this says:
- **The devkit** brings the review standard's format (coverage, verdict, taxonomy, security category):
  CLAUDE.md's quality gate points the agent at `references/code-review-standard.md` even with
  `/review` deleted.
- **The `/review` skill** adds what only `_shared/review-scope.md` says — the exact fallback scope
  line and the `ocr` install offer. Without the skill the agent notices `ocr` is missing but
  improvises the wording and never offers the fix.
- Not a discriminator: every variant reviewed the untracked file. Claude checks `git status`
  on its own, so `git diff` missing new files is not a real risk here.
- Small samples swing: a 2-run pilot showed `secret-not-echoed` at 0/2 without the skill, 3/3 at
  three runs. Don't claim a lift from fewer than 3 runs.
- Graders must tolerate markdown: `**Coverage:** 2/2` is the same line as `Coverage: 2/2`.
