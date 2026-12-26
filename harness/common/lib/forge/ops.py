"""Write-once comment operations, forge-neutral.

Moved out of the old GitLab-only post-inline.sh / reply-resolve.sh so every
forge gets the same duplicate safety:

* READ BEFORE WRITE. List the threads first (doubles as an auth preflight) and
  skip the write when an identical comment is already there.
* NEVER BLIND-RETRY. A write that reports failure may still have landed, so
  re-read before retrying; an unreadable success response is confirmed by a
  re-read, never by a second write.
* ANCHOR FROM THE DIFF. A line not in the PR diff is refused before anything
  is written - posting and then deleting does not unsend notifications.
* ONE FLAG WRITE. Resolve/reopen is read before it is asserted and asserted at
  most once per run (GitLab writes an undeletable system note per call).

Status lines on stdout/stderr start with OK | SKIP | FAIL | NOPOS | WARN | INFO.
Exit codes: 0 done (or already done) - 1 written but not as intended - 2 nothing
written (bad input, failed precondition).
"""

from __future__ import annotations

import sys
import time
from typing import Callable

from .base import Anchor, Forge, ForgeError, ForgeResponseError, PRRef, Thread, build_anchor_map

Sleep = Callable[[float], None]
MODES = ("resolve", "reopen", "keep")


def _err(message: str) -> None:
    print(message, file=sys.stderr)


# --- inline comments ----------------------------------------------------------


def _match_state(threads: list[Thread], body: str, ignore_id: str = "") -> tuple[str, str]:
    """('anchored'|'unanchored'|'', comment id) for a thread opening with `body`."""
    matches = [
        t.comments[0]
        for t in threads
        if t.comments and t.comments[0].body == body and t.comments[0].id != ignore_id
    ]
    if not matches:
        return "", ""
    anchored = next((c for c in matches if c.anchored), None)
    chosen = anchored or matches[0]
    return ("anchored" if anchored else "unanchored"), chosen.id


def _resolve_anchor(forge: Forge, ref: PRRef, path: str, line: int) -> Anchor | None:
    return build_anchor_map(forge.pr_diffs(ref)).get((path, line))


def _finish_ok(forge: Forge, ref: PRRef, stale_id: str, where: str) -> int:
    # Only now is the previous run's unanchored copy redundant; deleting it any
    # earlier would erase the finding if this run's write had failed.
    if stale_id:
        try:
            forge.delete_comment(ref, stale_id)
            _err(f"INFO  removed the earlier unanchored comment {stale_id} for this finding")
        except ForgeError:
            _err(f"WARN  the earlier unanchored comment {stale_id} duplicates this finding and could not be removed - report it to the user")
    print(f"OK    {where}")
    return 0


def _drop_unanchored(forge: Forge, ref: PRRef, comment_id: str, where: str) -> int:
    try:
        forge.delete_comment(ref, comment_id)
        removed = "stray comment removed"
    except ForgeError:
        removed = f"COMMENT {comment_id or '?'} LEFT BEHIND - report it to the user so they can remove it"
    _err(f"NOPOS {where} (the forge rejected a diff-verified anchor - {removed})")
    return 1


def post_inline_once(forge: Forge, ref: PRRef, path: str, line: int, body: str, sleep: Sleep = time.sleep) -> int:
    """Post one diff-anchored comment, at most once. Returns an exit code."""
    where = f"{path}:{line}"
    try:
        threads = forge.list_threads(ref)
    except ForgeError as exc:
        _err(f"FAIL  cannot list PR comments :: {exc}")
        return 2
    state, existing_id = _match_state(threads, body)
    if state == "anchored":
        print(f"SKIP  {where} already posted (anchored)")
        return 0
    stale_id = existing_id if state == "unanchored" else ""

    try:
        anchor = _resolve_anchor(forge, ref, path, line)
        meta = forge.pr_meta(ref)
    except ForgeError as exc:
        _err(f"FAIL  cannot read the PR diff :: {exc}")
        _err("      nothing was posted; fix access and rerun")
        return 2
    if anchor is None:
        _err(f"FAIL  {where} is not a postable line in this PR's diff - NOTHING was posted.")
        _err("      Re-read the line numbers from the PR branch and repost on a line the diff covers,")
        _err("      or hand this finding to the summary note instead.")
        return 2

    last_error: ForgeError | None = None
    for attempt in (1, 2):
        try:
            comment = forge.post_inline(ref, meta, path, anchor, body)
        except ForgeError as exc:
            last_error = exc
            landed = _relisted_state(forge, ref, body, stale_id)
            if landed:
                return _after_landing(forge, ref, body, stale_id, where, landed)
            if isinstance(exc, ForgeResponseError):
                _err(f"WARN  {where} posted but could not confirm the anchor")
                return 1
            if attempt == 1:
                sleep(1)
            continue
        if comment.anchored:
            return _finish_ok(forge, ref, stale_id, where)
        return _drop_unanchored(forge, ref, comment.id, where)

    _err(f"FAIL  {where} :: {last_error}")
    if stale_id:
        _err(f"      the earlier unanchored comment {stale_id} still carries this finding - it was left in place")
    return 2


