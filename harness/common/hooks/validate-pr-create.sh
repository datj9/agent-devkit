#!/bin/bash
# PreToolUse:Bash hook - require ownership at pull request creation
# (merge request on GitLab).
#
# Every PR must carry ownership from the moment it exists:
#   - assignee = the PR author (the owner who clicks Merge)
#   - at least 1 reviewer at creation (2 assigned before merge)
#
# Detected creation patterns:
#   1. gh pr create                          -> require --assignee/-a and --reviewer/-r
#   2. glab mr create / glab mr new          -> require --assignee/-a and --reviewer
#   3. curl POST .../merge_requests (GitLab) -> require assignee_id(s) and reviewer_ids
#   4. curl POST .../pullrequests (Bitbucket Cloud) -> require "reviewers"
#      (Bitbucket has no assignee: the author owns the PR)
#
# Exit codes:
#   0 - allow, or deny emitted via emit_pretooluse_deny JSON on stdout

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_lib.sh
. "$SCRIPT_DIR/_lib.sh"
HOOK="validate-pr-create"

PAYLOAD=$(cat)

# Parse command without requiring jq - fall through silently if unavailable
if command -v jq >/dev/null 2>&1; then
  COMMAND=$(printf '%s' "$PAYLOAD" | jq -r '.tool_input.command // ""' 2>/dev/null)
else
  exit 0
fi

[ -z "$COMMAND" ] && exit 0

MISSING=""
FORGE=""

has() { printf '%s' "$COMMAND" | grep -qE -- "$1"; }
is_post() { has '-X[[:space:]]*POST|--request[[:space:]]+POST'; }

case "$COMMAND" in
  *"gh pr create"*)
    FORGE="github"
    # --help / --web hand off to a human-driven flow
    has '--help|--web' && exit 0
    has '--assignee|(^|[[:space:]])-a([[:space:]=]|$)' || MISSING="assignee"
    has '--reviewer|(^|[[:space:]])-r([[:space:]=]|$)' || MISSING="${MISSING:+$MISSING and }reviewer"
    ;;
  *"glab mr create"*|*"glab mr new"*)
    FORGE="gitlab"
    has '--help|--web' && exit 0
    has '--assignee|(^|[[:space:]])-a([[:space:]=]|$)' || MISSING="assignee"
    has '--reviewer' || MISSING="${MISSING:+$MISSING and }reviewer"
    ;;
  *merge_requests*)
    # GitLab API path - only MR creation (POST to the collection endpoint)
    has 'curl|wget|http' || exit 0
    is_post || exit 0
    # POSTs to sub-resources (notes, discussions, approvals) are not creation
    has 'merge_requests/[0-9]' && exit 0
    FORGE="gitlab"
    has 'assignee_ids?' || MISSING="assignee"
    has 'reviewer_ids' || MISSING="${MISSING:+$MISSING and }reviewer"
    ;;
  *pullrequests*)
    # Bitbucket Cloud REST - only PR creation (POST to the collection endpoint)
    has 'curl|wget|http' || exit 0
    is_post || exit 0
    has 'pullrequests/[0-9]' && exit 0
    FORGE="bitbucket"
    has '"?reviewers"?' || MISSING="reviewer"
    ;;
  *) exit 0 ;;
esac

if [ -n "$MISSING" ]; then
  case "$FORGE" in
    github) FIX="Fix with gh:    add  --assignee @me --reviewer <user1>,<user2>" ;;
    gitlab) FIX="Fix with glab:  add  --assignee @me --reviewer <user1>,<user2>
Fix with API:   add  \"assignee_ids\": [<id>], \"reviewer_ids\": [<id>, ...]  to the JSON body" ;;
    *) FIX="Fix with API:   add  \"reviewers\": [{\"uuid\": \"{<uuid>}\"}, ...]  to the JSON body" ;;
  esac
  REASON="PR creation requires an assignee and at least one reviewer - missing: $MISSING.
Command: $COMMAND

PRs (MRs on GitLab) carry ownership from the moment they exist:
  - assignee = the PR author (the owner who clicks Merge)
  - reviewers = at least 1 at creation, 2 assigned before merge

$FIX

Unsure who should review? Check CODEOWNERS or recent authors, or ask the engineer.
See: .claude/rules/git-workflow.md"
  hook_log "$HOOK" blocked "missing $MISSING ($FORGE)"
  emit_pretooluse_deny "$REASON"
  exit 0
fi

hook_log "$HOOK" allowed "$FORGE"
exit 0
