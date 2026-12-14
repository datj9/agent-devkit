#!/usr/bin/env bash
#
# Post ONE inline discussion thread to a GitLab MR, anchored to a code line.
#
# GitLab only honors `position` as a nested JSON object — flat form keys
# (`-f position[new_line]=N`) are silently dropped and the comment becomes a
# plain note. This helper sends a JSON body via `glab api --input` and then
# VERIFIES the returned note has a non-null `position`.
#
# WRITE-ONCE. A discussion is not idempotent, so this script never re-POSTs
# blindly: it lists existing threads first (which doubles as an auth preflight),
# skips the POST when a thread with an identical body is already there, and after
# a POST that reports failure it re-lists before retrying. Trusting a JSON parse
# of the response instead of the exit code is what produced duplicate threads
# before — glab writes progress chatter to stderr, so a response captured with
# 2>&1 fails to parse even though the POST landed.
#
# ANCHORING is resolved from the MR diff BEFORE anything is written. An ADDED
# (`+`) line needs only new_line; an UNCHANGED CONTEXT line needs old_line too,
# or GitLab silently un-anchors the position. This script reads the diff and
# supplies the right pair itself — a line that is not in the diff is REFUSED
# outright rather than posted and then cleaned up. Posting first and deleting
# after is not a recovery: creation notifies every MR participant, and the
# notification is not unsent by the delete.
#
# Usage:
#   post-inline.sh PROJECT_PATH MR_IID BASE_SHA HEAD_SHA FILE_PATH NEW_LINE BODY [OLD_LINE]
#
#   PROJECT_PATH  URL-encoded project path, e.g. acme%2Fapp
#   MR_IID        merge request iid, e.g. 5352
#   BASE_SHA      diff_refs.base_sha
#   HEAD_SHA      diff_refs.head_sha
#   FILE_PATH     new_path of the file in the MR
#   NEW_LINE      line number in the MR's new version of the file
#   BODY          markdown comment body
#   OLD_LINE      (optional, legacy) old-version line number. The value computed
#                 from the diff wins; a mismatch is reported as a warning.
#
# Env:
#   GITLAB_HOST   optional; passed as `glab --hostname`. Without it glab reads
#                 the host from the cwd's git remote, so running from outside
#                 the repo fails with "Unauthenticated."
#   START_SHA     optional; diff_refs.start_sha. Defaults to BASE_SHA. They
#                 differ once the target branch has moved on, and GitLab
#                 rejects or un-anchors a position carrying the wrong one.
#
# Exit codes: 0 anchored OK (or already posted) · 1 posted but NOT anchored · 2 hard failure.

set -euo pipefail

