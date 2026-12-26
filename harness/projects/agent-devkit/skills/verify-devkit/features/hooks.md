# Guardrail hooks

The installed PreToolUse hooks reject destructive shell commands, pushes to protected branches, force-pushes and writes to credential files, and log each block to `.claude/.devkit/hook-log.jsonl`.

## Sub-features

- `block-dangerous-bash` — blocks `sudo`, `curl|sh`, `git reset --hard`, `git clean -f`, `rm -rf` outside the allowlist (`/tmp`, `node_modules`, caches, `build`/`dist`, `.devkit`), and `git branch -D <protected>`.
- `block-protected-push` — blocks `git push` to a protected branch (default `main master`, overridden by `protected_branches` in `.devkit/config.json`) and any `--force` / `-f` push.
- `block-credential-writes` — blocks writes to `.env*`, `secrets.yml`, `credentials.json`, `*.pem`/`*.key`, `~/.ssh`, `~/.aws`, `~/.kube/config`; allows `.env.example` and test fixtures.
- `validate-branch-name` — rejects branch names that do not carry a ticket from `ticket_prefixes` (default any `[A-Z][A-Z0-9]+-<n>`).
- `validate-commit-msg` — rejects commit messages that are not `<type>(scope?): [<ticket>] <subject>`.
- `pre-commit-security` — blocks commits containing hardcoded secrets.
- `hook-log` — every decision appends one JSON line to `.claude/.devkit/hook-log.jsonl` (capped at 500).

## How to get to it (user POV)

- Installed automatically for the claude (`.claude/settings.json`), codex (`.codex/hooks.json`) and deepseek (`.agents/hooks.json`) targets; gemini has rules only and hermes uses manual `.hermes/hooks/*.sh` gates.
- Manual probe: `echo '<tool payload JSON>' | bash .claude/hooks/<hook>.sh`.

## Driving it with bash

Preconditions: `$ROOT/proj` installed (see [install.md](./install.md)); `cd "$ROOT/proj"`; `export CLAUDE_PROJECT_DIR="$ROOT/proj"`. Payload shape is `.tool_input.command` for Bash hooks and `.tool_input.file_path` for Write/Edit hooks.

- **Allow a safe command**: `printf '%s' '{"tool_input":{"command":"git status"}}' | bash .claude/hooks/block-dangerous-bash.sh; echo "exit=$?"` → no stdout, `exit=0`.
- **Block sudo**: `printf '%s' '{"tool_input":{"command":"sudo ls /root"}}' | bash .claude/hooks/block-dangerous-bash.sh | jq -r '.hookSpecificOutput.permissionDecision'` → `deny`.
- **Block rm -rf outside the allowlist**: `printf '%s' '{"tool_input":{"command":"rm -rf /Users/me/work"}}' | bash .claude/hooks/block-dangerous-bash.sh | jq -r '.hookSpecificOutput.permissionDecision'` → `deny`; with `"rm -rf /tmp/devkit-verify-scratch"` → no stdout (allow).
- **Block protected push**: `printf '%s' '{"tool_input":{"command":"git push origin main"}}' | bash .claude/hooks/block-protected-push.sh | jq -r '.hookSpecificOutput.permissionDecision'` → `deny`; `git push origin feat/PROJ-1` → no stdout; `git push --force origin feat/PROJ-1` → `deny`.
- **Config override**: `mkdir -p .devkit && printf '%s' '{"protected_branches":["trunk"]}' > .devkit/config.json`; then `git push origin trunk` → `deny`, `git push origin main` → no stdout; `rm .devkit/config.json` after.
- **Block credential write**: `printf '%s' '{"tool_input":{"file_path":".env"}}' | bash .claude/hooks/block-credential-writes.sh | jq -r '.hookSpecificOutput.permissionDecision'` → `deny`; `.env.example` → no stdout.
- **Hook log**: `tail -1 .claude/.devkit/hook-log.jsonl | jq -r '.hook + " " + .verdict'` → `block-dangerous-bash blocked` (or the last hook you triggered).

## Gotchas

- `jq` missing → every hook exits 0 silently (fail-open); the doctor step must pass first.
- Hooks look for `.devkit/config.json` via `CLAUDE_PROJECT_DIR` (default `$PWD`); running from the wrong directory silently falls back to `main master`.
- Keep probe directories under `/tmp` — macOS `$TMPDIR` (`/var/folders/...`) is **not** on the `rm -rf` allowlist and will be denied.
- A block is JSON on stdout with `permissionDecision: "deny"` and exit code 0; do not assert exit code 1.
- `DEVKIT_PR_SPAM_SKIP=1` disables the PR comment guard; `DEVKIT_PREPUSH_SKIP=1` skips pre-push tests — unset them for verification.
- The hook log path is relative to `CLAUDE_PROJECT_DIR` (`<project>/.claude/.devkit/hook-log.jsonl`), not the cwd.
