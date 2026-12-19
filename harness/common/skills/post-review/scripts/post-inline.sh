#!/usr/bin/env bash
#
# Post ONE inline comment to a pull request (MR on GitLab), anchored to a code
# line. GitHub, GitLab and Bitbucket Cloud - the forge comes from the PR URL.
#
# Thin wrapper over the devkit forge adapter (lib/forge/ops.py), which owns the
# duplicate safety:
#   - lists existing threads first (auth preflight) and skips an identical one
#   - resolves the anchor from the PR diff and REFUSES a line not in the diff,
#     before anything is written (posting then deleting does not unsend)
#   - never re-posts blindly: a failed write is followed by a re-read
#   - removes its own comment when the forge drops the anchor
#
# Usage:
#   post-inline.sh PR_URL FILE_PATH NEW_LINE BODY
#
# Exit codes: 0 anchored OK (or already posted) - 1 posted but NOT anchored - 2 hard failure.

set -euo pipefail

if [[ $# -ne 4 ]]; then
  echo "usage: post-inline.sh PR_URL FILE_PATH NEW_LINE BODY" >&2
  exit 2
fi

here="$(cd "$(dirname "$0")" && pwd)"
harness="$(cd "$here/../../.." && pwd)"
for lib in "${AGENT_DEVKIT_LIB:-}" "$harness/lib" "$harness/../.codex/lib" "$harness/../.claude/lib"; do
  if [[ -n "$lib" && -f "$lib/forge/cli.py" ]]; then
    exec python3 "$lib/forge/cli.py" post-inline "$@"
  fi
done
echo "FAIL  devkit forge adapter not found (<harness>/lib/forge); reinstall agent-devkit or set AGENT_DEVKIT_LIB" >&2
exit 2