if [[ $# -lt 7 || $# -gt 8 ]]; then
  echo "usage: post-inline.sh PROJECT_PATH MR_IID BASE_SHA HEAD_SHA FILE_PATH NEW_LINE BODY [OLD_LINE]" >&2
  exit 2
fi

PROJECT_PATH="$1"
MR_IID="$2"
BASE_SHA="$3"
HEAD_SHA="$4"
FILE_PATH="$5"
NEW_LINE="$6"
BODY="$7"
OLD_LINE="${8:-}"
START_SHA="${START_SHA:-$BASE_SHA}"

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

payload_file="$(mktemp -t gitlab-inline.XXXXXX.json)"
body_file="$(mktemp -t gitlab-inline-body.XXXXXX.txt)"
resp_file="$(mktemp -t gitlab-inline-resp.XXXXXX.json)"
list_file="$(mktemp -t gitlab-inline-list.XXXXXX.json)"
anchor_file="$(mktemp -t gitlab-inline-anchor.XXXXXX.txt)"
# Reads and writes get SEPARATE stderr files. Sharing one means the verify GET
# that follows a failed POST overwrites the POST's error with its own (empty)
# stderr, and the FAIL line the agent has to act on comes out blank.
post_err_file="$(mktemp -t gitlab-inline-post-err.XXXXXX.txt)"
read_err_file="$(mktemp -t gitlab-inline-read-err.XXXXXX.txt)"
trap 'rm -f "$payload_file" "$body_file" "$resp_file" "$list_file" "$anchor_file" "$post_err_file" "$read_err_file"' EXIT

printf '%s' "$BODY" >"$body_file"

endpoint="projects/${PROJECT_PATH}/merge_requests/${MR_IID}/discussions"

# Never pipe a heredoc inside a command substitution — `$( ... <<'PY' ... )` is a
# bash parse error, and it would trip AFTER the POST already created the comment,
# so the caller sees a failure and reposts (duplicate threads). Every reader
# below takes a file path instead.

# Read the anchor status out of a POST response file.
parse_status() {
  "$PYTHON" - "$resp_file" <<'PY' 2>/dev/null || echo ERR
import json, sys
try:
    with open(sys.argv[1]) as handle:
        note = json.load(handle)["notes"][0]
    print("OK" if note.get("position") else "NOPOS")
except Exception:
    print("ERR")
PY
}

# Note id from a POST response file, for cleaning up an unanchored note.
parse_note_id() {
  "$PYTHON" - "$resp_file" <<'PY' 2>/dev/null || true
import json, sys
try:
    with open(sys.argv[1]) as handle:
        print(json.load(handle)["notes"][0]["id"])
except Exception:
    pass
PY
}

fetch_threads() {
  glab_api "${endpoint}?per_page=100" >"$list_file" 2>"$read_err_file"
}

# ALREADY-<anchored|unanchored>-<note_id> when a thread already opens with our
# exact body; NO otherwise. An anchored match wins over an unanchored one: once
# this run has posted, the leftover note from a previous run still carries the
# same body and must not be mistaken for what we just wrote. IGNORE_NOTE_ID
# excludes that leftover entirely while the POST is in flight.
existing_thread_state() {
  IGNORE_NOTE_ID="${stale_note_id:-}" \
  "$PYTHON" - "$list_file" "$body_file" <<'PY' 2>/dev/null || echo NO
import json, os, sys
try:
    with open(sys.argv[1]) as handle:
        threads = json.load(handle)
    with open(sys.argv[2]) as handle:
        wanted = handle.read()
    ignore = os.environ.get("IGNORE_NOTE_ID", "").strip()
    matches = []
    for thread in threads:
        notes = thread.get("notes") or []
        if not notes or notes[0].get("body") != wanted:
            continue
        if ignore and str(notes[0].get("id")) == ignore:
            continue
        matches.append(notes[0])
    if not matches:
        print("NO")
    else:
        anchored = next((note for note in matches if note.get("position")), None)
        chosen = anchored or matches[0]
        print(f"ALREADY-{'anchored' if anchored else 'unanchored'}-{chosen.get('id')}")
except Exception:
    print("NO")
PY
}

delete_note() {
  glab_api --method DELETE \
    "projects/${PROJECT_PATH}/merge_requests/${MR_IID}/notes/$1" >/dev/null 2>&1
}

# Success exit. Only now is the previous run's unanchored note redundant, so
# only now is it safe to remove — deleting it earlier would erase the finding
# from the MR if this run's POST turned out to fail.
finish_ok() {
  if [[ -n "$stale_note_id" ]]; then
    if delete_note "$stale_note_id"; then
      echo "INFO  removed the earlier unanchored note ${stale_note_id} for this finding" >&2
    else
      echo "WARN  the earlier unanchored note ${stale_note_id} duplicates this finding and could not be removed — report it to the user" >&2
    fi
  fi
  echo "OK    ${FILE_PATH}:${NEW_LINE}"
  exit 0
}

# ── Preflight 1: list threads before writing anything ───────────────────
# A read failure here is almost always auth/host. Failing now means a broken
# setup costs one GET, not N duplicate-prone writes.
if ! fetch_threads; then
  echo "FAIL  cannot list MR discussions :: $(head -c 200 "$read_err_file")" >&2
  echo "      run from inside the repo, or set GITLAB_HOST=<gitlab host>" >&2
  exit 2
fi

stale_note_id=""
existing="$(existing_thread_state)"
case "$existing" in
  ALREADY-anchored-*)
    echo "SKIP  ${FILE_PATH}:${NEW_LINE} already posted (anchored)"
    exit 0
    ;;
  ALREADY-unanchored-*)
    # A previous run left a general note for this finding. Remember it and clean
    # it up only once the anchored replacement has landed.
    stale_note_id="${existing##ALREADY-unanchored-}"
    ;;
