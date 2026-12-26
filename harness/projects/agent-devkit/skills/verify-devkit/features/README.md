# agent-devkit verification map

This directory is the maintained source for verifying the user-facing behavior of agent-devkit.
Read the index before driving, then use the matching feature file as the recipe.

## Baseline preconditions

- Work from the agent-devkit repo root (`git rev-parse --show-toplevel`); store it as `DEVKIT="$PWD"` before `cd`-ing anywhere.
- `ROOT="/tmp/devkit-verify-$RUN_ID"` is the disposable workspace. Never point `install.sh` at a real repo during verification — it writes `.claude/`, `.devkit/`, `.opencodereview/` and edits `.gitignore`.
- Every target starts as its own `git init -q` directory: `$ROOT/proj` (Claude), `$ROOT/codex`, `$ROOT/dsh`, `$ROOT/gem`, `$ROOT/hermes`, `$ROOT/agent-devkit` (project-skill auto-detect).
- `jq` must be installed (hook payload parsing + rule-pack merge depend on it); `python3` ≥ 3.9; `ocr` is optional.
- Evidence goes to `$DEVKIT/.devkit/verify/$RUN_ID/` (gitignored) and must survive cleanup.
- For config probes export `DEVKIT_GLOBAL_CONFIG=/nonexistent` so `~/.config/agent-devkit/config.json` cannot bleed in.
- Never drive a target directory this run did not create.

## Driving conventions

- Treat every command as literal.
- Run `install.sh` from `$DEVKIT`; for hooks either `cd "$ROOT/proj"` or export `CLAUDE_PROJECT_DIR="$ROOT/proj"` — the hooks resolve `_lib.sh` and `.devkit/config.json` from `CLAUDE_PROJECT_DIR` (default `$PWD`).
- A hook probe is one JSON object on stdin; a block prints a JSON decision on stdout (`hookSpecificOutput.permissionDecision: "deny"`) and exits 0; an allow prints nothing. Assert the decision field with `jq`, not the exit code.
- Restore any `.devkit/config.json` you write for a config-driven probe before running the next step.

## Proof and skip reporting

- Capture the user action and the resulting state (installed tree, `permissionDecision`, hook-log entry, `jq` output), not only the final summary line.
- Record the feature ID and entry point used with every artifact.
- Report an unreachable path with the attempted command and the unmet precondition.
- Do not report a skipped entry point as verified through a different path.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior.
It then uses exactly four H2 sections in this order.

1. `Sub-features` lists short IDs with one line for each behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with bash` starts with `Preconditions:` and uses labeled bullets that pair each user action with an exact command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

Keep implementation details out of the map. Name only user paths, stable handles, required state, commands, and observable proof.

## Features

- [Install the harness](./install.md) covers every install target, `--pack`, `--project`, `--dry-run`, and reinstall.
- [Guardrail hooks](./hooks.md) covers the PreToolUse guards: dangerous bash, protected push, credential writes, and config-driven overrides.
- [Config loader and forge detection](./config.md) covers `.devkit/config.json` merge, defaults, CLI readback, and remote auto-detection.
- [Review rule packs](./packs.md) covers the merged `.opencodereview/rule.json`, the security rule pack, stack packs, and the iso27001 compliance pack.
