#!/bin/bash
# PreToolUse:Bash hook — require assignee + reviewer at MR creation.
#
# Every MR must carry ownership from the moment it exists:
#   - assignee = the MR author (the owner who clicks Merge)
#   - at least 1 reviewer at creation (2 assigned before merge)
#
# Detects two creation patterns:
#   1. glab mr create / glab mr new           → require --assignee/-a and --reviewer
#   2. curl POST .../merge_requests API call  → require assignee_id(s) and reviewer_ids
#
# Exit codes:
#   0 — allow, or deny emitted via emit_pretooluse_deny JSON on stdout

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_lib.sh
. "$SCRIPT_DIR/_lib.sh"
HOOK="validate-mr-create"

PAYLOAD=$(cat)

# Parse command without requiring jq — fall through silently if unavailable
if command -v jq >/dev/null 2>&1; then
  COMMAND=$(printf '%s' "$PAYLOAD" | jq -r '.tool_input.command // ""' 2>/dev/null)
else
  exit 0
fi

[ -z "$COMMAND" ] && exit 0

MISSING=""

case "$COMMAND" in
  *"glab mr create"*|*"glab mr new"*)
    # --help / dry runs are not MR creation
    printf '%s' "$COMMAND" | grep -qE -- '--help|--web' && exit 0
    printf '%s' "$COMMAND" | grep -qE -- '--assignee|(^|[[:space:]])-a([[:space:]=]|$)' \
      || MISSING="assignee"
    printf '%s' "$COMMAND" | grep -qE -- '--reviewer' \
      || MISSING="${MISSING:+$MISSING and }reviewer"
    ;;
  *merge_requests*)
    # API fallback path — only inspect MR creation (POST to the collection endpoint)
    printf '%s' "$COMMAND" | grep -qiE 'curl|wget|http' || exit 0
    printf '%s' "$COMMAND" | grep -qE -- '-X[[:space:]]*POST|--request[[:space:]]+POST' || exit 0
    # POSTs to sub-resources (notes, discussions, approvals) are not MR creation
    printf '%s' "$COMMAND" | grep -qE 'merge_requests/[0-9]' && exit 0
    printf '%s' "$COMMAND" | grep -qE 'assignee_ids?' || MISSING="assignee"
    printf '%s' "$COMMAND" | grep -qE 'reviewer_ids' \
      || MISSING="${MISSING:+$MISSING and }reviewer"
    ;;
  *) exit 0 ;;
esac

if [ -n "$MISSING" ]; then
  REASON="MR creation requires an assignee and at least one reviewer — missing: $MISSING.
Command: $COMMAND

MRs carry ownership from the moment they exist:
  - assignee = the MR author (the owner who clicks Merge)
  - reviewers = at least 1 at creation, 2 assigned before merge

Fix with glab:  add  --assignee @me --reviewer <username1>,<username2>
Fix with API:   add  \"assignee_ids\": [<id>], \"reviewer_ids\": [<id>, ...]  to the JSON body
                (resolve ids via GET /users?username=<name>)

Unsure who should review? Check the team roster via /team, or ask the engineer.
See: .claude/rules/git-workflow.md"
  hook_log "$HOOK" blocked "missing $MISSING"
  emit_pretooluse_deny "$REASON"
  exit 0
fi

hook_log "$HOOK" allowed ""
exit 0
