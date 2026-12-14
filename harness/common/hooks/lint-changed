#!/usr/bin/env bash
# PreToolUse:Bash — run eslint on the STAGED JS/TS files before `git commit`.
#
# post-write-lint.sh already lints each file Claude writes; this closes the gap
# for files changed outside that path (manual edits, rebases, merges) by gating
# the commit itself. Scope is the staged set only, never the whole repo.
#
# Active when package.json exposes an eslint-based `lint` script. Every other repo is untouched.
#
# Design:
#   - Fail-CLOSED when eslint reports errors: the commit is denied.
#   - Fail-OPEN when npx isn't reachable — that's the devkit's environment
#     problem, not the engineer's mistake (same rationale as pre-push-tests.sh).

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_lib.sh
. "$SCRIPT_DIR/_lib.sh"

HOOK="lint-changed"

PAYLOAD=$(cat)
command -v jq >/dev/null 2>&1 || exit 0
COMMAND=$(printf '%s' "$PAYLOAD" | jq -r '.tool_input.command // ""' 2>/dev/null)
[ -z "$COMMAND" ] && exit 0

# Only act on "git commit"
case "$COMMAND" in
  *"git commit"*) ;;
  *) exit 0 ;;
esac

ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
cd "$ROOT" || exit 0

deny() {
  hook_log "$HOOK" blocked "$1"
  emit_pretooluse_deny "$1"
  exit 0
}

# ── Is this repo in scope? ────────────────────────────────────────
eslint_capable() {
  [ -f "package.json" ] || return 1
  jq -r '.scripts.lint // ""' package.json 2>/dev/null | grep -q 'eslint'
}

if ! eslint_capable; then
  exit 0
fi

# ── Staged JS/TS files only ───────────────────────────────────────
STAGED=$(git diff --cached --name-only --diff-filter=d 2>/dev/null | grep -E '\.(ts|tsx|js|jsx)$')
if [ -z "$STAGED" ]; then
  hook_log "$HOOK" allowed "no staged JS/TS files"
  exit 0
fi

devkit_augment_path

if ! command -v npx >/dev/null 2>&1; then
  hook_log "$HOOK" allowed "npx not on PATH — failing open"
  echo "WARNING: lint-changed can't find 'npx' on PATH. Skipping eslint — the commit will go through.
Launch Claude Code from a terminal where your Node install is on PATH to re-enable it." >&2
  exit 0
fi

FILES=()
while IFS= read -r staged_file; do
  [ -n "$staged_file" ] && FILES+=("$staged_file")
done <<EOF
$STAGED
EOF

echo "Linting ${#FILES[@]} staged file(s) with ESLint..." >&2

TMPOUT=$(mktemp -t devkit-lint-changed.XXXXXX)
npx eslint "${FILES[@]}" --max-warnings 0 > "$TMPOUT" 2>&1
RC=$?
OUTPUT=$(tail -n 40 "$TMPOUT" 2>/dev/null)
rm -f "$TMPOUT"

if [ "$RC" = 0 ]; then
  hook_log "$HOOK" allowed "eslint clean (${#FILES[@]} staged file(s))"
  exit 0
fi

# Exit 127 = npx/eslint not resolvable despite the PATH augmentation. An
# environment failure, not a lint failure — fail open with a warning.
if [ "$RC" = 127 ]; then
  hook_log "$HOOK" allowed "exit 127 from npx — failing open"
  echo "WARNING: lint-changed ran 'npx eslint' but got exit 127 (command not found).
Skipping the lint — the commit will go through.

Last output:
$OUTPUT" >&2
  exit 0
fi

deny "ESLint failed on staged files (exit $RC). Commit blocked.
Last output:
$OUTPUT

Fix the reported problems (or unstage the offending files) and commit again."
