"""Duplicate-safety tests for the review helper scripts, driven against GitLab.

Both helpers write to a pull request (MR on GitLab) through the forge adapter
and then verify the write. The forge-neutral rules are unit-tested per backend
in test_forge_*.py; this file pins them end to end through the shell wrappers. The failure these
tests pin: when the verify step cannot read the response (stderr mixed into the
JSON, a truncated body), the helper must NOT re-POST — a second POST creates a
duplicate comment that a human then has to clean up by hand.

`glab` is stubbed by a fake on PATH that records every invocation, so the tests
assert on the number and kind of API calls rather than on stdout text.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "harness" / "common" / "skills"
REPLY_RESOLVE = SCRIPTS / "reverify" / "scripts" / "reply-resolve.sh"
POST_INLINE = SCRIPTS / "post-review" / "scripts" / "post-inline.sh"

PROJECT = "acme%2Fapi"
MR_IID = "299"
PR_URL = "https://gitlab.example.com/acme/api/-/merge_requests/299"
DISCUSSION_ID = "abc123"
BASE_SHA = "b" * 40
HEAD_SHA = "h" * 40
FILE_PATH = "backend_django/programs/full_view.py"

# Line 40 and 41 are context, 42 is an added line, 43 is context again.
DEFAULT_DIFF = "@@ -40,3 +40,4 @@\n ctx_a\n ctx_b\n+added_line\n ctx_c\n"


FAKE_GLAB = r'''#!/usr/bin/env python3
"""Fake `glab` driven by a scenario file; logs every call."""
import json, os, sys

log_path = os.environ["FAKE_GLAB_LOG"]
scenario = json.load(open(os.environ["FAKE_GLAB_SCENARIO"]))
argv = sys.argv[1:]

method = "GET"
if "--method" in argv:
    method = argv[argv.index("--method") + 1]
url = next((a for a in argv if a.startswith("projects/")), "")
body = None
if "--input" in argv:
    body = json.load(open(argv[argv.index("--input") + 1]))

with open(log_path, "a") as handle:
    handle.write(json.dumps({"method": method, "url": url, "body": body}) + "\n")

state_path = os.environ["FAKE_GLAB_STATE"]
state = json.load(open(state_path)) if os.path.exists(state_path) else {"notes": []}


def save():
    json.dump(state, open(state_path, "w"))


def emit(payload, noise=False):
    # `noise=True` reproduces the real bug: glab writes progress chatter to
    # stderr, and a helper capturing 2>&1 gets un-parseable JSON.
    if noise:
        sys.stderr.write("some glab progress chatter\n")
    sys.stdout.write(json.dumps(payload))
    sys.exit(0)


def fail(message, code=1):
    sys.stderr.write(message + "\n")
    sys.exit(code)


# --- reads -----------------------------------------------------------------
if method == "GET":
    if scenario.get("read_fails"):
        fail("Unauthenticated.", 1)
    if url.endswith("/merge_requests/299"):
        emit({"title": "T", "source_branch": "feat", "target_branch": "main", "web_url": "u",
              "diff_refs": {"base_sha": "b" * 40, "head_sha": "h" * 40,
                            "start_sha": scenario.get("start_sha", "b" * 40)}})
    if "/diffs" in url:
        if scenario.get("diffs_fail"):
            fail("403 Forbidden", 1)
        emit([{"new_path": FILE_PATH_ENV, "diff": DEFAULT_DIFF_ENV}])
    if "/discussions/" in url:
        emit({"id": DISCUSSION_ID_ENV, "notes": state["notes"] or [{"id": 1, "body": "orig", "resolvable": True, "resolved": state.get("resolved", False)}]})
    if url.endswith("/discussions") or "/discussions?" in url:
        emit(state.get("threads", []))
    emit({})

# --- writes ----------------------------------------------------------------
if method == "POST":
    if scenario.get("post_fails"):
        fail("Unauthenticated.", 1)
    note_id = 1000 + len([n for n in state["notes"] if n.get("id", 0) >= 1000])
    if url.endswith("/notes"):
        # A reply is itself resolvable and arrives unresolved, so posting into a
        # resolved thread reopens it. Verified on acme/app!5920 thread
        # 043b693…: reply note 118397 came back resolvable=true with
        # resolved_by set only after the explicit PUT.
        state["notes"].append({"id": note_id, "body": body["body"], "resolvable": True, "resolved": False})
        save()
        if scenario.get("post_lands_but_reports_failure"):
            fail("502 Bad Gateway", 1)
        emit({"id": note_id, "body": body["body"]}, noise=scenario.get("noisy_post", False))
    if url.endswith("/discussions"):
        anchored = not scenario.get("no_anchor")
        note = {"id": note_id, "body": body["body"], "position": body.get("position") if anchored else None}
        state.setdefault("threads", []).append({"id": f"disc{note_id}", "notes": [note]})
        save()
        if scenario.get("post_lands_but_reports_failure"):
            fail("502 Bad Gateway", 1)
        emit({"id": f"disc{note_id}", "notes": [note]}, noise=scenario.get("noisy_post", False))

if method == "PUT":
    # Honour the query string: ?resolved=false must unresolve, not resolve.
    resolved = "resolved=false" not in url
    if scenario.get("read_fails_after_put"):
        scenario["read_fails"] = True
        json.dump(scenario, open(os.environ["FAKE_GLAB_SCENARIO"], "w"))
    state["resolved"] = resolved
    for note in state["notes"]:
        if note.get("resolvable"):
            note["resolved"] = resolved
    save()
    emit({"id": "x"})

if method == "DELETE":
    note_id = int(url.rsplit("/", 1)[-1])
    state["threads"] = [
        t for t in state.get("threads", []) if t["notes"][0]["id"] != note_id
    ]
    save()
    emit({})

emit({})
'''


def _make_fake_glab(tmp_path: Path, scenario: dict[str, object]) -> dict[str, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    source = (
        FAKE_GLAB.replace("DISCUSSION_ID_ENV", repr(DISCUSSION_ID))
        .replace("FILE_PATH_ENV", repr(FILE_PATH))
        .replace("DEFAULT_DIFF_ENV", repr(DEFAULT_DIFF))
    )
    fake = bin_dir / "glab"
    fake.write_text(source)
    fake.chmod(0o755)

    scenario_path = tmp_path / "scenario.json"
    scenario_path.write_text(json.dumps(scenario))
    log_path = tmp_path / "calls.log"
    log_path.write_text("")
    state_path = tmp_path / "state.json"

    return {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_GLAB_LOG": str(log_path),
        "FAKE_GLAB_SCENARIO": str(scenario_path),
        "FAKE_GLAB_STATE": str(state_path),
    }


def _calls(env: dict[str, str]) -> list[dict[str, object]]:
    lines = Path(env["FAKE_GLAB_LOG"]).read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _writes(env: dict[str, str], method: str = "POST") -> list[dict[str, object]]:
    return [call for call in _calls(env) if call["method"] == method]


def _seed_state(env: dict[str, str], state: dict[str, object]) -> None:
    Path(env["FAKE_GLAB_STATE"]).write_text(json.dumps(state))


def _resolved_thread(with_reply: str | None = None) -> dict[str, object]:
    """A thread the MR author already resolved, optionally carrying our reply."""
    notes: list[dict[str, object]] = [
        {"id": 1, "body": "**[HIGH]** original finding", "resolvable": True, "resolved": True}
    ]
    if with_reply is not None:
        notes.append({"id": 1000, "body": with_reply, "resolvable": True, "resolved": True})
    return {"notes": notes, "resolved": True}


def _run_reply(env: dict[str, str], body: str, mode: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPLY_RESOLVE), PR_URL, DISCUSSION_ID, body, mode],
        text=True, capture_output=True, check=False, env=env,
    )


def _run_inline(env: dict[str, str], body: str, line: str = "42") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(POST_INLINE), PR_URL, FILE_PATH, line, body],
        text=True, capture_output=True, check=False, env=env,
    )


# ── reply-resolve.sh ────────────────────────────────────────────────────────


@pytest.mark.integration
def test_reply_posts_once_when_response_carries_stderr_noise(tmp_path: Path) -> None:
    """The original duplicate bug: noisy response must not trigger a re-POST."""
    env = _make_fake_glab(tmp_path, {"noisy_post": True})

    result = _run_reply(env, "verified fixed", "keep")

    assert len(_writes(env)) == 1, f"expected exactly one POST, got {_writes(env)}"
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_reply_skips_post_when_identical_reply_already_exists(tmp_path: Path) -> None:
    """Re-running the skill after a partial failure must not duplicate."""
    env = _make_fake_glab(tmp_path, {})
    _seed_state(env, {"notes": [
        {"id": 1, "body": "orig", "resolvable": True, "resolved": False},
        {"id": 1001, "body": "verified fixed", "resolvable": True, "resolved": False},
    ]})

    result = _run_reply(env, "verified fixed", "keep")

    assert _writes(env) == [], "must not POST when the reply is already present"
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_reply_does_not_write_when_thread_is_unreadable(tmp_path: Path) -> None:
    """Auth/host failure must fail fast, before any write is attempted."""
    env = _make_fake_glab(tmp_path, {"read_fails": True})

    result = _run_reply(env, "verified fixed", "keep")

    assert _writes(env) == [], "must not POST when the thread cannot be read"
    assert result.returncode == 2


@pytest.mark.integration
def test_reply_posts_once_when_write_lands_but_response_reports_failure(tmp_path: Path) -> None:
    """Trap 2: the POST landed but glab exited non-zero. The re-read must
    detect the landed reply instead of re-POSTing a duplicate."""
    env = _make_fake_glab(tmp_path, {"post_lands_but_reports_failure": True})

    result = _run_reply(env, "verified fixed", "keep")

    assert len(_writes(env)) == 1, f"expected exactly one POST, got {_writes(env)}"
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_reply_exits_2_when_post_never_lands(tmp_path: Path) -> None:
    """Genuine hard failure: both attempts fail and nothing lands."""
    env = _make_fake_glab(tmp_path, {"post_fails": True})

    result = _run_reply(env, "verified fixed", "keep")

    assert len(_writes(env)) == 2, "one retry after the re-read finds nothing, then stop"
    assert result.returncode == 2


@pytest.mark.integration
def test_reply_failure_reports_the_post_error_not_an_empty_string(tmp_path: Path) -> None:
    """The re-read between attempts must not overwrite the POST's stderr — a bare
    `FAIL reply to <id> ::` tells the agent nothing about what went wrong."""
    env = _make_fake_glab(tmp_path, {"post_fails": True})

    result = _run_reply(env, "verified fixed", "keep")

    assert "Unauthenticated" in result.stderr, result.stderr


@pytest.mark.integration
def test_reply_keep_mode_never_resolves_the_thread(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})

    _run_reply(env, "still open: reason", "keep")

    assert _writes(env, "PUT") == [], "keep mode must not resolve"


@pytest.mark.integration
def test_reply_keep_mode_never_touches_the_flag_even_when_resolved(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})
    _seed_state(env, _resolved_thread())

    _run_reply(env, "still open: reason", "keep")

    assert _writes(env, "PUT") == [], "keep mode must never assert the flag"


@pytest.mark.integration
def test_reply_resolve_mode_resolves_after_replying(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})

    result = _run_reply(env, "verified fixed", "resolve")

    assert len(_writes(env)) == 1
    # Exactly one, not ">= 1": a second PUT is a second activity-feed entry.
    assert len(_writes(env, "PUT")) == 1
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_resolve_mode_skips_the_put_when_the_thread_is_already_resolved(
    tmp_path: Path,
) -> None:
    """The acme/app!5920 incident: 11 no-op PUTs, 11 system notes."""
    env = _make_fake_glab(tmp_path, {})
    _seed_state(env, _resolved_thread(with_reply="verified fixed"))

    result = _run_reply(env, "verified fixed", "resolve")

    assert _writes(env) == [], "reply already present — nothing to post"
    assert _writes(env, "PUT") == [], "flag already set — nothing to assert"
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("SKIP"), result.stdout
    assert "already resolved" in result.stdout


@pytest.mark.integration
def test_resolve_mode_still_resolves_when_its_own_reply_reopened_the_thread(
    tmp_path: Path,
) -> None:
    """A fresh reply reopens a resolved thread, so that PUT is a real change."""
    env = _make_fake_glab(tmp_path, {})
    _seed_state(env, _resolved_thread())

    result = _run_reply(env, "verified fixed", "resolve")

    assert len(_writes(env)) == 1
    assert len(_writes(env, "PUT")) == 1
    assert result.stdout.startswith("OK")
    assert "+ resolved" in result.stdout


@pytest.mark.integration
def test_resolve_issues_at_most_one_put_when_the_verify_read_fails(
    tmp_path: Path,
) -> None:
    env = _make_fake_glab(tmp_path, {"read_fails_after_put": True})

    result = _run_reply(env, "verified fixed", "resolve")

    assert len(_writes(env, "PUT")) == 1, "a failed verify read must not re-PUT"
    assert result.returncode == 1


@pytest.mark.integration
def test_resolve_decision_uses_a_read_taken_after_the_reply(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})

    _run_reply(env, "verified fixed", "resolve")

    calls = _calls(env)
    post_at = next(i for i, c in enumerate(calls) if c["method"] == "POST")
    put_at = next(i for i, c in enumerate(calls) if c["method"] == "PUT")
    reads_between = [
        i for i, c in enumerate(calls) if c["method"] == "GET" and post_at < i < put_at
    ]
    assert reads_between, "the flag must be read after the reply, before the PUT"


@pytest.mark.integration
def test_reopen_mode_unresolves_a_thread_the_author_had_resolved(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})
    _seed_state(env, _resolved_thread(with_reply="still open: reason"))

    result = _run_reply(env, "still open: reason", "reopen")

    puts = _writes(env, "PUT")
    assert len(puts) == 1
    assert "resolved=false" in puts[0]["url"]
    assert result.returncode == 0, result.stderr
    assert "reopened" in result.stdout


@pytest.mark.integration
def test_reopen_mode_skips_the_put_when_the_thread_is_already_open(
    tmp_path: Path,
) -> None:
    env = _make_fake_glab(tmp_path, {})

    result = _run_reply(env, "still open: reason", "reopen")

    assert _writes(env, "PUT") == [], "already open — nothing to assert"
    assert result.returncode == 0, result.stderr
    assert "already open" in result.stdout


@pytest.mark.integration
def test_reply_rejects_an_unknown_mode_before_any_call(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})

    result = _run_reply(env, "body", "unresolve")

    assert result.returncode == 2
    assert _calls(env) == [], "a bad mode must not reach the API"


# ── post-inline.sh ──────────────────────────────────────────────────────────


@pytest.mark.integration
def test_inline_posts_once_when_response_carries_stderr_noise(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {"noisy_post": True})

    result = _run_inline(env, "**[HIGH]** something is wrong")

    assert len(_writes(env)) == 1, f"expected exactly one POST, got {_writes(env)}"
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_inline_skips_post_when_identical_finding_already_posted(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})
    body = "**[HIGH]** something is wrong"
    _seed_state(env, {"notes": [], "threads": [
        {"id": "disc1", "notes": [{"id": 900, "body": body, "position": {"new_line": 42}}]}
    ]})

    result = _run_inline(env, body)

    assert _writes(env) == [], "must not repost an identical finding"
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_inline_posts_once_when_write_lands_but_response_reports_failure(tmp_path: Path) -> None:
    """Trap 2: the POST landed but glab exited non-zero. The re-list must
    detect the landed thread instead of re-POSTing a duplicate."""
    env = _make_fake_glab(tmp_path, {"post_lands_but_reports_failure": True})

    result = _run_inline(env, "**[HIGH]** something is wrong")

    assert len(_writes(env)) == 1, f"expected exactly one POST, got {_writes(env)}"
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_inline_exits_2_when_post_never_lands(tmp_path: Path) -> None:
    """Genuine hard failure: both attempts fail and nothing lands."""
    env = _make_fake_glab(tmp_path, {"post_fails": True})

    result = _run_inline(env, "**[HIGH]** something is wrong")

    assert len(_writes(env)) == 2, "one retry after the re-list finds nothing, then stop"
    assert result.returncode == 2


@pytest.mark.integration
def test_inline_removes_its_own_note_when_the_anchor_is_rejected(tmp_path: Path) -> None:
    """A NOPOS post leaves a stray general note; the caller reposts on a
    corrected line, so the stray must be deleted rather than left behind."""
    env = _make_fake_glab(tmp_path, {"no_anchor": True})

    result = _run_inline(env, "**[MEDIUM]** anchored nowhere")

    assert len(_writes(env)) == 1
    assert len(_writes(env, "DELETE")) == 1, "unanchored note must be deleted"
    assert result.returncode == 1


@pytest.mark.integration
def test_inline_failure_reports_the_post_error_not_an_empty_string(tmp_path: Path) -> None:
    """The re-list between attempts must not overwrite the POST's stderr."""
    env = _make_fake_glab(tmp_path, {"post_fails": True})

    result = _run_inline(env, "**[HIGH]** something is wrong")

    assert "Unauthenticated" in result.stderr, result.stderr


