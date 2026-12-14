"""Worktree harness provisioning.

`.claude/` is gitignored on purpose, so `git worktree add` yields a worktree with
no hooks, no skills and no statusLine — and Claude Code silently falls back to
whatever user-level statusLine exists, which is why the loss went unnoticed for
months. Two layers cover it: a post-checkout hook that provisions automatically,
and `devkit-worktree.sh` for repos where a hook manager owns the hooks directory.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
HOOKS_DIR = REPO_ROOT / "harness" / "common" / "hooks"
BIN_DIR = REPO_ROOT / "harness" / "common" / "bin"
MARKER = "DEVKIT-POST-CHECKOUT-V1"


def init_repo(path: Path) -> None:
    """A git repo with one commit — the minimum `git worktree add` accepts."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "."], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=path, check=True)
    (path / "README.md").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=path, check=True)


def install_harness(project: Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    return result


def add_worktree(project: Path, path: Path, branch: str) -> None:
    """Create a worktree with git hooks ACTIVE (post-checkout provisions it)."""
    subprocess.run(
        ["git", "worktree", "add", str(path), "-b", branch, "-q"],
        cwd=project,
        check=True,
    )


def add_worktree_unprovisioned(project: Path, path: Path, branch: str) -> None:
    """Create a worktree with hooks disabled — the pre-fix behaviour.

    Pointing core.hooksPath at a nonexistent directory suppresses every hook, so
    this reproduces exactly what a plain `git worktree add` did before the fix.
    """
    subprocess.run(
        [
            "git",
            "-c",
            f"core.hooksPath={path.parent / 'no-such-hooks'}",
            "worktree",
            "add",
            str(path),
            "-b",
            branch,
            "-q",
        ],
        cwd=project,
        check=True,
    )
    assert not (path / ".claude").exists(), (
        "git worktree add must NOT carry .claude/ on its own — it is gitignored. "
        "If this fails, the gitignore policy changed and this whole fix may be redundant."
    )


def run_helper(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(project / ".claude" / "bin" / "devkit-worktree.sh"), *args],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )


def run_nudge(project_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(HOOKS_DIR / "worktree-harness-nudge.sh")],
        input="",
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)},
    )


def assert_harness_complete(worktree: Path) -> None:
    statusline = worktree / ".claude" / "bin" / "devkit-statusline.sh"
    secret_hook = worktree / ".claude" / "hooks" / "pre-commit-security.sh"

    assert statusline.exists() and os.access(statusline, os.X_OK)
    assert secret_hook.exists() and os.access(secret_hook, os.X_OK)
    assert (worktree / ".claude" / "settings.local.json").exists()
    assert (worktree / ".claude" / "devkit-plan.json").exists()
    assert list((worktree / ".claude" / "skills").iterdir()), "skills must come across"

    # Exclusions: worktrees/ would recurse, .devkit/ is per-worktree state.
    assert not (worktree / ".claude" / "worktrees").exists()
    assert not (worktree / ".claude" / ".devkit").exists()


# ── The automatic layer: post-checkout ─────────────────────────────


@pytest.mark.integration
def test_install_writes_post_checkout_hook(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)

    hook = project / ".git" / "hooks" / "post-checkout"
    assert hook.exists() and os.access(hook, os.X_OK)
    assert MARKER in hook.read_text()


@pytest.mark.integration
def test_worktree_add_auto_provisions_the_harness(tmp_path: Path) -> None:
    """The class-killer: git runs post-checkout after `git worktree add`, with cwd
    set to the new worktree, so it is provisioned before any session opens."""
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)

    worktree = tmp_path / "auto-wt"
    add_worktree(project, worktree, "feature")

    assert_harness_complete(worktree)


@pytest.mark.integration
def test_post_checkout_does_not_clobber_an_existing_harness(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)

    worktree = tmp_path / "auto-wt"
    add_worktree(project, worktree, "feature")
    sentinel = worktree / ".claude" / "engineer-local-note.txt"
    sentinel.write_text("do not lose me")

    # A later checkout inside the worktree re-fires the hook.
    subprocess.run(["git", "checkout", "-q", "-b", "second"], cwd=worktree, check=True)

    assert sentinel.read_text() == "do not lose me"


