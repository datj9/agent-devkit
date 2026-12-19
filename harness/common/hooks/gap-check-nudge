#!/usr/bin/env bash
# SessionStart hook: nudge /gap-check when the codebase has drifted since the
# last PRD-vs-implementation audit. Triggers on EITHER:
#   - interval: >= interval_days since last check (default 3)
#   - churn:    >= commit_threshold commits OR >= churn_threshold changed lines
#               since the last-checked sha
# Config: .claude/devkit-plan.json -> "gap_check" {interval_days, commit_threshold,
# churn_threshold, enabled}. State: .devkit/gap-check.json written by /gap-check.
# Fail-silent: always exit 0. Only nudges — never runs the audit itself.
set -uo pipefail

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"
STATE_FILE="$PROJECT_DIR/.devkit/gap-check.json"
PLAN_FILE="$PROJECT_DIR/.claude/devkit-plan.json"

command -v jq >/dev/null 2>&1 || exit 0
git -C "$PROJECT_DIR" rev-parse --git-dir >/dev/null 2>&1 || exit 0

# Config (defaults: every 3 days, 30 commits, 2000 changed lines)
enabled="true"; interval_days=3; commit_threshold=30; churn_threshold=2000
if [ -f "$PLAN_FILE" ]; then
  enabled=$(jq -r '.gap_check.enabled // true' "$PLAN_FILE" 2>/dev/null || echo true)
  interval_days=$(jq -r '.gap_check.interval_days // 3' "$PLAN_FILE" 2>/dev/null || echo 3)
  commit_threshold=$(jq -r '.gap_check.commit_threshold // 30' "$PLAN_FILE" 2>/dev/null || echo 30)
  churn_threshold=$(jq -r '.gap_check.churn_threshold // 2000' "$PLAN_FILE" 2>/dev/null || echo 2000)
fi
[ "$enabled" = "true" ] || exit 0

emit() {
  local msg="$1"
  msg="${msg//\\/\\\\}"; msg="${msg//\"/\\\"}"; msg="${msg//$'\n'/\\n}"
  printf '{\n  "hookSpecificOutput": {\n    "hookEventName": "SessionStart",\n    "additionalContext": "%s"\n  }\n}\n' "$msg"
}

# No state -> never audited. Nudge only if a baseline question even applies
# (repo has an Epic trail: .devkit/issues.md or dispatch/grill artifacts).
if [ ! -f "$STATE_FILE" ]; then
  if [ -f "$PROJECT_DIR/.devkit/issues.md" ] || [ -f "$PROJECT_DIR/.devkit/grill-result.md" ]; then
    emit "🔍 No PRD↔implementation gap check recorded for this repo — run /gap-check <epic-id> to baseline."
  fi
  exit 0
fi

last_check=$(jq -r '.last_check // empty' "$STATE_FILE" 2>/dev/null || true)
last_sha=$(jq -r '.last_sha // empty' "$STATE_FILE" 2>/dev/null || true)
epics=$(jq -r '(.epics // []) | join(", ")' "$STATE_FILE" 2>/dev/null || true)

# Interval trigger
days_since=""
if [ -n "$last_check" ]; then
  now=$(date -u +%s)
  then_epoch=$(date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$last_check" +%s 2>/dev/null \
    || date -u -d "$last_check" +%s 2>/dev/null || true)
  if [ -n "$then_epoch" ]; then
    days_since=$(( (now - then_epoch) / 86400 ))
  fi
fi

# Churn trigger (only if last_sha still exists in history)
commits=0; churn=0
if [ -n "$last_sha" ] && git -C "$PROJECT_DIR" cat-file -e "$last_sha" 2>/dev/null; then
  commits=$(git -C "$PROJECT_DIR" rev-list --count "$last_sha..HEAD" 2>/dev/null || echo 0)
  churn=$(git -C "$PROJECT_DIR" diff --shortstat "$last_sha..HEAD" 2>/dev/null \
    | grep -oE '[0-9]+ insertion|[0-9]+ deletion' | grep -oE '[0-9]+' \
    | awk '{s+=$1} END {print s+0}')
fi

reason=""
if [ -n "$days_since" ] && [ "$days_since" -ge "$interval_days" ]; then
  reason="${days_since}d since last check (interval: ${interval_days}d)"
elif [ "$commits" -ge "$commit_threshold" ] 2>/dev/null; then
  reason="$commits commits since last check (threshold: $commit_threshold)"
elif [ "$churn" -ge "$churn_threshold" ] 2>/dev/null; then
  reason="$churn changed lines since last check (threshold: $churn_threshold)"
fi

if [ -n "$reason" ]; then
  msg="🔍 PRD↔implementation drift check due — $reason."
  [ -n "$epics" ] && msg="$msg Last audited: $epics."
  msg="$msg Run /gap-check."
  emit "$msg"
fi

exit 0
