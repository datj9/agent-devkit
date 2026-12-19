"""Forge-neutral hook matching: PR creation on GitHub, GitLab and Bitbucket,
and the protected-branch push guard driven by .devkit/config.json."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parents[1] / "harness" / "common" / "hooks"


def run_hook(hook: str, command: str, project_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(HOOKS_DIR / hook)],
        input=json.dumps({"tool_input": {"command": command}}),
        text=True,
        capture_output=True,
        check=False,
        cwd=project_dir,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)},
    )


def denied(result: subprocess.CompletedProcess[str]) -> bool:
    return '"permissionDecision":"deny"' in result.stdout.replace(" ", "")


BB_CREATE = (
    "curl -s -X POST -H 'Content-Type: application/json' "
    "https://api.bitbucket.org/2.0/repositories/team/svc/pullrequests "
    "-d '{\"title\": \"x\", \"source\": {\"branch\": {\"name\": \"feat/a\"}}%s}'"
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("command", "blocked", "missing"),
    [
        ('gh pr create --title "x" --assignee @me --reviewer alice', False, ""),
        ('gh pr create --title "x" -a @me -r alice,bob', False, ""),
        ('gh pr create --title "x" --assignee @me', True, "reviewer"),
        ('gh pr create --title "x"', True, "assignee and reviewer"),
        ("gh pr create --web", False, ""),
        ('glab mr create --title "x" --assignee @me --reviewer alice', False, ""),
        ('glab mr create --title "x" --assignee @me', True, "reviewer"),
        (BB_CREATE % ', "reviewers": [{"uuid": "{u1}"}]', False, ""),
        (BB_CREATE % "", True, "reviewer"),
    ],
)
def test_pr_create_requires_ownership_on_every_forge(
    tmp_path: Path, command: str, blocked: bool, missing: str
) -> None:
    result = run_hook("validate-pr-create.sh", command, tmp_path)

    assert result.returncode == 0
    assert denied(result) is blocked, result.stdout
    if missing:
        assert f"missing: {missing}" in result.stdout


@pytest.mark.unit
def test_pr_create_ignores_bitbucket_comment_posts_and_unrelated_commands(tmp_path: Path) -> None:
    comment = (
        "curl -X POST https://api.bitbucket.org/2.0/repositories/team/svc/pullrequests/3/comments "
        "-d '{\"content\": {\"raw\": \"x\"}}'"
    )
    assert not denied(run_hook("validate-pr-create.sh", comment, tmp_path))
    assert run_hook("validate-pr-create.sh", "gh pr list && glab mr list", tmp_path).stdout == ""


@pytest.mark.unit
def test_pr_create_fix_hint_names_the_right_forge(tmp_path: Path) -> None:
    gh = run_hook("validate-pr-create.sh", 'gh pr create --title "x"', tmp_path)
    bb = run_hook("validate-pr-create.sh", BB_CREATE % "", tmp_path)

    assert "Fix with gh" in gh.stdout and "glab" not in gh.stdout
    assert "reviewers" in bb.stdout and "Fix with gh" not in bb.stdout


def _repo_on(tmp_path: Path, branch: str) -> Path:
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "-b", branch, str(repo)], check=True)
    return repo


@pytest.mark.unit
@pytest.mark.parametrize(("target", "blocked"), [("main", True), ("master", True), ("develop", False), ("feat/x", False)])
def test_protected_push_defaults_to_main_and_master(tmp_path: Path, target: str, blocked: bool) -> None:
    repo = _repo_on(tmp_path, "feat/x")
    result = run_hook("block-protected-push.sh", f"git push origin {target}", repo)

    assert denied(result) is blocked, result.stdout


@pytest.mark.unit
def test_protected_push_reads_protected_branches_from_config(tmp_path: Path) -> None:
    repo = _repo_on(tmp_path, "feat/x")
    (repo / ".devkit").mkdir()
    (repo / ".devkit" / "config.json").write_text(json.dumps({"protected_branches": ["develop", "release"]}))

    assert denied(run_hook("block-protected-push.sh", "git push origin develop", repo))
    assert not denied(run_hook("block-protected-push.sh", "git push origin main", repo))


@pytest.mark.unit
def test_protected_push_checks_current_branch_and_force(tmp_path: Path) -> None:
    repo = _repo_on(tmp_path, "main")

    assert denied(run_hook("block-protected-push.sh", "git push", repo))
    assert denied(run_hook("block-protected-push.sh", "git push --force origin feat/x", repo))


@pytest.mark.unit
def test_protected_push_message_is_forge_neutral(tmp_path: Path) -> None:
    repo = _repo_on(tmp_path, "feat/x")
    result = run_hook("block-protected-push.sh", "git push origin main", repo)

    assert "GitLab UI" not in result.stdout and "pull request" in result.stdout
