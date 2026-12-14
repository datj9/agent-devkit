#!/usr/bin/env bash
#
# Reply to ONE GitLab MR discussion thread and optionally resolve it.
#
# Posts the reply as JSON via `glab api --input` (the explicit Content-Type
# header is required or GitLab returns HTTP 415), then — in resolve mode —
# flips the thread to resolved and verifies by re-reading the discussion.
#
# WRITE-ONCE. A reply is not idempotent, so this script never re-POSTs blindly:
# it reads the thread first (which doubles as an auth preflight), skips the POST
# when an identical reply is already there, and after a POST that reports
# failure it re-reads the thread and only retries if the reply is genuinely
# absent. Trusting a JSON parse of the response instead of the exit code is what
# produced triplicate replies before — glab writes progress chatter to stderr,
# so a response captured with 2>&1 fails to parse even though the POST landed.
#
# WRITE-ONCE APPLIES TO THE RESOLVE FLAG TOO, for a different reason. `PUT
# ?resolved=true` converges the resource, so repeating it is harmless to STATE —
# but every call fires the observers on that transition, and GitLab writes a
# "resolved all threads" system note to the MR activity feed that nobody can
# delete. State-idempotent is not side-effect-idempotent. So the flag is read
# before it is asserted, and asserted at most once per run: a failed verify read
# re-reads, it never re-PUTs.
#
# Usage:
#   reply-resolve.sh PROJECT_PATH MR_IID DISCUSSION_ID BODY MODE
#
#   PROJECT_PATH   URL-encoded project path, e.g. acme%2Fapp
#   MR_IID         merge request iid, e.g. 5352
#   DISCUSSION_ID  id of the discussion thread to reply to
#   BODY           markdown reply body
#   MODE           resolve | reopen | keep
#                    resolve — assert resolved   (skipped when already resolved)
#                    reopen  — assert unresolved (skipped when already open)
#                    keep    — reply only, never touch the flag
#
# Env:
#   GITLAB_HOST    optional; passed as `glab --hostname`. Without it glab reads
#                  the host from the cwd's git remote, so running from outside
#                  the repo fails with "Unauthenticated."
#
# Exit codes: 0 OK · 1 replied but not confirmed / not resolved · 2 hard failure.

set -euo pipefail

