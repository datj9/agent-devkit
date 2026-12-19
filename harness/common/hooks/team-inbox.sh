#!/usr/bin/env bash
# SessionStart hook: surface the team inbox summary from the cache written by
# the last /inbox run. Never calls Notion (MCP is not available in hooks).
# Fail-silent: always exits 0; on any problem, injects nothing or a one-line nudge.
set -uo pipefail

CACHE_FILE="${DEVKIT_INBOX_CACHE:-$HOME/.claude/.devkit-inbox-cache.json}"
IDENTITY_FILE="${DEVKIT_IDENTITY_FILE:-$HOME/.claude/devkit-identity.json}"
STALE_SECONDS=$((24 * 3600))

emit() {
  # $1 = plain-text context line(s)
  local msg="$1"
  # escape for JSON
  msg="${msg//\\/\\\\}"
  msg="${msg//\"/\\\"}"
  msg="${msg//$'\n'/\\n}"
  printf '{\n  "hookSpecificOutput": {\n    "hookEventName": "SessionStart",\n    "additionalContext": "%s"\n  }\n}\n' "$msg"
}

# The team inbox is an optional integration, off unless
# integrations.team_inbox is enabled in .devkit/config.json.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_lib.sh
. "$SCRIPT_DIR/_lib.sh"
devkit_config enabled team_inbox >/dev/null 2>&1 || exit 0

# No identity configured -> team-context not in use; stay silent.
[ -f "$IDENTITY_FILE" ] || exit 0

if ! command -v jq >/dev/null 2>&1; then
  exit 0
fi

if [ ! -f "$CACHE_FILE" ]; then
  emit "📥 Team inbox not checked yet this install — run /inbox to see requests routed to you."
  exit 0
fi

checked_at=$(jq -r '.checked_at // empty' "$CACHE_FILE" 2>/dev/null || true)
open_count=$(jq -r '.open_count // 0' "$CACHE_FILE" 2>/dev/null || echo 0)
top=$(jq -r '(.top // [])[:3] | map("  - " + .) | join("\n")' "$CACHE_FILE" 2>/dev/null || true)
answered_count=$(jq -r '.answered_count // 0' "$CACHE_FILE" 2>/dev/null || echo 0)
answered_top=$(jq -r '(.answered_top // [])[:3] | map("  - " + .) | join("\n")' "$CACHE_FILE" 2>/dev/null || true)

# Staleness: compare epoch seconds; tolerate parse failures silently.
now=$(date -u +%s)
checked_epoch=""
if [ -n "$checked_at" ]; then
  # BSD date (macOS) then GNU date fallback
  checked_epoch=$(date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$checked_at" +%s 2>/dev/null \
    || date -u -d "$checked_at" +%s 2>/dev/null || true)
fi

if [ -z "$checked_epoch" ] || [ $((now - checked_epoch)) -gt "$STALE_SECONDS" ]; then
  emit "📥 Team inbox last checked >24h ago — run /inbox to refresh team requests."
  exit 0
fi

msg=""
if [ "$open_count" -gt 0 ] 2>/dev/null; then
  msg="📥 Team inbox: $open_count open request(s) for you (as of $checked_at) — run /inbox to triage."
  [ -n "$top" ] && msg="$msg
$top"
fi
if [ "$answered_count" -gt 0 ] 2>/dev/null; then
  [ -n "$msg" ] && msg="$msg
"
  msg="${msg}✅ $answered_count of your request(s) answered — /inbox shows the outcomes."
  [ -n "$answered_top" ] && msg="$msg
$answered_top"
fi
[ -n "$msg" ] && emit "$msg"

exit 0
