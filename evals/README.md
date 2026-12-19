# Evals

Behaviour evals for the harness. Every suite has the same shape: JSON cases, a fixture or a
throwaway install, and a script with a CI-safe tier and a live tier.

| Suite | Question | CI-safe (pytest) | Live (`claude -p`, costs tokens) |
|---|---|---|---|
| [rule-loading](rule-loading/README.md) | When does a `paths:` rule enter context? | `scripts/rule-loading-evals.py validate` | `scripts/rule-loading-evals.py run` |
| [skill-triggers](skill-triggers/README.md) | Does a prompt reach the right skill, not its look-alike? | `scripts/skill-trigger-evals.py validate` / `rank` | `scripts/skill-trigger-evals.py run` |
| [skill-behaviour](skill-behaviour/README.md) | What does a skill add over no skill? | `scripts/skill-behaviour-evals.py validate` | `scripts/skill-behaviour-evals.py run` |

## When to run the live tier

Not on every change — live runs cost tokens and only some changes can move a result.

```bash
scripts/evals-affected.py            # which suites this branch needs, with the commands
scripts/skill-trigger-evals.py score .devkit/evals/skill-triggers/latest.json --markdown
scripts/rule-loading-evals.py  score .devkit/evals/rule-loading/latest.json  --markdown
```

`evals-affected` reads the branch's diff against its merge base: a changed skill
`description:` or trigger case selects that skill; `harness/common/CLAUDE.md` or an eval
script selects the whole suite; a changed rule `paths:` is flagged for a glob check. Paste
the `--markdown` blocks into the PR description — reports belong to the PR, not the repo.
Re-run everything after a Claude Code upgrade.

Live results land in `.devkit/evals/<suite>/` (gitignored); `score FILE` re-grades them offline.
Changes that made an eval worse are recorded in [skill-impact.md](skill-impact.md).
Re-run the live tier after a Claude Code upgrade or when you change a rule's `paths:`, a skill
`description:`, or `harness/common/CLAUDE.md`.
