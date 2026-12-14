#!/usr/bin/env bash
# PreToolUse:Bash — anti-spam guard for GitLab MR comments and notes.
# PostToolUse:Bash — records the commands that actually ran.
#
# Blocks three failure modes of agent-driven review posting:
#   1. Delete: DELETE on a comment/note endpoint — always blocked. The
#      create-then-delete "test post" pattern notifies every participant on
#      creation (deletion does not unsend) and punches holes in the review
#      history. Verification must be read-only (GET the discussions).
#   2. Duplicate: the exact same posting command already RAN this session —
#      almost always a blind retry after an ambiguous failure. The comment
#      usually DID land; re-read the threads instead of reposting.
#   3. Flood: more than N comment posts to one MR in one session
#      (default 20, override in .claude/devkit-plan.json →
#      mr_comment_guard.limit). Past the cap, consolidate the remaining
#      findings into a single summary note.
#
# Watched commands: glab mr note / glab mr comment, POSTs to
# merge_requests/<iid>/discussions|notes (glab api or curl), and the
# post-inline.sh / reply-resolve.sh / post-review.py skill helpers.
#
# The duplicate guard fingerprints the command AND the content of any JSON
# payload file it names, and it only records on PostToolUse. Both matter: a
# command that never executed (denied prompt, network error) must not poison
# the session, and the documented "fix findings.json and rerun" recovery must
# not read as a blind retry.
#
# Bypass (user-approved cases only): prefix with DEVKIT_MR_SPAM_SKIP=1.
#
# Exit codes: 0 — allow, or deny emitted via emit_pretooluse_deny JSON on stdout

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_lib.sh
. "$SCRIPT_DIR/_lib.sh"
HOOK="block-mr-comment-spam"

PAYLOAD=$(cat)

command -v jq >/dev/null 2>&1 || exit 0

COMMAND=$(printf '%s' "$PAYLOAD" | jq -r '.tool_input.command // ""' 2>/dev/null)
SESSION=$(printf '%s' "$PAYLOAD" | jq -r '.session_id // "nosession"' 2>/dev/null)
EVENT=$(printf '%s' "$PAYLOAD" | jq -r '.hook_event_name // "PreToolUse"' 2>/dev/null)

[ -z "$COMMAND" ] && exit 0

# ── Bypass ──────────────────────────────────────────────────────────
if [ "${DEVKIT_MR_SPAM_SKIP:-0}" = "1" ]; then
  [ "$EVENT" = "PreToolUse" ] && hook_log "$HOOK" allowed "skipped via DEVKIT_MR_SPAM_SKIP env"
  exit 0
fi
case "$COMMAND" in
  *"DEVKIT_MR_SPAM_SKIP=1"*|*"DEVKIT_MR_SPAM_SKIP=true"*)
    [ "$EVENT" = "PreToolUse" ] && hook_log "$HOOK" allowed "skipped via inline DEVKIT_MR_SPAM_SKIP"
    exit 0
    ;;
esac

# ── Guard 0: never delete comments/notes ────────────────────────────
# Covers glab api / curl DELETE on MR and issue note/discussion endpoints.
if [ "$EVENT" = "PreToolUse" ] \
  && printf '%s' "$COMMAND" | grep -qE '(merge_requests|issues)/[0-9]+[^ ]*/(discussions|notes)' \
  && printf '%s' "$COMMAND" | grep -qiE -- '--method[[:space:]=]*DELETE|-X[[:space:]]*DELETE|--request[[:space:]]+DELETE'; then
  hook_log "$HOOK" blocked "comment deletion attempt"
  emit_pretooluse_deny "Deleting GitLab comments is blocked — and never post a comment 'just to test'.

A comment notifies every participant the moment it is created; deleting it does
NOT unsend those notifications, and create-then-delete leaves confusing holes in
the review history and audit trail.

  - To verify posting works: read, don't write —
    glab api \"projects/\${PROJECT_PATH}/merge_requests/<iid>/discussions?per_page=100\"
  - To fix a wrong comment: edit it in place (PUT the note body), don't delete + repost.
  - If the USER explicitly asked for a comment to be removed, they can approve it:
    DEVKIT_MR_SPAM_SKIP=1 <command>