esac

# ── Preflight 2: resolve the anchor from the MR diff ────────────────────
# Walk the diff hunks and decide what this line actually is. Doing it here is
# what keeps the script from posting a comment it would have to delete.
if ! GLAB="$GLAB" GITLAB_HOST="${GITLAB_HOST:-}" PROJECT_PATH="$PROJECT_PATH" \
     MR_IID="$MR_IID" FILE_PATH="$FILE_PATH" NEW_LINE="$NEW_LINE" \
     "$PYTHON" - >"$anchor_file" 2>"$read_err_file" <<'PY'
import json, os, re, subprocess, sys

glab, host = os.environ["GLAB"], os.environ.get("GITLAB_HOST", "")
project, mr_iid = os.environ["PROJECT_PATH"], os.environ["MR_IID"]
want_path, want_line = os.environ["FILE_PATH"], int(os.environ["NEW_LINE"])

hunk_header = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def api(endpoint):
    args = [glab] + (["--hostname", host] if host else []) + ["api", endpoint]
    done = subprocess.run(args, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip()[:200])
    return json.loads(done.stdout)


def anchor_in(batch):
    """ADDED / CONTEXT <old_line> for our line, or None if this batch lacks it."""
    for file_diff in batch:
        if not isinstance(file_diff, dict) or file_diff.get("new_path") != want_path:
            continue
        diff_text = file_diff.get("diff")
        if not isinstance(diff_text, str):
            continue
        old_line = new_line = 0
        in_hunk = False
        for raw_line in diff_text.splitlines():
            header = hunk_header.match(raw_line)
            if header:
                old_line, new_line = int(header.group(1)), int(header.group(2))
                in_hunk = True
                continue
            if not in_hunk or raw_line.startswith("\\"):
                continue
            if raw_line.startswith("-"):
                old_line += 1
            elif raw_line.startswith("+"):
                if new_line == want_line:
                    return "ADDED"
                new_line += 1
            else:
                if new_line == want_line:
                    return f"CONTEXT {old_line}"
                old_line += 1
                new_line += 1
    return None


try:
    found, page = None, 1
    while page <= 50:
        batch = api(f"projects/{project}/merge_requests/{mr_iid}/diffs?per_page=100&page={page}")
        if not isinstance(batch, list):
            raise RuntimeError(f"unexpected /diffs response: {str(batch)[:120]}")
        found = anchor_in(batch)
        if found or len(batch) < 100:
            break
        page += 1
    print(found or "NOTINDIFF")
except Exception as exc:
    print(exc, file=sys.stderr)
    sys.exit(1)
PY
then
  echo "FAIL  cannot read the MR diff :: $(head -c 200 "$read_err_file")" >&2
  echo "      nothing was posted; fix access and rerun" >&2
  exit 2
fi

anchor="$(cat "$anchor_file")"
case "$anchor" in
  ADDED)
    EFFECTIVE_OLD_LINE=""
    ;;
  "CONTEXT "*)
    EFFECTIVE_OLD_LINE="${anchor#CONTEXT }"
    ;;
  *)
    echo "FAIL  ${FILE_PATH}:${NEW_LINE} is not a postable line in this MR's diff — NOTHING was posted." >&2
    echo "      Re-read the line numbers from the MR branch and repost on a line the diff covers," >&2
    echo "      or hand this finding to the summary note instead." >&2
    exit 2
    ;;
esac

if [[ -n "$OLD_LINE" && "$OLD_LINE" != "$EFFECTIVE_OLD_LINE" ]]; then
  echo "WARN  ignoring OLD_LINE=${OLD_LINE}; the MR diff says ${anchor}" >&2
