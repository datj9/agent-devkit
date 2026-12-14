#!/usr/bin/env bash
# SessionStart hook: report git worktrees that have no installed harness.
#
# .claude/ is gitignored, so `git worktree add` yields a worktree with no hooks,
# no skills and no statusLine. Nothing inside such a worktree can announce that
# — it has no hooks to run — so this hook does it from whichever checkout DOES
# have the harness, which in practice is the main one.
#
# Config: .claude/devkit-plan.json -> "worktree_check" { enabled }
# Fail-silent: always exit 0. Reports only — never copies anything itself.
set -uo pipefail

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"
PLAN_FILE="$PROJECT_DIR/.claude/devkit-plan.json"

command -v jq >/dev/null 2>&1 || exit 0
git -C "$PROJECT_DIR" rev-parse --git-dir >/dev/null 2>&1 || exit 0

# Test for an explicit `false`, not `.enabled // true` — jq's `//` treats false as
# empty, so the alternative form can never be switched off.
if [ -f "$PLAN_FILE" ]; then
  enabled=$(jq -r '.worktree_check.enabled' "$PLAN_FILE" 2>/dev/null || echo null)
  [ "$enabled" = "false" ] && exit 0
fi

emit() {
  jq -nc --arg msg "$1" \
    '{hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $msg}}'
}

common="$(git -C "$PROJECT_DIR" rev-parse --git-common-dir 2>/dev/null)" || exit 0
case "$common" in
  /*) ;;
  *)  common="$(cd "$PROJECT_DIR" && cd "$common" 2>/dev/null && pwd)" || exit 0 ;;
esac
MAIN_WT="$(dirname "$common")"

BARE=""
COUNT=0
while IFS= read -r line; do
  case "$line" in
    "worktree "*) path="${line#worktree }" ;;
    *) continue ;;
  esac
  [ "$path" = "$MAIN_WT" ] && continue
  # A worktree whose directory is gone is prunable, not harness-less — git still
  # lists it, but there is nothing there to provision.
  [ -d "$path" ] || continue
  [ -d "$path/.claude" ] && continue
  COUNT=$((COUNT + 1))
  BARE="${BARE:+$BARE, }$path"
done < <(git -C "$PROJECT_DIR" worktree list --porcelain 2>/dev/null)

[ "$COUNT" -eq 0 ] && exit 0

emit "⚠️  $COUNT git worktree(s) have no devkit harness — hooks (secret scan, protected-push block, branch/commit validation) and the devkit statusline are inactive there: $BARE. Fix each with: .claude/bin/devkit-worktree.sh sync <path>"
exit 0