Never bypass this on your own."
  exit 0
fi

# ── Is this an MR comment/note post? ────────────────────────────────
# A compound command is never read-only: `post-review.py --dry-run && post-review.py
# findings.json` contains --dry-run and posts for real. The dry-run exemption
# therefore applies only to a single unchained invocation.
IS_CHAINED=0
case "$COMMAND" in
  *"&&"*|*"||"*|*";"*|*"|"*|*$'\n'*) IS_CHAINED=1 ;;
esac

# A read-only command that merely NAMES a helper does not post. `git diff --
# .../reply-resolve.sh`, `cat`, `sed -n`, `bash -n` and shellcheck all mention the
# filename without running it; counting those hits the per-MR cap and blocks
# inspecting the very script you are debugging. Single unchained commands only —
# `cat x && reply-resolve.sh …` really does post.
if [ "$IS_CHAINED" = 0 ]; then
  case "$COMMAND" in
    "bash -n "*|"sh -n "*) exit 0 ;;
  esac
  case "$(printf '%s' "$COMMAND" | awk '{print $1; exit}')" in
    git|cat|bat|less|more|head|tail|sed|awk|grep|rg|wc|diff|ls|stat|file|shellcheck|shfmt)
      exit 0 ;;
  esac
fi

IS_POST=0
case "$COMMAND" in
  *post-review.py*"--dry-run"*|*"--dry-run"*post-review.py*)
    [ "$IS_CHAINED" = 0 ] && exit 0 # read-only plan
    IS_POST=1
    ;;
  *"glab mr note"*|*"glab mr comment"*) IS_POST=1 ;;
  *post-inline.sh*|*reply-resolve.sh*|*post-review.py*) IS_POST=1 ;;
esac
if [ "$IS_POST" = 0 ] \
  && printf '%s' "$COMMAND" | grep -qE 'merge_requests/[0-9]+/(discussions|notes)' \
  && printf '%s' "$COMMAND" | grep -qE -- '--method[[:space:]=]*POST|-X[[:space:]]*POST|--request[[:space:]]+POST'; then
  IS_POST=1
fi
[ "$IS_POST" = 0 ] && exit 0

# ── Identify the MR and the command fingerprint ─────────────────────
MR_IID=$(printf '%s' "$COMMAND" | grep -oE 'merge_requests/[0-9]+' | head -1 | grep -oE '[0-9]+')
[ -z "$MR_IID" ] && MR_IID=$(printf '%s' "$COMMAND" | grep -oE 'mr (note|comment) [0-9]+' | head -1 | grep -oE '[0-9]+$')
# The skill helpers take the iid as a bare positional (helper.sh PROJECT IID …),
# so without this the per-MR cap collapses into one global bucket named "unknown"
# and a post to MR 200 is refused because MR 100 filled it.
[ -z "$MR_IID" ] && MR_IID=$(printf '%s' "$COMMAND" \
  | grep -oE '(post-inline|reply-resolve)\.sh["'"'"']?[[:space:]]+[^[:space:]]+[[:space:]]+[0-9]+' \
  | head -1 | grep -oE '[0-9]+$')
[ -z "$MR_IID" ] && MR_IID="unknown"

# Fingerprint = the command plus the content of any JSON payload file it names.
# Editing findings.json and rerunning the identical command is the documented
# recovery from exit 2, so it has to produce a different fingerprint.
FINGERPRINT=$(printf '%s' "$COMMAND" | tr -s '[:space:]' ' ')
set -f # the split below must not glob
for token in $COMMAND; do
  case "$token" in
    *.json*) ;;
    *) continue ;;
  esac
  token=$(printf '%s' "$token" | tr -d "\"'")
  [ -f "$token" ] || continue
  FINGERPRINT="$FINGERPRINT $(cksum < "$token" 2>/dev/null | awk '{print $1}')"
