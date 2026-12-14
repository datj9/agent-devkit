# Rule-loading evals

Pins *when* Claude Code puts a rule with `paths:` frontmatter into context. The devkit's
path-scoped rules (`typescript/type-safety.md`, `graphql-workflow.md`, …) only work if this
holds, so re-run these after a Claude Code upgrade.

## How it works

Each rule in `fixture/rules/` asks the agent to end its reply with `CANARY-<RULE-NAME>`. A
token in the reply proves that rule reached the model. `always-on.md` has no `paths:` and is
the control: a run without its token means the model ignored canaries, so it is marked
`invalid` rather than counted as a miss. A run that opens `.claude/` directly is also
`invalid` — reading the rule file leaks the token. A case passes only when no run fails and
at least half its runs are valid; otherwise it is `INCONCLUSIVE`.

`foo-files.md` also asks for a marker line at the top of every `.foo` file it creates, which
shows whether the rule was in context *before* the first write or only after it.

| Path | Purpose |
|---|---|
| `fixture/rules/` | Probe rules, copied to `<tmp>/.claude/rules/` per session (kept out of `.claude/` so this repo's own sessions never load them) |
| `fixture/src/` | Files the prompts read |
| `fixture/claude-md/` | Optional `CLAUDE.md` a case installs via `"claude_md"` |
| `cases/*.json` | Prompts and the expected `loaded` / `not_loaded` rules |

## Running

```bash
scripts/rule-loading-evals.py validate                   # CI-safe: cases + fixture well-formed
scripts/rule-loading-evals.py run --runs 3 --model sonnet  # live: real claude -p sessions, costs tokens
scripts/rule-loading-evals.py run --case create-new-matching
scripts/rule-loading-evals.py score .devkit/evals/rule-loading/latest.json --markdown  # re-grade offline; block for the MR
```

`validate` and the scorer are covered by `tests/test_rule_loading_evals.py`. Results land in
`.devkit/evals/rule-loading/` (gitignored).

## Current behaviour (Claude Code 2.1.289, sonnet, 3 runs each)

| Case | Result |
|---|---|
| Read a matching file | Rule loads |
| Create a new matching file without reading anything | Rule loads **after** the first `Write`; the agent then rewrites the file to comply |
| Same, with the `CLAUDE.md` guidance "read an existing one of the same type first" | Agent reads `existing.foo`, so the rule is in context for the first `Write` |
| Only glob for matching files | Rule does not load |
| Touch an unrelated file | Rule does not load |
| Read a file matching a different rule | Only that rule loads |

Without guidance the first draft of a brand-new file is written without the rule, and
compliance depends on the agent correcting it afterwards. `harness/common/CLAUDE.md`
therefore ships the read-before-create line; `fixture/claude-md/read-before-create.md` is
a verbatim copy (a test keeps them in sync), and `create-new-with-guidance` proves it works.
