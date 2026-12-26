import json
import os
import subprocess
from pathlib import Path

import pytest


HOOKS_DIR = Path(__file__).resolve().parents[1] / "harness" / "common" / "hooks"

NOTE_COMMAND = 'glab mr note 42 --repo acme/app --message "**[HIGH]** fix the null guard"'
DISCUSSION_POST = (
    'glab api --method POST --header "Content-Type: application/json" '
    '"projects/acme%2Fapp/merge_requests/42/discussions" --input /tmp/inline.json'
)


def run_hook(
    command: str,
    project_dir: Path,
    session: str = "session-1",
    event: str = "PreToolUse",
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(HOOKS_DIR / "block-pr-comment-spam.sh")],
        input=json.dumps(
            {"tool_input": {"command": command}, "session_id": session, "hook_event_name": event}
        ),
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)},
    )


def run_and_record(
    command: str, project_dir: Path, session: str = "session-1"
) -> subprocess.CompletedProcess[str]:
    """A command that gets past the guard and then actually executes.

    The session ledger is written on PostToolUse, so a test that wants the
    duplicate/cap guards to see a prior post has to play both halves.
    """
    pre = run_hook(command, project_dir, session)
    if "deny" not in pre.stdout:
        run_hook(command, project_dir, session, event="PostToolUse")
    return pre


def write_guard_limit(project_dir: Path, limit: int) -> None:
    claude_dir = project_dir / ".claude"
    claude_dir.mkdir(exist_ok=True)
    (claude_dir / "devkit-plan.json").write_text(json.dumps({"pr_comment_guard": {"limit": limit}}))


@pytest.mark.unit
def test_ignores_non_posting_commands(tmp_path: Path) -> None:
    result = run_hook("git status && ls -la", tmp_path)

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_ignores_reading_mr_discussions(tmp_path: Path) -> None:
    result = run_hook(
        'glab api "projects/acme%2Fapp/merge_requests/42/discussions?per_page=100"', tmp_path
    )

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_allows_first_mr_note(tmp_path: Path) -> None:
    result = run_hook(NOTE_COMMAND, tmp_path)

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_denies_duplicate_posting_command_in_same_session(tmp_path: Path) -> None:
    first = run_and_record(NOTE_COMMAND, tmp_path)
    second = run_hook(NOTE_COMMAND, tmp_path)

    assert "deny" not in first.stdout
    assert '"permissionDecision":"deny"' in second.stdout
    assert "Duplicate PR comment blocked" in second.stdout


@pytest.mark.unit
def test_allows_same_command_in_different_session(tmp_path: Path) -> None:
    run_and_record(NOTE_COMMAND, tmp_path, session="session-1")
    result = run_hook(NOTE_COMMAND, tmp_path, session="session-2")

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_denies_past_per_mr_comment_cap(tmp_path: Path) -> None:
    write_guard_limit(tmp_path, 2)

    first = run_and_record(f"{NOTE_COMMAND} one", tmp_path)
    second = run_and_record(f"{NOTE_COMMAND} two", tmp_path)
    third = run_hook(f"{NOTE_COMMAND} three", tmp_path)

    assert "deny" not in first.stdout
    assert "deny" not in second.stdout
    assert '"permissionDecision":"deny"' in third.stdout
    assert "PR comment cap reached" in third.stdout


@pytest.mark.unit
def test_cap_is_per_mr(tmp_path: Path) -> None:
    write_guard_limit(tmp_path, 1)

    run_and_record("glab mr note 42 --message one", tmp_path)
    other_mr = run_hook("glab mr note 43 --message one", tmp_path)

    assert other_mr.returncode == 0
    assert "deny" not in other_mr.stdout


@pytest.mark.unit
def test_tracks_api_discussion_posts(tmp_path: Path) -> None:
    first = run_and_record(DISCUSSION_POST, tmp_path)
    duplicate = run_hook(DISCUSSION_POST, tmp_path)

    assert "deny" not in first.stdout
    assert '"permissionDecision":"deny"' in duplicate.stdout


