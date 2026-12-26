# Install the harness

`install.sh` writes the agent-devkit harness (rules, hooks, skills, agents, bin, lib, references, review rule packs) into a target repo, one layout per agent target, plus the `.gitignore` entries that keep the harness engineer-local.

## Sub-features

- `install-claude` — default target: `.claude/{rules,hooks,skills,agents,bin,lib,references,statusline}`, `.claude/CLAUDE.md`, `.claude/settings.json`, `.claude/settings.local.json`, `.claude/devkit-plan.json`.
- `install-codex` — `AGENTS.md`, `.agents/skills/`, `.codex/{rules,hooks,agents,bin,lib,references}`, `.codex/hooks.json`, `.codex/devkit-plan.json`.
- `install-deepseek` — `AGENTS.md`, `.agents/{skills,rules,hooks,agents,bin,lib,references}`, `.agents/hooks.json`, `.agents/hooks.cordis.yml`.
- `install-gemini` — `.gemini/GEMINI.md` (every rule concatenated into one instruction file).
- `install-hermes` — `AGENTS.md`, `.hermes/{rules,references,workflows,agents,hooks,bin,lib}`, `.hermes/hooks/{pre-commit.sh,pre-push.sh}`.
- `install-pack` — `--pack <name>` (repeatable) installs `rules/packs/<name>/` and prepends its review rules; `--pack iso27001` adds the always-on compliance rule.
- `install-project-skills` — `--project <name>` (or auto-detected when the target dir basename matches `harness/projects/<name>/`) layers project skills over the common set; claude, codex and deepseek only.
- `dry-run` — `--dry-run` prints the plan and writes nothing.
- `reinstall` — re-running the same command is idempotent.

## How to get to it (user POV)

- `./install.sh <language...> [path] [--target claude|codex|deepseek|gemini|hermes] [--pack <name>]... [--project <name>] [--dry-run] [--beta]`
- `--help` prints the same flag reference. Languages: `typescript`, `python` (repeat for polyglot).

## Driving it with bash

Preconditions: `cd "$DEVKIT"`; `mkdir -p "$ROOT/proj" "$ROOT/codex" "$ROOT/dsh" "$ROOT/gem" "$ROOT/hermes" "$ROOT/dry"`; `for d in proj codex dsh gem hermes dry; do git -C "$ROOT/$d" init -q; done`.

- **Install claude target**: `bash install.sh typescript python "$ROOT/proj"` → exit 0; `test -f "$ROOT/proj/.claude/CLAUDE.md"`; `test -d "$ROOT/proj/.claude/skills/review"`; `test -d "$ROOT/proj/.claude/lib/forge"`; `jq -e '.rules[-1].path == "**/*"' "$ROOT/proj/.opencodereview/rule.json"` → true; `grep -qxF '.claude/' "$ROOT/proj/.gitignore"` and `grep -qxF '.devkit/' "$ROOT/proj/.gitignore"`.
- **Install codex target**: `bash install.sh typescript "$ROOT/codex" --target codex` → exit 0; `test -f "$ROOT/codex/AGENTS.md"`; `test -d "$ROOT/codex/.agents/skills"`; `test -f "$ROOT/codex/.codex/hooks.json"`.
- **Install deepseek target**: `bash install.sh typescript "$ROOT/dsh" --target deepseek` → `test -f "$ROOT/dsh/.agents/hooks.json"`; `test -f "$ROOT/dsh/.agents/hooks.cordis.yml"`; `test -f "$ROOT/dsh/AGENTS.md"`.
- **Install gemini target**: `bash install.sh typescript "$ROOT/gem" --target gemini` → `test -f "$ROOT/gem/.gemini/GEMINI.md"`; `grep -q 'Security' "$ROOT/gem/.gemini/GEMINI.md"`.
- **Install hermes target**: `bash install.sh typescript "$ROOT/hermes" --target hermes` → `test -x "$ROOT/hermes/.hermes/hooks/pre-push.sh"`; `grep -q 'devkit_config.py' "$ROOT/hermes/.hermes/hooks/pre-push.sh"`; `test -f "$ROOT/hermes/AGENTS.md"`.
- **Dry run writes nothing**: `bash install.sh typescript "$ROOT/dry" --dry-run` → exit 0; `git -C "$ROOT/dry" status --porcelain` → empty; `ls -A "$ROOT/dry"` → only `.git`.
- **Pack flag**: `mkdir -p "$ROOT/packed" && git -C "$ROOT/packed" init -q && bash install.sh typescript "$ROOT/packed" --pack iso27001` → `test -f "$ROOT/packed/.claude/rules/packs/iso27001/iso27001.md"`; `grep -q 'ISO 27001 compliance pack' "$ROOT/packed/.claude/CLAUDE.md"`.
- **Project skills auto-detect**: `mkdir -p "$ROOT/agent-devkit" && git -C "$ROOT/agent-devkit" init -q && bash install.sh typescript "$ROOT/agent-devkit"` → stdout contains `Auto-detected project skills: agent-devkit`; `test -f "$ROOT/agent-devkit/.claude/skills/verify-devkit/SKILL.md"`.
- **Reinstall idempotent**: re-run the exact claude command → exit 0; `ls "$ROOT/proj/.claude/skills"` count unchanged; `.claude/CLAUDE.md` still present.

## Gotchas

- `jq` missing: the review rule pack falls back to common-only with a WARNING (and hooks fail open). Install jq before verifying.
- `ocr` missing only prints a NOTE — install still exits 0.
- A positional word that is neither a supported language nor an existing directory aborts the install.
- `--pack` is not installed by default; an unknown pack name aborts the install and lists available packs.
- `--project` is ignored by the gemini and hermes targets (no project skills installed there).
- The claude target also installs a git `post-checkout` hook into the target's `.git/hooks/` — skip it when `.git/hooks` is owned by husky.
- `install.sh` resolves the devkit root from its own path, so run it from `$DEVKIT` (never a copy).
- If the target already has a committed `.claude/`, install prints an untrack hint but does not untrack it.