def _relisted_state(forge: Forge, ref: PRRef, body: str, stale_id: str) -> tuple[str, str] | None:
    try:
        state, comment_id = _match_state(forge.list_threads(ref), body, ignore_id=stale_id)
    except ForgeError:
        return None
    return (state, comment_id) if state else None


def _after_landing(forge: Forge, ref: PRRef, body: str, stale_id: str, where: str, landed: tuple[str, str]) -> int:
    state, comment_id = landed
    if state == "anchored":
        return _finish_ok(forge, ref, stale_id, where)
    return _drop_unanchored(forge, ref, comment_id, where)


# --- replies + resolve flag -----------------------------------------------------


def _has_reply(thread: Thread, body: str) -> bool:
    return body in thread.bodies


def _post_reply(forge: Forge, ref: PRRef, thread_id: str, body: str, sleep: Sleep) -> int | None:
    """Write the reply once. Returns an exit code on failure, None on success."""
    last_error: ForgeError | None = None
    for attempt in (1, 2):
        try:
            forge.reply(ref, thread_id, body)
            break
        except ForgeError as exc:
            last_error = exc
            try:
                if _has_reply(forge.get_thread(ref, thread_id), body):
                    break
            except ForgeError:
                pass
            if attempt == 1:
                sleep(1)
    else:
        _err(f"FAIL  reply to {thread_id} :: {last_error}")
        return 2
    try:
        confirmed = _has_reply(forge.get_thread(ref, thread_id), body)
    except ForgeError:
        confirmed = False
    if not confirmed:
        _err(f"WARN  posted to {thread_id} but could not confirm it landed")
        return 1
    return None


def reply_once(forge: Forge, ref: PRRef, thread_id: str, body: str, mode: str, sleep: Sleep = time.sleep) -> int:
    """Reply to one thread (write-once) and resolve / reopen / keep its flag."""
    if mode not in MODES:
        _err(f"MODE must be 'resolve', 'reopen' or 'keep', got: {mode}")
        return 2
    try:
        thread = forge.get_thread(ref, thread_id)
    except ForgeError as exc:
        _err(f"FAIL  cannot read thread {thread_id} :: {exc}")
        return 2

    replied_now = not _has_reply(thread, body)
    if replied_now:
        failed = _post_reply(forge, ref, thread_id, body, sleep)
        if failed is not None:
            return failed
        try:
            thread = forge.get_thread(ref, thread_id)
        except ForgeError:
            _err(f"WARN  replied to {thread_id} but could not re-read the thread")
            return 1

    def say(suffix: str) -> int:
        prefix = "OK    replied" if replied_now else "SKIP  reply present"
        print(f"{prefix}{suffix} {thread_id}")
        return 0

    if mode == "keep":
        return say(" (flag untouched)")
    want = mode == "resolve"
    if thread.resolved == want:
        return say(" (already resolved)" if want else " (already open)")
    try:
        forge.set_resolved(ref, thread_id, want)
    except ForgeError:
        pass  # the verify read below is the source of truth
    for attempt in (1, 2, 3):
        try:
            if forge.get_thread(ref, thread_id).resolved == want:
                return say(" + resolved" if want else " + reopened")
        except ForgeError:
            pass
        if attempt < 3:
            sleep(1)
    _err(f"WARN  replied but NOT {'resolved' if want else 'reopened'} {thread_id}")
    return 1