@pytest.mark.unit
def test_inline_skip_env_bypasses_guard(tmp_path: Path) -> None:
    run_and_record(NOTE_COMMAND, tmp_path)
    bypassed = run_hook(f"DEVKIT_PR_SPAM_SKIP=1 {NOTE_COMMAND}", tmp_path)

    assert bypassed.returncode == 0
    assert "deny" not in bypassed.stdout


BATCH_POST = 'python3 skills/post-review/scripts/post-review.py "https://git.example.com/g/p/-/merge_requests/42" findings.json'


@pytest.mark.unit
def test_tracks_batch_post_script(tmp_path: Path) -> None:
    first = run_and_record(BATCH_POST, tmp_path)
    duplicate = run_hook(BATCH_POST, tmp_path)

    assert "deny" not in first.stdout
    assert '"permissionDecision":"deny"' in duplicate.stdout


@pytest.mark.unit
def test_batch_dry_run_is_not_tracked(tmp_path: Path) -> None:
    first = run_and_record(f"{BATCH_POST} --dry-run", tmp_path)
    second = run_and_record(f"{BATCH_POST} --dry-run", tmp_path)

    assert "deny" not in first.stdout
    assert "deny" not in second.stdout


NOTE_DELETE = (
    'glab api --method DELETE '
    '"projects/acme%2Fapp/merge_requests/42/notes/9137"'
)


@pytest.mark.unit
def test_denies_mr_note_deletion(tmp_path: Path) -> None:
    result = run_hook(NOTE_DELETE, tmp_path)

    assert '"permissionDecision":"deny"' in result.stdout
    assert "Deleting PR comments is blocked" in result.stdout


@pytest.mark.unit
def test_denies_curl_discussion_note_deletion(tmp_path: Path) -> None:
    result = run_hook(
        "curl -X DELETE -H 'PRIVATE-TOKEN: x' "
        '"https://git.example.com/api/v4/projects/1/merge_requests/42/discussions/abc/notes/7"',
        tmp_path,
    )

    assert '"permissionDecision":"deny"' in result.stdout


@pytest.mark.unit
def test_denies_issue_note_deletion(tmp_path: Path) -> None:
    result = run_hook(
        'glab api --method DELETE "projects/acme%2Fapp/issues/8/notes/3"', tmp_path
    )

    assert '"permissionDecision":"deny"' in result.stdout


@pytest.mark.unit
def test_allows_editing_note_in_place(tmp_path: Path) -> None:
    result = run_hook(
        'glab api --method PUT "projects/acme%2Fapp/merge_requests/42/notes/9137" '
        '-f body="fixed wording"',
        tmp_path,
    )

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_inline_skip_env_bypasses_deletion_guard(tmp_path: Path) -> None:
    result = run_hook(f"DEVKIT_PR_SPAM_SKIP=1 {NOTE_DELETE}", tmp_path)

    assert result.returncode == 0
    assert "deny" not in result.stdout


# ── the ledger records what RAN, not what was proposed ──────────────────────


@pytest.mark.unit
def test_command_that_never_ran_does_not_block_its_own_retry(tmp_path: Path) -> None:
    """A denied permission prompt or a network error means nothing was posted.
    Recording at PreToolUse would burn the fingerprint anyway and refuse the
    legitimate second attempt."""
    first = run_hook(NOTE_COMMAND, tmp_path)  # PreToolUse only — never executed
    second = run_hook(NOTE_COMMAND, tmp_path)

    assert "deny" not in first.stdout
    assert "deny" not in second.stdout