@pytest.mark.integration
def test_install_skips_a_tracked_hooks_directory(tmp_path: Path) -> None:
    """husky sets core.hooksPath=.husky, and .husky is git-tracked. Writing there
    would create a committable diff that runs for teammates and in CI."""
    project = tmp_path / "repo"
    init_repo(project)

    husky = project / ".husky"
    husky.mkdir()
    (husky / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
    subprocess.run(["git", "add", ".husky"], cwd=project, check=True)
    subprocess.run(["git", "commit", "-qm", "add husky"], cwd=project, check=True)
    subprocess.run(["git", "config", "core.hooksPath", ".husky"], cwd=project, check=True)

    result = install_harness(project)

    assert "is git-tracked" in result.stdout
    assert "devkit-worktree.sh add" in result.stdout
    assert not (husky / "post-checkout").exists(), "must not write into a tracked hooks dir"


@pytest.mark.integration
def test_install_chains_into_a_foreign_post_checkout_hook(tmp_path: Path) -> None:
    """pre-commit generates a post-checkout hook, so any repo using it never got the automatic layer.
    The hooks dir is untracked, so we may write there: install our logic beside the foreign hook and call it from the top."""
    project = tmp_path / "repo"
    init_repo(project)
    hook = project / ".git" / "hooks" / "post-checkout"
    hook.write_text("#!/bin/sh\necho someone-elses-hook\n")
    hook.chmod(0o755)

    result = install_harness(project)
    body = hook.read_text()

    assert "chained into" in result.stdout
    assert "echo someone-elses-hook" in body, "the foreign hook's own work must survive"
    assert "DEVKIT-CHAIN-V1" in body
    assert body.index("DEVKIT-CHAIN-V1") < body.index("echo someone-elses-hook"), (
        "the chain must run BEFORE the existing body — a hook ending in `exec` "
        "never reaches anything appended after it"
    )
    chained = project / ".git" / "hooks" / "devkit-post-checkout"
    assert chained.exists() and os.access(chained, os.X_OK)
    assert os.access(hook, os.X_OK), "chaining must not drop the executable bit"


@pytest.mark.integration
def test_chained_hook_provisions_when_the_foreign_hook_ends_in_exec(tmp_path: Path) -> None:
    """The exact shape pre-commit generates: the body ends in `exec`, replacing the
    shell process. Anything appended after it is dead code, so a bottom-appended
    call provisions nothing and the worktree stays bare with no sign of a skip."""
    project = tmp_path / "repo"
    init_repo(project)
    hook = project / ".git" / "hooks" / "post-checkout"
    hook.write_text('#!/bin/sh\nexec /bin/echo pre-commit-would-take-over "$@"\n')
    hook.chmod(0o755)
    install_harness(project)

    worktree = tmp_path / "wt"
    add_worktree(project, worktree, "feature")

    assert_harness_complete(worktree)


@pytest.mark.integration
def test_install_chain_is_idempotent(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    hook = project / ".git" / "hooks" / "post-checkout"
    hook.write_text("#!/bin/sh\necho someone-elses-hook\n")
    hook.chmod(0o755)

    install_harness(project)
    result = install_harness(project)

    assert hook.read_text().count("DEVKIT-CHAIN-V1") == 1
    assert "chain already in place" in result.stdout


@pytest.mark.integration
def test_install_heals_worktrees_created_before_the_hook(tmp_path: Path) -> None:
    """Worktrees that predate the fix (this repo had a 2-month-old one) are swept
    on the next install rather than left silently bare."""
    project = tmp_path / "repo"
    init_repo(project)
    stale = tmp_path / "stale-wt"
    add_worktree_unprovisioned(project, stale, "stale")

    result = install_harness(project)

    assert "pre-existing worktree" in result.stdout
    assert_harness_complete(stale)


# ── The manual layer: devkit-worktree.sh ───────────────────────────


@pytest.mark.integration
def test_worktree_sync_restores_harness(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)

    worktree = tmp_path / "bare-wt"
    add_worktree_unprovisioned(project, worktree, "feature")

    result = run_helper(project, "sync", str(worktree))
    assert result.returncode == 0, f"sync failed:\n{result.stdout}\n{result.stderr}"

    assert_harness_complete(worktree)


@pytest.mark.integration
def test_worktree_add_creates_and_syncs_in_one_step(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)

    worktree = tmp_path / "provisioned-wt"
    result = run_helper(project, "add", str(worktree), "-b", "feature")

    assert result.returncode == 0, f"add failed:\n{result.stdout}\n{result.stderr}"
    assert_harness_complete(worktree)


@pytest.mark.integration
def test_worktree_status_exits_nonzero_while_a_worktree_is_bare(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)

    worktree = tmp_path / "bare-wt"
    add_worktree_unprovisioned(project, worktree, "feature")

    bare = run_helper(project, "status")
    assert bare.returncode == 1
    assert "MISSING" in bare.stdout

    run_helper(project, "sync", str(worktree))

    healed = run_helper(project, "status")
    assert healed.returncode == 0
    assert "MISSING" not in healed.stdout


@pytest.mark.integration
def test_worktree_sync_refuses_when_main_has_no_harness(tmp_path: Path) -> None:
    """Never invent a harness — say where it was supposed to come from."""
    project = tmp_path / "repo"
    init_repo(project)
    worktree = tmp_path / "bare-wt"
    subprocess.run(
        ["git", "worktree", "add", str(worktree), "-b", "feature", "-q"],
        cwd=project,
        check=True,
    )

    result = subprocess.run(
        ["bash", str(BIN_DIR / "devkit-worktree.sh"), "sync", str(worktree)],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "no harness to copy" in result.stderr
    assert not (worktree / ".claude").exists()


# ── The report layer: SessionStart nudge ───────────────────────────


@pytest.mark.integration
def test_nudge_reports_bare_worktree(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)
    add_worktree_unprovisioned(project, tmp_path / "bare-wt", "feature")

    result = run_nudge(project)

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert payload["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "bare-wt" in context
    assert "devkit-worktree.sh sync" in context


@pytest.mark.integration
def test_nudge_ignores_worktrees_whose_directory_is_gone(tmp_path: Path) -> None:
    """git keeps listing a worktree until it is pruned. A path that no longer
    exists has nothing to provision, so reporting it as harness-less sends the
    engineer to `sync` a directory that cannot be synced."""
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)
    deleted = tmp_path / "deleted-wt"
    add_worktree_unprovisioned(project, deleted, "feature")
    shutil.rmtree(deleted)

    result = run_nudge(project)

    assert result.returncode == 0
    assert result.stdout.strip() == "", f"pruned worktree must not nudge, got: {result.stdout}"


@pytest.mark.integration
def test_worktree_status_reports_pruned_worktrees_as_stale(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)
    deleted = tmp_path / "deleted-wt"
    add_worktree_unprovisioned(project, deleted, "feature")
    shutil.rmtree(deleted)

    result = run_helper(project, "status")

    assert result.returncode == 0, "a pruned worktree is not a missing harness"
    assert "stale" in result.stdout
    assert "git worktree prune" in result.stdout
    assert "MISSING" not in result.stdout


@pytest.mark.integration
def test_nudge_silent_when_every_worktree_has_the_harness(tmp_path: Path) -> None:
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)
    add_worktree(project, tmp_path / "provisioned-wt", "feature")

    result = run_nudge(project)

    assert result.returncode == 0
    assert result.stdout.strip() == "", f"expected no nudge, got: {result.stdout}"


@pytest.mark.integration
def test_nudge_respects_disabled_config(tmp_path: Path) -> None:
    """jq's `//` treats false as empty, so `.enabled // true` can never be switched
    off. The hook must test for an explicit false."""
    project = tmp_path / "repo"
    init_repo(project)
    install_harness(project)
    add_worktree_unprovisioned(project, tmp_path / "bare-wt", "feature")

    plan_path = project / ".claude" / "devkit-plan.json"
    plan = json.loads(plan_path.read_text())
    plan["worktree_check"] = {"enabled": False}
    plan_path.write_text(json.dumps(plan))

    result = run_nudge(project)

    assert result.returncode == 0
    assert result.stdout.strip() == ""


# ── The property every layer relies on ─────────────────────────────


@pytest.mark.integration
def test_statusline_renders_without_project_harness(tmp_path: Path) -> None:
    """The statusline script is location-independent: it reads everything from
    stdin and falls back to built-in budgets. A future edit must not add a hard
    dependency on project-local files.
    """
    bare_project = tmp_path / "harness-less-project"
    bare_project.mkdir()

    payload = {
        "session_id": "test-session",
        "cwd": str(bare_project),
        "workspace": {"current_dir": str(bare_project), "project_dir": str(bare_project)},
        "model": {"display_name": "Opus 5", "id": "claude-opus-5"},
        "context_window": {"context_window_size": 200000, "used_percentage": 10},
    }

    result = subprocess.run(
        ["bash", str(BIN_DIR / "devkit-statusline.sh")],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "DEVKIT_STATUSLINE_ANIMATE": "0", "HOME": str(tmp_path)},
    )

    assert result.returncode == 0, f"statusline failed:\n{result.stderr}"
    assert result.stdout.strip(), "statusline produced no output"
    assert bare_project.name in result.stdout