# ── post-inline.sh: anchor resolved from the diff, before any write ─────────


@pytest.mark.integration
def test_inline_refuses_a_line_that_is_not_in_the_diff_without_posting(tmp_path: Path) -> None:
    """The old flow posted, saw the anchor rejected, then deleted — which still
    notified every MR participant. An unpostable line must cost zero writes."""
    env = _make_fake_glab(tmp_path, {})

    result = _run_inline(env, "**[HIGH]** wrong line", line="999")

    assert _writes(env) == [], "must not post a comment it would have to delete"
    assert _writes(env, "DELETE") == []
    assert result.returncode == 2
    assert "not a postable line" in result.stderr


@pytest.mark.integration
def test_inline_supplies_old_line_for_a_context_line(tmp_path: Path) -> None:
    """A context line silently un-anchors without old_line, and the caller has no
    way to know it needed one. The script reads it off the diff itself."""
    env = _make_fake_glab(tmp_path, {})

    result = _run_inline(env, "**[MEDIUM]** context finding", line="41")

    position = _writes(env)[0]["body"]["position"]
    assert position["new_line"] == 41
    assert position["old_line"] == 41
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_inline_omits_old_line_for_an_added_line(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {})

    _run_inline(env, "**[HIGH]** added-line finding", line="42")

    assert "old_line" not in _writes(env)[0]["body"]["position"]