if [[ $# -ne 5 ]]; then
  echo "usage: reply-resolve.sh PROJECT_PATH MR_IID DISCUSSION_ID BODY MODE" >&2
  exit 2
fi

PROJECT_PATH="$1"
MR_IID="$2"
DISCUSSION_ID="$3"
BODY="$4"
MODE="$5"

if [[ "$MODE" != "resolve" && "$MODE" != "reopen" && "$MODE" != "keep" ]]; then
  echo "MODE must be 'resolve', 'reopen' or 'keep', got: ${MODE}" >&2
  exit 2
fi

GLAB="$(command -v glab || echo /opt/homebrew/bin/glab)"
PYTHON="$(command -v python3 || echo /opt/homebrew/bin/python3)"

# glab, with the host pinned when GITLAB_HOST is set. A function rather than an
# array: bash 3.2 (still the /bin/bash on macOS) cannot expand an empty array
# under `set -u`.
glab_api() {
  if [[ -n "${GITLAB_HOST:-}" ]]; then
    "$GLAB" --hostname "$GITLAB_HOST" api "$@"
  else
    "$GLAB" api "$@"
  fi
}

payload_file="$(mktemp -t gitlab-reply.XXXXXX.json)"
body_file="$(mktemp -t gitlab-reply-body.XXXXXX.txt)"
thread_file="$(mktemp -t gitlab-thread.XXXXXX.json)"
resp_file="$(mktemp -t gitlab-reply-resp.XXXXXX.json)"
# Reads and writes get SEPARATE stderr files. Sharing one means the verify GET
# that follows a failed POST overwrites the POST's error with its own (empty)
# stderr, and the FAIL line the agent has to act on comes out blank.
post_err_file="$(mktemp -t gitlab-reply-post-err.XXXXXX.txt)"
read_err_file="$(mktemp -t gitlab-reply-read-err.XXXXXX.txt)"
trap 'rm -f "$payload_file" "$body_file" "$thread_file" "$resp_file" "$post_err_file" "$read_err_file"' EXIT

printf '%s' "$BODY" >"$body_file"

BODY="$BODY" "$PYTHON" - >"$payload_file" <<'PY'
import json, os
print(json.dumps({"body": os.environ["BODY"]}))
PY

discussion_endpoint="projects/${PROJECT_PATH}/merge_requests/${MR_IID}/discussions/${DISCUSSION_ID}"

# Never pipe a heredoc inside a command substitution — `$( ... <<'PY' ... )` is a
# bash parse error, and it would trip AFTER a POST already created the comment.
# Both readers below take a file path instead.
fetch_thread() {
  glab_api "$discussion_endpoint" >"$thread_file" 2>"$read_err_file"
}

# YES when the thread already holds a note whose body is exactly ours.
thread_has_reply() {
  "$PYTHON" - "$thread_file" "$body_file" <<'PY' 2>/dev/null || echo NO
import json, sys
try:
    with open(sys.argv[1]) as handle:
        thread = json.load(handle)
    with open(sys.argv[2]) as handle:
        wanted = handle.read()
    bodies = [note.get("body") for note in thread.get("notes", [])]
    print("YES" if wanted in bodies else "NO")
except Exception:
    print("NO")
PY
}

thread_is_resolved() {
  "$PYTHON" - "$thread_file" <<'PY' 2>/dev/null || echo NO
import json, sys
try:
    with open(sys.argv[1]) as handle:
        thread = json.load(handle)
    notes = [n for n in thread.get("notes", []) if n.get("resolvable")]
    print("YES" if notes and all(n.get("resolved") for n in notes) else "NO")
except Exception:
    print("NO")
PY
}

# ── Preflight: read the thread before writing anything ──────────────────
# A read failure here is almost always auth/host, not a missing thread. Failing
# now means a broken setup costs one GET, not N duplicate-prone writes.
if ! fetch_thread; then
  echo "FAIL  cannot read thread ${DISCUSSION_ID} :: $(head -c 200 "$read_err_file")" >&2
  echo "      run from inside the repo, or set GITLAB_HOST=<gitlab host>" >&2
  exit 2
fi

# ── Reply (write-once) ──────────────────────────────────────────────────
# `replied_now` drives the final status prefix: OK when this run wrote
# something, SKIP when it turned out to be a pure no-op.
replied_now=""
if [[ "$(thread_has_reply)" == "YES" ]]; then
  :
else
  replied_now="yes"
  posted=""
  for attempt in 1 2; do
    if glab_api --method POST \
        --header "Content-Type: application/json" \
        "${discussion_endpoint}/notes" --input "$payload_file" \
        >"$resp_file" 2>"$post_err_file"; then
      posted="yes"
      break
    fi
    # The POST reported failure, but it may still have landed. Re-read before
    # retrying — a blind retry is how duplicates get created.
    if fetch_thread && [[ "$(thread_has_reply)" == "YES" ]]; then
      posted="yes"
      break
    fi
    [[ $attempt -eq 1 ]] && sleep 1
  done

  if [[ -z "$posted" ]]; then
    echo "FAIL  reply to ${DISCUSSION_ID} :: $(head -c 200 "$post_err_file")" >&2
    exit 2
  fi

  # Confirm by re-reading. This is read-only: it can never duplicate.
  if fetch_thread && [[ "$(thread_has_reply)" == "YES" ]]; then
    :
  else
    echo "WARN  posted to ${DISCUSSION_ID} but could not confirm it landed" >&2
    exit 1
  fi
fi

say() {
  # $1 = what happened to the flag. Prefix is OK when this run wrote anything.
  if [[ -n "$replied_now" ]]; then
    echo "OK    replied${1} ${DISCUSSION_ID}"
  else
    echo "SKIP  reply present${1} ${DISCUSSION_ID}"
  fi
}

if [[ "$MODE" == "keep" ]]; then
  say " (flag untouched)"
  exit 0
fi

# ── Assert the resolve flag ─────────────────────────────────────────────
# $thread_file is a GET taken after this run's last write on every path that
# reaches here: the reply-skip path never wrote, and the posted path re-reads
# at the confirm step above (exiting 1 if that read fails).
#
# Read before asserting. `PUT ?resolved=` converges the resource but is NOT
# side-effect free — GitLab writes an undeletable "resolved all threads" system
# note to the activity feed on every call, so asserting a flag the thread
# already carries is pure noise for the author. On MR acme/app!5920 that
# cost 11 identical feed entries in 30 seconds.
if [[ "$MODE" == "resolve" ]]; then
  want="YES"; query="resolved=true";  already=" (already resolved)"; did=" + resolved"
else
  want="NO";  query="resolved=false"; already=" (already open)";     did=" + reopened"
fi

if [[ "$(thread_is_resolved)" == "$want" ]]; then
  say "$already"
  exit 0
fi

# At most ONE PUT per run. The retry loop polls the READ, never the write —
# re-PUTting after a failed verify read is the unguarded write this guards.
glab_api --method PUT "${discussion_endpoint}?${query}" >/dev/null 2>&1 || true

for attempt in 1 2 3; do
  if fetch_thread && [[ "$(thread_is_resolved)" == "$want" ]]; then
    say "$did"
    exit 0
  fi
  sleep 1
done

if [[ "$MODE" == "resolve" ]]; then
  echo "WARN  replied but NOT resolved ${DISCUSSION_ID}" >&2
else
  echo "WARN  replied but NOT reopened ${DISCUSSION_ID}" >&2
fi
exit 1