@pytest.mark.unit
def test_rerun_after_fixing_the_findings_file_is_allowed(tmp_path: Path) -> None:
    """Exit 2 from post-review.py means 'fix findings.json and rerun'. The command
    is byte-identical, so the payload has to be part of the fingerprint."""
    findings = tmp_path / "findings.json"
    findings.write_text(json.dumps([{"severity": "BOGUS", "body": "x"}]))
    command = f'python3 post-review.py "https://git.example.com/g/p/-/merge_requests/42" {findings}'

    first = run_and_record(command, tmp_path)
    findings.write_text(json.dumps([{"severity": "HIGH", "body": "fixed"}]))
    second = run_hook(command, tmp_path)

    assert "deny" not in first.stdout
    assert "deny" not in second.stdout, "a changed payload is not a duplicate"


@pytest.mark.unit
def test_identical_command_and_payload_is_still_a_duplicate(tmp_path: Path) -> None:
    findings = tmp_path / "findings.json"
    findings.write_text(json.dumps([{"severity": "HIGH", "body": "x"}]))
    command = f'python3 post-review.py "https://git.example.com/g/p/-/merge_requests/42" {findings}'

    run_and_record(command, tmp_path)
    duplicate = run_hook(command, tmp_path)

    assert '"permissionDecision":"deny"' in duplicate.stdout


# ── --dry-run is not a blanket exemption ────────────────────────────────────


@pytest.mark.unit
def test_dry_run_chained_with_a_real_post_is_not_exempt(tmp_path: Path) -> None:
    """SKILL.md shows the dry-run and the real post in one code block, so an agent
    chaining them with && is the expected case — and the whole command used to
    slip past every guard, unrecorded."""
    chained = f"{BATCH_POST} --dry-run && {BATCH_POST}"

    first = run_and_record(chained, tmp_path)
    duplicate = run_hook(chained, tmp_path)

    assert "deny" not in first.stdout
    assert '"permissionDecision":"deny"' in duplicate.stdout, "the real post must be tracked"


@pytest.mark.unit
def test_dry_run_does_not_smuggle_a_post_past_the_cap(tmp_path: Path) -> None:
    write_guard_limit(tmp_path, 1)

    run_and_record(BATCH_POST, tmp_path)
    smuggled = run_hook(f"echo --dry-run; {BATCH_POST}", tmp_path)

    assert '"permissionDecision":"deny"' in smuggled.stdout


# ── the per-MR cap has to know which MR ─────────────────────────────────────

REPLY_RESOLVE = (
    'bash "$DIR/skills/reverify/scripts/reply-resolve.sh" '
    'https://gitlab.example.com/acme/app/-/merge_requests/100 disc1 "verified fixed" resolve'
)
POST_INLINE = (
    'bash "$DIR/skills/post-review/scripts/post-inline.sh" '
    'https://gitlab.example.com/acme/app/-/merge_requests/200 src/a.ts 42 "**[HIGH]** guard this"'
)


@pytest.mark.unit
def test_helper_scripts_are_bucketed_by_their_pr_number(tmp_path: Path) -> None:
    """Both helpers take the PR URL. Failing to read its number lumped every PR
    into one 'unknown' bucket, so filling PR 100 refused PR 200."""
    write_guard_limit(tmp_path, 2)

    run_and_record(REPLY_RESOLVE, tmp_path)
    run_and_record(f"{REPLY_RESOLVE} # second", tmp_path)
    other_mr = run_hook(POST_INLINE, tmp_path)

    assert "deny" not in other_mr.stdout, "PR 200 must have its own budget"


@pytest.mark.unit
def test_helper_script_cap_still_applies_within_one_mr(tmp_path: Path) -> None:
    write_guard_limit(tmp_path, 2)

    run_and_record(REPLY_RESOLVE, tmp_path)
    run_and_record(f"{REPLY_RESOLVE} # second", tmp_path)
    third = run_hook(f"{REPLY_RESOLVE} # third", tmp_path)

    assert '"permissionDecision":"deny"' in third.stdout
    assert "PR 100" in third.stdout