done
set +f
HASH=$(printf '%s' "$FINGERPRINT" | cksum | awk '{print $1}')

GUARD_FILE="${CLAUDE_PROJECT_DIR:-$PWD}/.claude/.devkit/mr-comment-guard.jsonl"
mkdir -p "${GUARD_FILE%/*}" 2>/dev/null || exit 0
[ -f "$GUARD_FILE" ] || : > "$GUARD_FILE"

# ── Record (PostToolUse): the command actually ran ──────────────────
# Recording here rather than before the run is what keeps a command that never
# executed — a rejected permission prompt, a network failure — from blocking its
# own legitimate retry.
if [ "$EVENT" != "PreToolUse" ]; then
  jq -nc --arg ts "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    --arg session "$SESSION" --arg mr "$MR_IID" --arg hash "$HASH" \
    '{ts:$ts, session:$session, mr:$mr, hash:$hash}' >> "$GUARD_FILE" 2>/dev/null || true
  # Trim to last 500 entries
  tail -n 500 "$GUARD_FILE" > "$GUARD_FILE.tmp" 2>/dev/null && mv "$GUARD_FILE.tmp" "$GUARD_FILE" 2>/dev/null || true
  exit 0
fi

# ── Guard 1: identical command already ran this session ─────────────
if grep -F "\"session\":\"$SESSION\"" "$GUARD_FILE" 2>/dev/null | grep -qF "\"hash\":\"$HASH\""; then
  hook_log "$HOOK" blocked "duplicate comment command (mr=$MR_IID)"
  emit_pretooluse_deny "Duplicate MR comment blocked — this exact posting command already ran in this session.

Blind reposts after an ambiguous failure are the #1 source of MR comment spam:
the POST usually succeeded even when the helper reported an error. Before doing
anything else, re-read the threads and check whether the comment is already there:

  glab api \"projects/\${PROJECT_PATH}/merge_requests/${MR_IID}/discussions?per_page=100\"

If you are retrying because the findings file was invalid, fix the file — a
changed payload is not a duplicate and will be allowed straight through.

If the comment is genuinely missing AND the content must be posted again, the
user can approve a repost via:  DEVKIT_MR_SPAM_SKIP=1 <command>
Never bypass this on your own."
  exit 0
fi

# ── Guard 2: per-session per-MR volume cap ──────────────────────────
LIMIT=20
PLAN_FILE="${CLAUDE_PROJECT_DIR:-$PWD}/.claude/devkit-plan.json"
if [ -f "$PLAN_FILE" ]; then
  CONFIGURED=$(jq -r '.mr_comment_guard.limit // empty' "$PLAN_FILE" 2>/dev/null)
  case "$CONFIGURED" in ''|*[!0-9]*) ;; *) LIMIT="$CONFIGURED" ;; esac
fi

COUNT=$(grep -F "\"session\":\"$SESSION\"" "$GUARD_FILE" 2>/dev/null | grep -cF "\"mr\":\"$MR_IID\"")
if [ "$COUNT" -ge "$LIMIT" ]; then
  hook_log "$HOOK" blocked "comment cap reached (mr=$MR_IID count=$COUNT limit=$LIMIT)"
  emit_pretooluse_deny "MR comment cap reached — $COUNT comments already posted to MR $MR_IID this session (limit: $LIMIT).

An MR buried in dozens of threads is unreviewable; more comments here is spam.
Instead:
  - Consolidate every remaining finding into ONE summary note (severity-grouped
    markdown list) and post that single note.
  - Or stop and ask the user how they want the rest delivered.

The limit is configurable in .claude/devkit-plan.json → mr_comment_guard.limit.
The user can approve one extra post via:  DEVKIT_MR_SPAM_SKIP=1 <command>
Never bypass this on your own."
  exit 0
fi

hook_log "$HOOK" allowed "mr=$MR_IID count=$((COUNT + 1))/$LIMIT"
exit 0
