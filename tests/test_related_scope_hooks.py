"""Related-only test + lint scoping for projects marked in devkit-plan.json.

Covers `devkit_project()` (harness/common/hooks/_lib.sh), the related-only
branch of pre-push-tests.sh, the lint-changed.sh commit gate, and the
`"project"` marker install.sh writes.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
HOOKS_DIR = REPO_ROOT / "harness" / "common" / "hooks"
MINIMAL_PATH = "/usr/bin:/bin"


# ── Fixtures / helpers ────────────────────────────────────────────


def init_repo(project_dir: Path) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main", str(project_dir)], check=True)
    for key, value in (("user.email", "devkit@example.com"), ("user.name", "devkit")):
        subprocess.run(["git", "-C", str(project_dir), "config", key, value], check=True)


def git(project_dir: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(project_dir), *args], check=True, capture_output=True)


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_plan(project_dir: Path, plan: dict[str, object]) -> None:
    write(project_dir / ".claude" / "devkit-plan.json", json.dumps(plan))


def fake_bin(tmp_path: Path, names: list[str]) -> tuple[Path, Path]:
    """Create stub executables that record their argv and honour a forced exit code.

    Returns (bin_dir, capture_file). The capture file only exists if a stub ran.
    """
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir(exist_ok=True)
    capture = tmp_path / "capture.txt"
    for name in names:
        stub = bin_dir / name
        stub.write_text(
            "#!/bin/sh\n"
            f'printf "%s\\n" "$*" >> "{capture}"\n'
            'exit "${DEVKIT_TEST_EXIT:-0}"\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)
    return bin_dir, capture


def run_hook(
    hook: str,
    command: str,
    project_dir: Path,
    *,
    path: str,
    home: Path,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": path,
        "HOME": str(home),
        "CLAUDE_PROJECT_DIR": str(project_dir),
        "HOOK_LOG_FILE": str(home / "hook-log.jsonl"),
    }
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(HOOKS_DIR / hook)],
        input=json.dumps({"tool_input": {"command": command}}),
        text=True,
        capture_output=True,
        check=False,
        cwd=str(project_dir),
        env=env,
    )


# ── devkit_project() ──────────────────────────────────────────────


def read_devkit_project(project_dir: Path, *, path: str = MINIMAL_PATH) -> subprocess.CompletedProcess[str]:
    # Absolute bash: the no-jq case runs with a PATH that resolves nothing.
    return subprocess.run(
        ["/bin/bash", "-c", f'. "{HOOKS_DIR / "_lib.sh"}"; devkit_project'],
        text=True,
        capture_output=True,
        check=False,
        env={"PATH": path, "HOME": str(project_dir), "CLAUDE_PROJECT_DIR": str(project_dir)},
    )


@pytest.mark.integration
def test_devkit_project_reads_marker_from_plan(tmp_path: Path) -> None:
    write_plan(tmp_path, {"project": "acme"})

    result = read_devkit_project(tmp_path)

    assert result.returncode == 0
    assert result.stdout.strip() == "acme"


@pytest.mark.integration
def test_devkit_project_is_empty_without_marker(tmp_path: Path) -> None:
    write_plan(tmp_path, {"session_tokens": 1})

    result = read_devkit_project(tmp_path)

    assert result.returncode == 0
    assert result.stdout.strip() == ""


@pytest.mark.integration
def test_devkit_project_is_empty_without_plan_file(tmp_path: Path) -> None:
    result = read_devkit_project(tmp_path)

    assert result.returncode == 0
    assert result.stdout.strip() == ""


@pytest.mark.integration
def test_devkit_project_is_empty_without_jq(tmp_path: Path) -> None:
    write_plan(tmp_path, {"project": "acme"})
    empty_bin = tmp_path / "emptybin"
    empty_bin.mkdir()

    result = read_devkit_project(tmp_path, path=str(empty_bin))

    assert result.returncode == 0
    assert result.stdout.strip() == ""


# ── pre-push-tests.sh ─────────────────────────────────────────────


def make_node_repo(project_dir: Path, scripts: dict[str, str]) -> None:
    init_repo(project_dir)
    write(project_dir / "package.json", json.dumps({"name": "app", "scripts": scripts}))
    write(project_dir / "yarn.lock", "")
    write(project_dir / "README.md", "docs\n")
    write(project_dir / "src" / "widget.ts", "export const widget = 1;\n")
    git(project_dir, "add", "-A")
    git(project_dir, "commit", "-q", "-m", "chore: base")


RELATED_SCRIPTS = {
    "test": "jest",
    "test:related": "jest --findRelatedTests --passWithNoTests",
}


@pytest.mark.integration
def test_prepush_runs_related_tests_for_changed_sources(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_node_repo(project, RELATED_SCRIPTS)
    write_plan(project, {"project": "acme"})
    write(project / "src" / "widget.ts", "export const widget = 2;\n")
    write(project / "src" / "extra.tsx", "export const extra = 3;\n")
    git(project, "add", "src/extra.tsx")

    bin_dir, capture = fake_bin(tmp_path, ["yarn"])
    result = run_hook(
        "pre-push-tests.sh",
        "git push origin HEAD",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    assert '"deny"' not in result.stdout
    invocation = capture.read_text().strip()
    assert invocation == "--silent test:related src/extra.tsx src/widget.ts"
    assert "test:related" in result.stderr


@pytest.mark.integration
def test_prepush_skips_suite_when_only_docs_changed(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_node_repo(project, RELATED_SCRIPTS)
    write_plan(project, {"project": "acme"})
    write(project / "README.md", "docs updated\n")

    bin_dir, capture = fake_bin(tmp_path, ["yarn"])
    result = run_hook(
        "pre-push-tests.sh",
        "git push origin HEAD",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert not capture.exists(), f"test runner should not have run: {capture.read_text()}"
    assert "nothing to test" in result.stderr


@pytest.mark.integration
def test_prepush_blocks_when_related_tests_fail(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_node_repo(project, RELATED_SCRIPTS)
    write_plan(project, {"project": "acme"})
    write(project / "src" / "widget.ts", "export const widget = 2;\n")

    bin_dir, _ = fake_bin(tmp_path, ["yarn"])
    result = run_hook(
        "pre-push-tests.sh",
        "git push origin HEAD",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
        extra_env={"DEVKIT_TEST_EXIT": "1"},
    )

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "test:related" in payload["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.integration
def test_prepush_runs_full_suite_for_unmarked_repo(tmp_path: Path) -> None:
    project = tmp_path / "other"
    project.mkdir()
    make_node_repo(project, {"test": "jest"})
    write(project / "src" / "widget.ts", "export const widget = 2;\n")

    bin_dir, capture = fake_bin(tmp_path, ["yarn"])
    result = run_hook(
        "pre-push-tests.sh",
        "git push origin HEAD",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert capture.read_text().strip() == "--silent test"


@pytest.mark.integration
def test_prepush_falls_back_to_full_suite_without_related_script(tmp_path: Path) -> None:
    """The marker alone can't scope anything — a repo with no `test:related` is unchanged."""
    project = tmp_path / "acme"
    project.mkdir()
    make_node_repo(project, {"test": "jest"})
    write_plan(project, {"project": "acme"})
    write(project / "src" / "widget.ts", "export const widget = 2;\n")

    bin_dir, capture = fake_bin(tmp_path, ["yarn"])
    result = run_hook(
        "pre-push-tests.sh",
        "git push origin HEAD",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert capture.read_text().strip() == "--silent test"


# ── lint-changed.sh ───────────────────────────────────────────────


def make_lint_repo(project_dir: Path) -> None:
    init_repo(project_dir)
    write(project_dir / "package.json", json.dumps({"name": "app", "scripts": {"lint": "eslint ."}}))
    write(project_dir / "README.md", "docs\n")
    git(project_dir, "add", "-A")
    git(project_dir, "commit", "-q", "-m", "chore: base")
    write_plan(project_dir, {"project": "acme"})


@pytest.mark.integration
def test_lint_changed_lints_only_staged_sources(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_lint_repo(project)
    write(project / "src" / "a.ts", "export const a = 1;\n")
    write(project / "src" / "b.tsx", "export const b = 2;\n")
    write(project / "notes.md", "unstaged\n")
    git(project, "add", "src/a.ts", "src/b.tsx")

    bin_dir, capture = fake_bin(tmp_path, ["npx"])
    result = run_hook(
        "lint-changed.sh",
        "git commit -m 'feat: add'",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == ""
    assert capture.read_text().strip() == "eslint src/a.ts src/b.tsx --max-warnings 0"


@pytest.mark.integration
def test_lint_changed_blocks_commit_on_eslint_errors(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_lint_repo(project)
    write(project / "src" / "a.ts", "export const a = 1;\n")
    git(project, "add", "src/a.ts")

    bin_dir, _ = fake_bin(tmp_path, ["npx"])
    result = run_hook(
        "lint-changed.sh",
        "git commit -m 'feat: add'",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
        extra_env={"DEVKIT_TEST_EXIT": "1"},
    )

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "ESLint failed on staged files" in payload["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.integration
def test_lint_changed_allows_when_no_js_or_ts_staged(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_lint_repo(project)
    write(project / "docs" / "guide.md", "docs\n")
    git(project, "add", "docs/guide.md")

    bin_dir, capture = fake_bin(tmp_path, ["npx"])
    result = run_hook(
        "lint-changed.sh",
        "git commit -m 'docs: update'",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert not capture.exists()


@pytest.mark.integration
def test_lint_changed_ignores_repo_without_eslint(tmp_path: Path) -> None:
    project = tmp_path / "other"
    project.mkdir()
    init_repo(project)
    write(project / "package.json", json.dumps({"name": "app", "scripts": {"lint": "ruff check ."}}))
    write(project / "src" / "a.ts", "export const a = 1;\n")
    git(project, "add", "-A")

    bin_dir, capture = fake_bin(tmp_path, ["npx"])
    result = run_hook(
        "lint-changed.sh",
        "git commit -m 'feat: add'",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert not capture.exists()


@pytest.mark.integration
def test_lint_changed_ignores_non_commit_commands(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_lint_repo(project)
    write(project / "src" / "a.ts", "export const a = 1;\n")
    git(project, "add", "src/a.ts")

    bin_dir, capture = fake_bin(tmp_path, ["npx"])
    result = run_hook(
        "lint-changed.sh",
        "git status --short",
        project,
        path=f"{bin_dir}:{MINIMAL_PATH}",
        home=tmp_path,
    )

    assert result.returncode == 0
    assert not capture.exists()


@pytest.mark.integration
@pytest.mark.skipif(
    shutil.which("npx", path=MINIMAL_PATH) is not None,
    reason="npx resolvable from the minimal PATH, so the fail-open branch can't be exercised",
)
def test_lint_changed_fails_open_without_npx(tmp_path: Path) -> None:
    project = tmp_path / "acme"
    project.mkdir()
    make_lint_repo(project)
    write(project / "src" / "a.ts", "export const a = 1;\n")
    git(project, "add", "src/a.ts")

    result = run_hook(
        "lint-changed.sh",
        "git commit -m 'feat: add'",
        project,
        path=MINIMAL_PATH,
        home=tmp_path,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == ""
    assert "can't find 'npx' on PATH" in result.stderr


# ── install.sh project marker ─────────────────────────────────────


def devkit_copy_with_project(tmp_path: Path, name: str) -> Path:
    """Copy the devkit and add a fixture harness/projects/<name>/ layer, so the
    project-skill path is exercised without shipping a real project."""
    dest = tmp_path / "devkit-copy"
    shutil.copytree(
        REPO_ROOT,
        dest,
        ignore=shutil.ignore_patterns(".git", ".pytest_cache", "__pycache__", "node_modules", ".codegraph"),
    )
    skill_dir = dest / "harness" / "projects" / name / "skills" / "new-route-file"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: new-route-file\n"
        "description: Fixture project skill for install.sh tests.\n"
        "metadata:\n"
        "  source: agent-devkit\n"
        "---\n\n"
        "# new-route-file\n"
    )
    return dest


@pytest.mark.integration
def test_install_writes_project_marker_into_plan(tmp_path: Path) -> None:
    target = tmp_path / "acme-app"
    target.mkdir()
    devkit = devkit_copy_with_project(tmp_path, "acme")

    result = subprocess.run(
        ["bash", str(devkit / "install.sh"), "typescript", str(target), "--project", "acme"],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "HOME": str(tmp_path)},
    )

    assert result.returncode == 0, f"install.sh failed:\n{result.stdout}\n{result.stderr}"
    plan = json.loads((target / ".claude" / "devkit-plan.json").read_text())
    assert plan["project"] == "acme"
    assert "git_workflow" in plan, "marker write must not drop the template config"
    assert (target / ".claude" / "hooks" / "lint-changed.sh").exists()


@pytest.mark.integration
def test_install_leaves_plan_unmarked_without_project(tmp_path: Path) -> None:
    target = tmp_path / "plain-app"
    target.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "HOME": str(tmp_path)},
    )

    assert result.returncode == 0, f"install.sh failed:\n{result.stdout}\n{result.stderr}"
    plan = json.loads((target / ".claude" / "devkit-plan.json").read_text())
    assert "project" not in plan