HELPER_PATH = "harness/common/skills/reverify/scripts/reply-resolve.sh"


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    [
        f"git diff -- {HELPER_PATH}",
        f"cat {HELPER_PATH}",
        f"sed -n '1,40p' {HELPER_PATH}",
        f"grep -n resolved {HELPER_PATH}",
        f"bash -n {HELPER_PATH}",
        f"shellcheck {HELPER_PATH}",
    ],
)
def test_read_only_commands_naming_a_helper_are_not_posts(
    tmp_path: Path, command: str
) -> None:
    """Reading a helper is not calling it. Classifying `git diff -- <helper>` as a
    post burned the MR budget and blocked inspecting the script mid-debug."""
    first = run_and_record(command, tmp_path)
    ledger = tmp_path / ".claude" / ".devkit" / "pr-comment-guard.jsonl"

    again = run_hook(command, tmp_path)

    assert "deny" not in first.stdout, first.stdout
    assert not (ledger.exists() and ledger.read_text().strip()), "must not be ledgered"
    assert "deny" not in again.stdout, "a re-read must not read as a duplicate post"


@pytest.mark.unit
def test_chained_read_then_post_is_still_a_post(tmp_path: Path) -> None:
    """The read-only exemption must not launder a chained real post."""
    write_guard_limit(tmp_path, 1)
    run_and_record(REPLY_RESOLVE, tmp_path)

    result = run_hook(f"cat notes.md && {REPLY_RESOLVE}", tmp_path)

    assert '"permissionDecision":"deny"' in result.stdout


# -- GitHub and Bitbucket comment posts --------------------------------------

GH_COMMENT = 'gh pr comment 7 --body "**[HIGH]** fix"'
GH_API_INLINE = 'gh api --method POST repos/acme/app/pulls/7/comments --input /tmp/c.json'
BB_CURL = (
    "curl -s -X POST -H 'Content-Type: application/json' "
    "https://api.bitbucket.org/2.0/repositories/team/svc/pullrequests/3/comments -d '{}'"
)
FORGE_CLI = '.claude/bin/devkit-forge comment https://github.com/acme/app/pull/7 "summary"'


@pytest.mark.unit
@pytest.mark.parametrize("command", [GH_COMMENT, GH_API_INLINE, BB_CURL, FORGE_CLI])
def test_duplicate_guard_covers_every_forge(tmp_path: Path, command: str) -> None:
    first = run_and_record(command, tmp_path)
    second = run_hook(command, tmp_path)

    assert "deny" not in first.stdout
    assert '"permissionDecision":"deny"' in second.stdout


@pytest.mark.unit
def test_cap_buckets_github_and_bitbucket_by_pr_number(tmp_path: Path) -> None:
    write_guard_limit(tmp_path, 1)
    run_and_record(GH_COMMENT, tmp_path)

    other = run_hook('gh pr comment 8 --body "x"', tmp_path)
    same = run_hook('gh pr comment 7 --body "y"', tmp_path)

    assert "deny" not in other.stdout
    assert "PR 7" in same.stdout


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    [
        "gh api --method DELETE repos/acme/app/pulls/comments/55",
        "gh api -X DELETE repos/acme/app/issues/comments/56",
        "curl -X DELETE https://api.bitbucket.org/2.0/repositories/team/svc/pullrequests/3/comments/9",
    ],
)
def test_comment_deletion_is_blocked_on_every_forge(tmp_path: Path, command: str) -> None:
    result = run_hook(command, tmp_path)
    assert '"permissionDecision":"deny"' in result.stdout


@pytest.mark.unit
def test_reading_threads_is_not_a_post(tmp_path: Path) -> None:
    command = ".claude/bin/devkit-forge threads https://bitbucket.org/team/svc/pull-requests/3"
    run_and_record(command, tmp_path)
    assert "deny" not in run_hook(command, tmp_path).stdout
