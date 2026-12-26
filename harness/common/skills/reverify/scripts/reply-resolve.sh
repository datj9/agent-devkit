#!/usr/bin/env bash
#
# Reply to ONE pull request comment thread (MR discussion on GitLab) and
# optionally resolve or reopen it. GitHub, GitLab and Bitbucket Cloud - the
# forge comes from the PR URL.
#
# Thin wrapper over the devkit forge adapter (lib/forge/ops.py), which owns the
# write-once rules:
#   - reads the thread first (auth preflight) and skips an identical reply
#   - a failed write is followed by a re-read, never by a blind retry
#   - the resolve flag is read before it is asserted and asserted at most once
#     per run: every flag write can leave an undeletable activity entry
#
# Usage:
#   reply-resolve.sh PR_URL THREAD_ID BODY MODE
#
#   THREAD_ID  GitLab discussion id, GitHub review thread node id (PRRT_...),
#              or Bitbucket root comment id - as printed by `devkit-forge threads`
#   MODE       resolve | reopen | keep
#
# Exit codes: 0 OK - 1 replied but not confirmed / not resolved - 2 hard failure.

set -euo pipefail

if [[ $# -ne 4 ]]; then
  echo "usage: reply-resolve.sh PR_URL THREAD_ID BODY MODE" >&2
  exit 2
fi

case "$4" in
  resolve|reopen|keep) ;;
  *) echo "MODE must be 'resolve', 'reopen' or 'keep', got: $4" >&2; exit 2 ;;
esac

here="$(cd "$(dirname "$0")" && pwd)"
harness="$(cd "$here/../../.." && pwd)"
for lib in "${AGENT_DEVKIT_LIB:-}" "$harness/lib" "$harness/../.codex/lib" "$harness/../.claude/lib"; do
  if [[ -n "$lib" && -f "$lib/forge/cli.py" ]]; then
    exec python3 "$lib/forge/cli.py" reply "$@"
  fi
done
echo "FAIL  devkit forge adapter not found (<harness>/lib/forge); reinstall agent-devkit or set AGENT_DEVKIT_LIB" >&2
exit 2