fi

# Build the JSON body with a real nested `position` object.
BASE_SHA="$BASE_SHA" START_SHA="$START_SHA" HEAD_SHA="$HEAD_SHA" FILE_PATH="$FILE_PATH" \
NEW_LINE="$NEW_LINE" OLD_LINE="$EFFECTIVE_OLD_LINE" BODY="$BODY" "$PYTHON" - >"$payload_file" <<'PY'
import json, os

position = {
    "position_type": "text",
    "base_sha": os.environ["BASE_SHA"],
    "start_sha": os.environ["START_SHA"],
    "head_sha": os.environ["HEAD_SHA"],
    "new_path": os.environ["FILE_PATH"],
    "old_path": os.environ["FILE_PATH"],
    "new_line": int(os.environ["NEW_LINE"]),
}

# Context lines must carry old_line too, or GitLab drops the anchor.
old_line = os.environ.get("OLD_LINE", "").strip()
if old_line:
    position["old_line"] = int(old_line)

print(json.dumps({"body": os.environ["BODY"], "position": position}))
PY

# ── Post (write-once) ───────────────────────────────────────────────────
posted=""
for attempt in 1 2; do
  if glab_api --method POST \
      --header "Content-Type: application/json" \
      "$endpoint" --input "$payload_file" >"$resp_file" 2>"$post_err_file"; then
    posted="yes"
    break
  fi
  # The POST reported failure, but it may still have landed. Re-list before
  # retrying — a blind retry is how duplicate threads get created.
  if fetch_threads && [[ "$(existing_thread_state)" != "NO" ]]; then
    posted="landed"
    break
  fi
  [[ $attempt -eq 1 ]] && sleep 1
done

if [[ -z "$posted" ]]; then
  echo "FAIL  ${FILE_PATH}:${NEW_LINE} :: $(head -c 200 "$post_err_file")" >&2
  if [[ -n "$stale_note_id" ]]; then
    echo "      the earlier unanchored note ${stale_note_id} still carries this finding — it was left in place" >&2
  fi
  exit 2
fi

if [[ "$posted" == "landed" ]]; then
  # Response was unreadable; the listing is the source of truth.
  state="$(existing_thread_state)"
  case "$state" in
    ALREADY-anchored-*) finish_ok ;;
    ALREADY-unanchored-*)
      delete_note "${state##ALREADY-unanchored-}" || true
      echo "NOPOS ${FILE_PATH}:${NEW_LINE} (GitLab rejected the anchor; stray note removed)" >&2
      exit 1
      ;;
  esac
fi

case "$(parse_status)" in
  OK)
    finish_ok
    ;;
  NOPOS)
    # GitLab created a general note despite a diff-verified anchor. Rare; remove
    # the stray so the finding can be reposted without leaving a duplicate.
    note_id="$(parse_note_id)"
    if [[ -n "$note_id" ]] && delete_note "$note_id"; then
      removed="stray note removed"
    else
      removed="NOTE ${note_id:-?} LEFT BEHIND — report it to the user so they can remove it"
    fi
    echo "NOPOS ${FILE_PATH}:${NEW_LINE} (GitLab rejected a diff-verified anchor — ${removed})" >&2
    exit 1
    ;;
  *)
    # Exit code said success but the body was unreadable. Confirm by listing —
    # never re-POST here.
    if fetch_threads; then
      state="$(existing_thread_state)"
      case "$state" in
        ALREADY-anchored-*) finish_ok ;;
        ALREADY-unanchored-*)
          delete_note "${state##ALREADY-unanchored-}" || true
          echo "NOPOS ${FILE_PATH}:${NEW_LINE} (GitLab rejected the anchor; stray note removed)" >&2
          exit 1
          ;;
      esac
    fi
    echo "WARN  ${FILE_PATH}:${NEW_LINE} posted but could not confirm the anchor" >&2
    exit 1
    ;;
esac