@pytest.mark.integration
def test_inline_fails_closed_when_the_diff_cannot_be_read(tmp_path: Path) -> None:
    """Unknown anchor means unknown blast radius — refuse rather than guess."""
    env = _make_fake_glab(tmp_path, {"diffs_fail": True})

    result = _run_inline(env, "**[HIGH]** something is wrong")

    assert _writes(env) == []
    assert result.returncode == 2


@pytest.mark.integration
def test_inline_sends_start_sha_when_it_differs_from_base_sha(tmp_path: Path) -> None:
    env = _make_fake_glab(tmp_path, {"start_sha": "s" * 40})

    _run_inline(env, "**[HIGH]** something is wrong")

    position = _writes(env)[0]["body"]["position"]
    assert position["start_sha"] == "s" * 40
    assert position["base_sha"] == BASE_SHA


# ── post-inline.sh: the previous run's unanchored note ──────────────────────

STALE_BODY = "**[HIGH]** something is wrong"
STALE_NOTE = {"id": 900, "body": STALE_BODY, "position": None}


@pytest.mark.integration
def test_inline_keeps_the_earlier_unanchored_note_until_the_replacement_lands(
    tmp_path: Path,
) -> None:
    """Deleting first and posting second erases the finding outright when the
    POST fails — the MR ends up with no record of it at all."""
    env = _make_fake_glab(tmp_path, {"post_fails": True})
    _seed_state(env, {"notes": [], "threads": [{"id": "disc900", "notes": [STALE_NOTE]}]})

    result = _run_inline(env, STALE_BODY)

    assert _writes(env, "DELETE") == [], "the finding must stay visible when the repost fails"
    assert result.returncode == 2


@pytest.mark.integration
def test_inline_removes_the_earlier_unanchored_note_once_the_replacement_lands(
    tmp_path: Path,
) -> None:
    env = _make_fake_glab(tmp_path, {})
    _seed_state(env, {"notes": [], "threads": [{"id": "disc900", "notes": [STALE_NOTE]}]})

    result = _run_inline(env, STALE_BODY)

    assert len(_writes(env)) == 1, "the anchored replacement is posted exactly once"
    deletes = _writes(env, "DELETE")
    assert len(deletes) == 1 and deletes[0]["url"].endswith("/notes/900")
    assert result.returncode == 0, result.stderr
