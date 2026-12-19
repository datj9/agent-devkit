import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]

# Directories that are irrelevant to install.sh and expensive/unsafe to copy
# (some, like .codegraph, hold live sockets shutil.copytree cannot copy).
_DEVKIT_COPY_IGNORE = shutil.ignore_patterns(
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".benchmarks",
    ".devkit",
    ".codegraph",
    ".agents",
    ".codex",
    ".cursor",
    ".grok",
    ".hermes",
    ".claude-plugin",
    ".opencodereview",
    "__pycache__",
    "node_modules",
)


def _devkit_copy(tmp_path: Path) -> Path:
    """Copy the repo into a scratch dir so a test can add fixture skills
    (deprecated/beta) without ever touching the real harness."""
    dest = tmp_path / "devkit-copy"
    shutil.copytree(REPO_ROOT, dest, ignore=_DEVKIT_COPY_IGNORE)
    return dest


def _write_fixture_skill(devkit_copy: Path, name: str, status_line: str) -> None:
    """Create harness/common/skills/<name>/SKILL.md with the given raw
    `status:` line (verbatim, so tests can exercise CRLF/whitespace)."""
    skill_dir = devkit_copy / "harness" / "common" / "skills" / name
    skill_dir.mkdir(parents=True)
    body = (
        "---\n"
        f"name: {name}\n"
        f"description: Fixture skill for install.sh tests. Use when \"{name}\".\n"
        "version: 1.0.0\n"
        "author: agent-devkit\n"
        "bucket: engineering\n"
        f"{status_line}\n"
        "---\n\n"
        f"# {name}\n\nFixture body.\n"
    )
    (skill_dir / "SKILL.md").write_text(body)


def _run_install(devkit_copy: Path, target_project: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(devkit_copy / "install.sh"), "typescript", str(target_project), *extra_args],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.unit
def test_install_copies_common_rules(tmp_path: Path) -> None:
    """Regression test: installer must copy common rules from harness source layer."""
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    # Run installer from repo root
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

    # Verify common rules were installed
    rules_dir = target_project / ".claude" / "rules"

    # Design standards ship as on-demand references, not always-on rules
    references_dir = target_project / ".claude" / "references"
    assert "functional-first" in (references_dir / "paradigms.md").read_text()
    assert "SOLID" in (references_dir / "design-principles.md").read_text()
    assert not (rules_dir / "paradigms.md").exists()
    assert not (rules_dir / "design-principles.md").exists()

    # Check meaningful-names.md contains "Meaningful Names"
    meaningful_names_md = rules_dir / "meaningful-names.md"
    assert meaningful_names_md.exists(), f"Missing {meaningful_names_md}"
    content = meaningful_names_md.read_text()
    assert "Meaningful Names" in content, f"meaningful-names.md missing 'Meaningful Names'"

    # Verify coding-style.md exists (normal install still works)
    coding_style_md = rules_dir / "coding-style.md"
    assert coding_style_md.exists(), f"Missing {coding_style_md}"


@pytest.mark.unit
def test_codex_install_writes_codex_surfaces(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project), "--target", "codex"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

    agents_md = target_project / "AGENTS.md"
    assert agents_md.exists(), "Codex project instructions must live at repository AGENTS.md"
    agents_content = agents_md.read_text()
    assert ".codex/rules/" in agents_content
    assert "$feature" in agents_content
    assert "$review" in agents_content

    assert not (target_project / ".codex" / "AGENTS.md").exists(), "Codex does not discover .codex/AGENTS.md as project instructions"
    assert (target_project / ".codex" / "rules" / "security.md").exists()
    assert (target_project / ".codex" / "rules" / "typescript" / "type-safety.md").exists()
    assert (target_project / ".agents" / "skills" / "feature" / "SKILL.md").exists()
    assert (target_project / ".agents" / "skills" / "feature" / "agents" / "openai.yaml").exists()
    assert (target_project / ".codex" / "bin" / "devkit-state.sh").exists()
    assert (target_project / ".codex" / "devkit-plan.json").exists()

    reviewer_agent = target_project / ".codex" / "agents" / "reviewer.toml"
    assert reviewer_agent.exists()
    reviewer_content = reviewer_agent.read_text()
    assert 'name = "reviewer"' in reviewer_content
    assert "developer_instructions" in reviewer_content
    assert ".codex/rules/meaningful-names.md" in reviewer_content

    hooks_json = target_project / ".codex" / "hooks.json"
    assert hooks_json.exists()
    hooks_content = hooks_json.read_text()
    assert ".codex/hooks/post-write-lint.sh" in hooks_content
    assert "CLAUDE_PROJECT_DIR" in hooks_content
    assert "HOOK_LOG_FILE" in hooks_content

    installed_skill = (target_project / ".agents" / "skills" / "feature" / "SKILL.md").read_text()
    assert "CLAUDE_PLUGIN_ROOT" not in installed_skill
    assert "AGENT_DEVKIT_ROOT" in installed_skill


@pytest.mark.unit
def test_codex_install_layers_project_skills(tmp_path: Path) -> None:
    target_project = tmp_path / "acme"
    target_project.mkdir()
    devkit = _devkit_copy(tmp_path)
    skill_dir = devkit / "harness" / "projects" / "acme" / "skills" / "new-route-file"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: new-route-file\ndescription: Fixture project skill.\n"
        "metadata:\n  source: agent-devkit\n---\n\n# new-route-file\n"
    )

    result = subprocess.run(
        ["bash", str(devkit / "install.sh"), "typescript", str(target_project), "--target", "codex"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "Auto-detected project skills: acme" in result.stdout
    assert (target_project / ".agents" / "skills" / "new-route-file" / "SKILL.md").exists()
    assert (target_project / ".agents" / "skills" / "feature" / "SKILL.md").exists()


@pytest.mark.unit
def test_deepseek_install_writes_dsh_surfaces(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project), "--target", "deepseek"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

    agents_md = target_project / "AGENTS.md"
    assert agents_md.exists(), "dsh loads project instructions from the repository AGENTS.md"
    agents_content = agents_md.read_text()
    assert ".agents/rules/" in agents_content
    assert "/review" in agents_content
    assert ".agents/rules/deepseek-harness.md" in agents_content

    harness = target_project / ".agents"
    assert (harness / "rules" / "security.md").exists()
    assert (harness / "rules" / "deepseek-harness.md").exists()
    assert (harness / "rules" / "typescript" / "type-safety.md").exists()
    assert (harness / "skills" / "feature" / "SKILL.md").exists()
    assert (harness / "agents" / "reviewer.md").exists()
    assert (harness / "bin" / "devkit-state.sh").exists()
    assert (harness / "devkit-plan.json").exists()

    hooks_content = (harness / "hooks.json").read_text()
    assert ".agents/hooks/post-write-lint.sh" in hooks_content
    assert ".claude/hooks/" not in hooks_content
    assert "CLAUDE_PROJECT_DIR" in hooks_content
    assert "HOOK_LOG_FILE" in hooks_content

    cordis_yml = (harness / "hooks.cordis.yml").read_text()
    assert "dsh-hooks-claude-code" in cordis_yml
    assert "./.agents/hooks.json" in cordis_yml

    installed_skill = (harness / "skills" / "feature" / "SKILL.md").read_text()
    assert "CLAUDE_PLUGIN_ROOT" not in installed_skill
    assert "AGENT_DEVKIT_ROOT" in installed_skill

    # Extensionless hook copies must be repointed too, not just the .sh variants.
    for hook_name in ("validate-branch-name", "validate-branch-name.sh"):
        hook_content = (harness / "hooks" / hook_name).read_text()
        assert ".agents/devkit-plan.json" in hook_content
        assert ".claude/devkit-plan.json" not in hook_content

    # User-level paths are shared with a Claude Code install and stay put.
    identity_content = (harness / "bin" / "devkit-identity.sh").read_text()
    assert "$HOME/.claude/devkit-identity.json" in identity_content


@pytest.mark.unit
def test_deepseek_alias_dsh_selects_the_same_target(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "python", str(target_project), "--target", "dsh"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert (target_project / ".agents" / "rules" / "python" / "type-safety.md").exists()
    assert (target_project / ".agents" / "hooks.cordis.yml").exists()


@pytest.mark.unit
def test_dsh_skill_validator_flags_undiscoverable_skills(tmp_path: Path) -> None:
    """dsh drops a malformed skill with a log warning — the validator must fail loudly instead."""
    validator = REPO_ROOT / "scripts" / "validate-dsh-skills.py"
    skills_dir = tmp_path / "skills"
    (skills_dir / "Not_Kebab").mkdir(parents=True)
    (skills_dir / "Not_Kebab" / "SKILL.md").write_text(
        "---\nname: Not_Kebab\ndescription: broken\n---\n\nbody\n"
    )
    (skills_dir / "renamed").mkdir()
    (skills_dir / "renamed" / "SKILL.md").write_text(
        "---\nname: original\ndescription: stale frontmatter\n---\n\nbody\n"
    )
    (skills_dir / "no-description").mkdir()
    (skills_dir / "no-description" / "SKILL.md").write_text("---\nname: no-description\n---\n\nbody\n")
    (skills_dir / "nested").mkdir()
    (skills_dir / "nested" / "inner").mkdir()
    (skills_dir / "nested" / "inner" / "SKILL.md").write_text(
        "---\nname: inner\ndescription: too deep\n---\n\nbody\n"
    )

    result = subprocess.run(
        ["python3", str(validator), str(skills_dir)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 1, result.stdout
    assert "Not_Kebab" in result.stdout
    assert "does not match its directory" in result.stdout
    assert "requires description" in result.stdout
    assert "no SKILL.md" in result.stdout


@pytest.mark.unit
def test_shipped_skills_are_discoverable_by_dsh() -> None:
    """Every harness skill must survive dsh's local provider, which skips bad ones silently."""
    validator = REPO_ROOT / "scripts" / "validate-dsh-skills.py"
    skill_dirs = [REPO_ROOT / "harness" / "common" / "skills"]
    skill_dirs += sorted((REPO_ROOT / "harness" / "projects").glob("*/skills"))

    for skills_dir in skill_dirs:
        result = subprocess.run(
            ["python3", str(validator), str(skills_dir)], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, f"{skills_dir}:\n{result.stdout}"


@pytest.mark.integration
def test_install_gitignores_project_harness(tmp_path: Path) -> None:
    """Regression: a project-scope install must ignore the engineer-local harness.

    Without this, a committed .claude/ is deleted by `git checkout <base>` on any
    branch that lacks the commit (e.g. 'branch from qc'), wiping the harness
    and breaking the statusline whose command lives in .claude/bin/.
    """
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

    gitignore = target_project / ".gitignore"
    assert gitignore.exists(), "installer did not create a .gitignore"
    ignore_lines = gitignore.read_text().splitlines()
    assert ".claude/" in ignore_lines, f".claude/ not ignored:\n{gitignore.read_text()}"
    assert ".devkit/" in ignore_lines, f".devkit/ not ignored:\n{gitignore.read_text()}"


@pytest.mark.integration
def test_install_preserves_existing_gitignore_and_is_idempotent(tmp_path: Path) -> None:
    """The gitignore step appends only missing lines and never duplicates them."""
    target_project = tmp_path / "test-project"
    target_project.mkdir()
    (target_project / ".gitignore").write_text("node_modules/\n.claude/\n")

    def run_install() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
            capture_output=True,
            text=True,
            check=False,
        )

    first = run_install()
    assert first.returncode == 0, f"install.sh failed:\n{first.stderr}"
    second = run_install()
    assert second.returncode == 0, f"install.sh failed:\n{second.stderr}"

    ignore_lines = (target_project / ".gitignore").read_text().splitlines()
    assert ignore_lines.count(".claude/") == 1, "existing .claude/ entry was duplicated"
    assert ignore_lines.count(".devkit/") == 1, ".devkit/ appended more than once"
    assert "node_modules/" in ignore_lines, "pre-existing entries must be preserved"


@pytest.mark.integration
def test_install_warns_when_claude_already_tracked(tmp_path: Path) -> None:
    """When .claude/ is already git-tracked, the installer warns with the untrack fix."""
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    subprocess.run(["git", "init", "-q"], cwd=target_project, check=True)
    tracked = target_project / ".claude"
    tracked.mkdir()
    (tracked / "placeholder").write_text("x")
    subprocess.run(["git", "add", ".claude"], cwd=target_project, check=True)

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"
    assert ".claude/ is already tracked by git" in result.stdout
    assert "git rm -r --cached --ignore-unmatch .claude .devkit" in result.stdout


@pytest.mark.integration
def test_settings_local_statusline_is_project_dir_anchored(tmp_path: Path) -> None:
    """Claude Code expands $CLAUDE_PROJECT_DIR in statusLine.command but otherwise
    passes the string verbatim, so a relative path breaks whenever the session's
    cwd is not the project root."""
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    settings = json.loads((target_project / ".claude" / "settings.local.json").read_text())
    command = settings["statusLine"]["command"]

    assert command == "$CLAUDE_PROJECT_DIR/.claude/bin/devkit-statusline.sh", (
        f"statusLine.command must be $CLAUDE_PROJECT_DIR-anchored, got: {command}"
    )


@pytest.mark.integration
def test_reinstall_migrates_relative_statusline_command(tmp_path: Path) -> None:
    """Pins the merge direction of `jq -s '.[0] * .[1]'` in install_claude: the
    template is .[1] and must win, so existing installs migrate off the relative
    path. Flipping the operands would silently strand every prior install."""
    target_project = tmp_path / "test-project"
    claude_dir = target_project / ".claude"
    claude_dir.mkdir(parents=True)
    (claude_dir / "settings.local.json").write_text(
        json.dumps(
            {
                "permissions": {"allow": ["Bash(git add:*)"]},
                "statusLine": {"type": "command", "command": ".claude/bin/devkit-statusline.sh", "padding": 0},
            }
        )
    )

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    settings = json.loads((claude_dir / "settings.local.json").read_text())

    assert settings["statusLine"]["command"] == "$CLAUDE_PROJECT_DIR/.claude/bin/devkit-statusline.sh"
    assert settings["permissions"]["allow"] == ["Bash(git add:*)"], "engineer-local keys must survive the merge"


def _run_install_keeping_global_statusline(
    target_project: Path, *extra_args: str, value: str = "global", path: str | None = None
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "DEVKIT_STATUSLINE": value}
    if path is not None:
        env["PATH"] = path
    return subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), *extra_args, "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _path_without_jq(tmp_path: Path) -> str:
    # Shadow every PATH entry with symlinks, minus jq, so `command -v jq` fails.
    shim = tmp_path / "no-jq-bin"
    shim.mkdir()
    for folder in os.environ["PATH"].split(os.pathsep):
        for tool in Path(folder).glob("*") if Path(folder).is_dir() else []:
            target = shim / tool.name
            if tool.name != "jq" and not target.exists() and os.access(tool, os.X_OK):
                target.symlink_to(tool)
    return str(shim)


def _devkit_local_settings(claude_dir: Path) -> None:
    claude_dir.mkdir(parents=True)
    (claude_dir / "settings.local.json").write_text(
        json.dumps({"statusLine": {"type": "command", "command": "$CLAUDE_PROJECT_DIR/.claude/bin/devkit-statusline.sh"}})
    )


@pytest.mark.integration
def test_statusline_global_opt_out_skips_devkit_statusline(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install_keeping_global_statusline(target_project)
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    assert "DEVKIT_STATUSLINE=global: keeping your user-level statusLine" in result.stdout
    local_settings = target_project / ".claude" / "settings.local.json"
    assert not local_settings.exists() or "statusLine" not in json.loads(local_settings.read_text())
    assert (target_project / ".claude" / "bin" / "devkit-statusline.sh").exists(), (
        "the script still ships so the engineer can opt back in"
    )


@pytest.mark.integration
def test_statusline_global_opt_out_removes_devkit_statusline_on_reinstall(tmp_path: Path) -> None:
    claude_dir = tmp_path / "test-project" / ".claude"
    claude_dir.mkdir(parents=True)
    (claude_dir / "settings.local.json").write_text(
        json.dumps(
            {
                "permissions": {"allow": ["Bash(git add:*)"]},
                "statusLine": {"type": "command", "command": "$CLAUDE_PROJECT_DIR/.claude/bin/devkit-statusline.sh"},
            }
        )
    )

    result = _run_install_keeping_global_statusline(claude_dir.parent)
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    settings = json.loads((claude_dir / "settings.local.json").read_text())
    assert "statusLine" not in settings
    assert settings["permissions"]["allow"] == ["Bash(git add:*)"], "engineer-local keys must survive"


@pytest.mark.integration
def test_statusline_global_opt_out_keeps_a_custom_project_statusline(tmp_path: Path) -> None:
    claude_dir = tmp_path / "test-project" / ".claude"
    claude_dir.mkdir(parents=True)
    custom = {"type": "command", "command": "~/bin/my-statusline"}
    (claude_dir / "settings.local.json").write_text(json.dumps({"statusLine": custom}))

    result = _run_install_keeping_global_statusline(claude_dir.parent)
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    assert json.loads((claude_dir / "settings.local.json").read_text())["statusLine"] == custom


@pytest.mark.integration
def test_reinstall_merges_new_plan_keys_but_keeps_existing_values(tmp_path: Path) -> None:
    """devkit-plan.json used to be copied only when absent, so a config block added
    by a later devkit version (worktree_check) never reached an existing install.
    The merge direction is the opposite of settings.local.json: existing wins, so
    an engineer's budgets and ticket format survive."""
    target_project = tmp_path / "test-project"
    claude_dir = target_project / ".claude"
    claude_dir.mkdir(parents=True)
    (claude_dir / "devkit-plan.json").write_text(
        json.dumps({"session_budget": 1234, "git_workflow": {"default_base_branch": "master"}})
    )

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    plan = json.loads((claude_dir / "devkit-plan.json").read_text())
    template = json.loads((REPO_ROOT / "harness" / "common" / "devkit-plan.json").read_text())

    assert plan["session_budget"] == 1234, "engineer's own values must win"
    assert plan["git_workflow"]["default_base_branch"] == "master"
    assert plan["worktree_check"] == template["worktree_check"], "new keys must reach old installs"
    assert plan["git_workflow"]["ticket_pattern"] == template["git_workflow"]["ticket_pattern"], (
        "keys absent from the existing block must be filled in from the template"
    )


@pytest.mark.integration
def test_install_never_writes_user_claude_dir(tmp_path: Path) -> None:
    """install.sh is a per-project installer. Installing a user-level statusLine
    would clobber the engineer's personal one, so nothing may touch $HOME."""
    target_project = tmp_path / "test-project"
    target_project.mkdir()
    fake_home = tmp_path / "home"
    fake_home.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "HOME": str(fake_home)},
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"

    assert not (fake_home / ".claude").exists(), (
        "install.sh must not create ~/.claude — user-level statusLine is a winner-takes-all "
        "scalar and overwriting it is not the installer's call"
    )


# ── status-aware skill install (deprecated / beta) ──────────────────────────
#
# These tests build a fixture "deprecated"/"beta" skill inside a temp copy of
# the repo (never in harness/common/skills itself) so copy_skills's status
# gating can be exercised without touching the real harness.


@pytest.mark.unit
def test_beta_status_under_metadata_is_honoured(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "new-layout-skill", "metadata:\n  status: beta")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project)

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip new-layout-skill (beta; use --beta)" in result.stdout
    assert not (target_project / ".claude" / "skills" / "new-layout-skill").exists()


@pytest.mark.unit
def test_deprecated_skill_skipped_on_claude_install(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "old-skill", "status: deprecated")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project)

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip old-skill (deprecated)" in result.stdout
    assert not (target_project / ".claude" / "skills" / "old-skill").exists()


@pytest.mark.unit
def test_deprecated_skill_skipped_on_codex_install(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "old-skill", "status: deprecated")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project, "--target", "codex")

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip old-skill (deprecated)" in result.stdout
    assert not (target_project / ".agents" / "skills" / "old-skill").exists()


@pytest.mark.unit
def test_beta_skill_skipped_by_default(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "foo", "status: beta")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project)

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip foo (beta; use --beta)" in result.stdout
    assert not (target_project / ".claude" / "skills" / "foo").exists()


@pytest.mark.unit
def test_beta_skill_installed_with_beta_flag(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "foo", "status: beta")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project, "--beta")

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip foo (beta; use --beta)" not in result.stdout
    installed = target_project / ".claude" / "skills" / "foo" / "SKILL.md"
    assert installed.exists()


@pytest.mark.unit
def test_beta_skill_installed_with_beta_flag_on_codex(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "foo", "status: beta")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project, "--target", "codex", "--beta")

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    installed = target_project / ".agents" / "skills" / "foo" / "SKILL.md"
    assert installed.exists()


@pytest.mark.unit
def test_status_field_whitespace_and_crlf_still_parsed(tmp_path: Path) -> None:
    """SKILL.md with CRLF line endings and extra whitespace around the status
    value must still be recognized (trimmed before comparison)."""
    devkit_copy = _devkit_copy(tmp_path)
    skill_dir = devkit_copy / "harness" / "common" / "skills" / "crlf-beta"
    skill_dir.mkdir(parents=True)
    body = (
        "---\r\n"
        "name: crlf-beta\r\n"
        "description: Fixture skill. Use when \"crlf-beta\".\r\n"
        "version: 1.0.0\r\n"
        "author: agent-devkit\r\n"
        "bucket: engineering\r\n"
        "status:   beta  \r\n"
        "---\r\n\r\n"
        "# crlf-beta\r\n\r\nFixture body.\r\n"
    )
    (skill_dir / "SKILL.md").write_bytes(body.encode())
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project)

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip crlf-beta (beta; use --beta)" in result.stdout
    assert not (target_project / ".claude" / "skills" / "crlf-beta").exists()


@pytest.mark.unit
def test_dry_run_does_not_write_skills(tmp_path: Path) -> None:
    """--dry-run still reports status-gated skips but writes nothing to disk."""
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "foo", "status: beta")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project, "--dry-run")

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip foo (beta; use --beta)" in result.stdout
    assert not (target_project / ".claude").exists()


@pytest.mark.unit
def test_default_install_skill_list_unchanged(tmp_path: Path) -> None:
    """Bucket/status frontmatter + status-aware install must not change which
    skills a default (no --beta) claude install ships, other than skipping
    any real skill marked status: deprecated (e.g. using-agent-skills)."""
    devkit_copy = _devkit_copy(tmp_path)
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project)

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    installed = sorted(p.name for p in (target_project / ".claude" / "skills").iterdir())
    common_skills_dir = devkit_copy / "harness" / "common" / "skills"
    expected = sorted(
        p.name
        for p in common_skills_dir.iterdir()
        if not (p / "SKILL.md").is_file()
        or "status: deprecated" not in (p / "SKILL.md").read_text()
    )
    assert installed == expected


@pytest.mark.unit
def test_upgrade_removes_skill_deprecated_after_reinstall(tmp_path: Path) -> None:
    """A skill installed while promoted, then marked deprecated in a later
    devkit version, must be removed by the next install — but an unrelated
    repo-local skill the devkit doesn't own must survive untouched."""
    devkit_copy = _devkit_copy(tmp_path)
    _write_fixture_skill(devkit_copy, "old-skill", "status: promoted")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    first = _run_install(devkit_copy, target_project)
    assert first.returncode == 0, f"install.sh failed:\nSTDOUT:\n{first.stdout}\nSTDERR:\n{first.stderr}"
    assert (target_project / ".claude" / "skills" / "old-skill").exists()

    # A custom skill the devkit never shipped, added directly in the project.
    custom_skill = target_project / ".claude" / "skills" / "my-custom-skill"
    custom_skill.mkdir(parents=True)
    (custom_skill / "SKILL.md").write_text("---\nname: my-custom-skill\ndescription: local only.\n---\n")

    # Now mark old-skill deprecated in the source and reinstall.
    skill_md = devkit_copy / "harness" / "common" / "skills" / "old-skill" / "SKILL.md"
    skill_md.write_text(skill_md.read_text().replace("status: promoted", "status: deprecated"))

    second = _run_install(devkit_copy, target_project)
    assert second.returncode == 0, f"install.sh failed:\nSTDOUT:\n{second.stdout}\nSTDERR:\n{second.stderr}"
    assert "skip old-skill (deprecated)" in second.stdout
    assert not (target_project / ".claude" / "skills" / "old-skill").exists()
    assert custom_skill.exists(), "repo-local skill the devkit doesn't own must survive"


@pytest.mark.unit
def test_status_in_body_code_block_is_not_frontmatter_status(tmp_path: Path) -> None:
    """A `status:` line inside a fenced code block in the SKILL.md body (not
    the frontmatter) must not be mistaken for the skill's own status."""
    devkit_copy = _devkit_copy(tmp_path)
    skill_dir = devkit_copy / "harness" / "common" / "skills" / "body-status"
    skill_dir.mkdir(parents=True)
    body = (
        "---\n"
        "name: body-status\n"
        "description: Fixture skill with no frontmatter status. Use when \"body-status\".\n"
        "version: 1.0.0\n"
        "author: agent-devkit\n"
        "bucket: engineering\n"
        "---\n\n"
        "# body-status\n\n"
        "```\n"
        "status: deprecated\n"
        "```\n"
    )
    (skill_dir / "SKILL.md").write_text(body)
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project)

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert "skip body-status" not in result.stdout
    assert (target_project / ".claude" / "skills" / "body-status" / "SKILL.md").exists()


@pytest.mark.unit
def test_project_skills_summary_lists_only_installed(tmp_path: Path) -> None:
    """The post-install summary's project-skills list must reflect what
    actually landed on disk, not the full source directory (which can include
    skipped deprecated/beta skills)."""
    devkit_copy = _devkit_copy(tmp_path)
    project_skills_dir = devkit_copy / "harness" / "projects" / "fixtureproj" / "skills"
    _write_project_fixture_skill(project_skills_dir, "proj-live", "status: promoted")
    _write_project_fixture_skill(project_skills_dir, "proj-dead", "status: deprecated")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project, "--project", "fixtureproj")

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    assert (target_project / ".claude" / "skills" / "proj-live").exists()
    assert not (target_project / ".claude" / "skills" / "proj-dead").exists()

    summary_start = result.stdout.index("includes fixtureproj project skills")
    summary_section = result.stdout[summary_start : summary_start + 200]
    assert "proj-live" in summary_section
    assert "proj-dead" not in summary_section


def _write_project_fixture_skill(project_skills_dir: Path, name: str, status_line: str) -> None:
    skill_dir = project_skills_dir / name
    skill_dir.mkdir(parents=True)
    body = (
        "---\n"
        f"name: {name}\n"
        f"description: Fixture project skill. Use when \"{name}\".\n"
        "version: 1.0.0\n"
        "author: agent-devkit\n"
        f"{status_line}\n"
        "---\n\n"
        f"# {name}\n\nFixture body.\n"
    )
    (skill_dir / "SKILL.md").write_text(body)


@pytest.mark.unit
def test_deprecated_project_skill_never_prunes_same_named_common_skill(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    project_skills_dir = devkit_copy / "harness" / "projects" / "fixtureproj" / "skills"
    _write_project_fixture_skill(project_skills_dir, "review", "status: deprecated")
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install(devkit_copy, target_project, "--project", "fixtureproj")

    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    installed_review = target_project / ".claude" / "skills" / "review" / "SKILL.md"
    assert installed_review.exists()
    assert "Fixture project skill" not in installed_review.read_text()


@pytest.mark.unit
def test_reinstall_drops_files_removed_from_a_devkit_skill(tmp_path: Path) -> None:
    devkit_copy = _devkit_copy(tmp_path)
    target_project = tmp_path / "test-project"
    target_project.mkdir()
    stale_file = target_project / ".claude" / "skills" / "tdd" / "DEEP-MODULES.md"
    custom_skill = target_project / ".claude" / "skills" / "my-local-skill" / "SKILL.md"

    first = _run_install(devkit_copy, target_project)
    assert first.returncode == 0, first.stderr
    stale_file.write_text("left over from an older devkit\n")
    custom_skill.parent.mkdir(parents=True)
    custom_skill.write_text("---\nname: my-local-skill\n---\n")

    second = _run_install(devkit_copy, target_project)

    assert second.returncode == 0, second.stderr
    assert not stale_file.exists()
    assert (target_project / ".claude" / "skills" / "tdd" / "SKILL.md").exists()
    assert custom_skill.exists()


def _install(target: str, languages: list[str], project: Path) -> None:
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), *languages, str(project), "--target", target],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"


def _rule_index_paths(instructions: str) -> list[str]:
    index = instructions.split("## Rule index", 1)[1]
    rows = [line for line in index.splitlines() if line.startswith("| `")]
    return [path for row in rows for path in row.split(" | ")[0].strip("| ").replace("`", "").split(", ")]


@pytest.mark.integration
def test_gemini_bundle_inlines_always_on_rules_and_indexes_the_rest(tmp_path: Path) -> None:
    project = tmp_path / "test-project"
    project.mkdir()
    _install("gemini", ["typescript", "python"], project)

    gemini_md = (project / ".gemini" / "GEMINI.md").read_text()
    assert "# Meaningful Names" in gemini_md
    assert "# TypeScript Type Safety" not in gemini_md
    assert "# Python Type Safety" not in gemini_md
    assert "| `.gemini/rules/python/type-safety.md` | editing files matching `**/*.py`" in gemini_md
    assert "`.gemini/references/code-review-standard.md` | The agent-run review process" in gemini_md

    indexed = _rule_index_paths(gemini_md)
    assert len(indexed) >= 10
    missing = [path for path in indexed if not (project / path).is_file()]
    assert not missing, f"Rule index points at files that were not installed: {missing}"


@pytest.mark.integration
def test_hermes_bundle_indexes_shared_standards(tmp_path: Path) -> None:
    project = tmp_path / "test-project"
    project.mkdir()
    _install("hermes", ["typescript"], project)

    agents_md = (project / "AGENTS.md").read_text()
    indexed = _rule_index_paths(agents_md)
    assert ".hermes/references/spec-quality.md" in indexed
    missing = [path for path in indexed if not (project / path).is_file()]
    assert not missing, f"Rule index points at files that were not installed: {missing}"


@pytest.mark.integration
@pytest.mark.parametrize("target,install_dir", [("codex", ".codex"), ("deepseek", ".agents")])
def test_agents_md_lists_installed_references(tmp_path: Path, target: str, install_dir: str) -> None:
    project = tmp_path / "test-project"
    project.mkdir()
    _install(target, ["typescript"], project)

    agents_md = (project / "AGENTS.md").read_text()
    assert "## On-demand References" in agents_md
    reference = f"{install_dir}/references/code-review-standard.md"
    assert reference in agents_md
    assert (project / reference).is_file()


# CONTEXT-FORMAT.md links to example paths inside the user's repo, not the harness.
_EXAMPLE_LINK_DOCS = {"CONTEXT-FORMAT.md"}


@pytest.mark.integration
@pytest.mark.parametrize("target", ["claude", "codex", "deepseek", "gemini", "hermes"])
def test_installed_relative_links_resolve(tmp_path: Path, target: str) -> None:
    project = tmp_path / "test-project"
    project.mkdir()
    _install(target, ["typescript", "python"], project)

    link = re.compile(r"\]\((?![a-z][a-z0-9+.-]*:|/|#)([^)#\s]+\.md)(?:#[^)]*)?\)")
    linking_docs = [*project.rglob("*.md"), *project.rglob("*.toml")]
    broken = [
        f"{doc.relative_to(project)} -> {match.group(1)}"
        for doc in linking_docs
        if doc.name not in _EXAMPLE_LINK_DOCS
        for match in link.finditer(doc.read_text(errors="ignore"))
        if not (doc.parent / match.group(1)).resolve().is_file()
    ]
    assert not broken, "Installed relative links that do not resolve:\n" + "\n".join(broken)


@pytest.mark.integration
def test_codex_agents_md_shows_rule_scope(tmp_path: Path) -> None:
    project = tmp_path / "test-project"
    project.mkdir()
    _install("codex", ["typescript"], project)

    agents_md = (project / "AGENTS.md").read_text()
    assert "- `.codex/rules/typescript/type-safety.md` — only when editing files matching `**/*.ts`" in agents_md
    assert "- `.codex/rules/security.md`\n" in agents_md


@pytest.mark.integration
def test_claude_md_reference_table_is_rendered_from_descriptions(tmp_path: Path) -> None:
    project = tmp_path / "test-project"
    project.mkdir()
    _install("claude", ["typescript"], project)

    claude_md = (project / ".claude" / "CLAUDE.md").read_text()
    assert "devkit:reference-table" not in claude_md
    for reference in sorted((REPO_ROOT / "harness" / "common" / "references").glob("*.md")):
        row_start = f"| `.claude/references/{reference.name}` | "
        assert row_start in claude_md, f"{reference.name} missing from the rendered table"
        assert (project / ".claude" / "references" / reference.name).is_file()


@pytest.mark.integration
@pytest.mark.parametrize("target,bundle", [("gemini", ".gemini/GEMINI.md"), ("hermes", "AGENTS.md")])
def test_bundle_link_rewrites_keep_parentheses_balanced(tmp_path: Path, target: str, bundle: str) -> None:
    # Every source line with a link is balanced; a rewrite that adds a ")" breaks that.
    project = tmp_path / "test-project"
    project.mkdir()
    _install(target, ["typescript", "python"], project)

    unbalanced = [
        line for line in (project / bundle).read_text().splitlines()
        if "](" in line and line.count("(") != line.count(")")
    ]
    assert not unbalanced, "link rewrite broke parentheses:\n" + "\n".join(unbalanced[:5])


@pytest.mark.integration
def test_gemini_reinstall_keeps_the_users_own_rules_and_skills(tmp_path: Path) -> None:
    project = tmp_path / "test-project"
    (project / ".gemini" / "skills" / "my-skill").mkdir(parents=True)
    (project / ".gemini" / "rules").mkdir(parents=True)
    (project / ".gemini" / "skills" / "my-skill" / "SKILL.md").write_text("mine\n")
    (project / ".gemini" / "rules" / "team.md").write_text("mine\n")

    _install("gemini", ["typescript"], project)
    _install("gemini", ["typescript"], project)

    assert (project / ".gemini" / "skills" / "my-skill" / "SKILL.md").read_text() == "mine\n"
    assert (project / ".gemini" / "rules" / "team.md").read_text() == "mine\n"
    assert (project / ".gemini" / "rules" / "security.md").is_file()
    assert (project / ".gemini" / "skills" / "_shared" / "SPEC-FORMAT.md").is_file()


@pytest.mark.integration
def test_hermes_reinstall_drops_retired_rules_but_keeps_user_rules(tmp_path: Path) -> None:
    project = tmp_path / "test-project"
    rules = project / ".hermes" / "rules"
    rules.mkdir(parents=True)
    (rules / "paradigms.md").write_text("left over from an older install\n")
    (rules / "team.md").write_text("mine\n")

    _install("hermes", ["typescript"], project)

    assert not (rules / "paradigms.md").exists(), "moved to references/; must not linger as an always-on rule"
    assert (rules / "team.md").read_text() == "mine\n"
    assert (project / ".hermes" / "references" / "paradigms.md").is_file()


@pytest.mark.integration
def test_statusline_global_opt_out_warns_when_jq_is_missing(tmp_path: Path) -> None:
    claude_dir = tmp_path / "test-project" / ".claude"
    _devkit_local_settings(claude_dir)

    result = _run_install_keeping_global_statusline(claude_dir.parent, path=_path_without_jq(tmp_path))

    assert "jq not found, so the devkit statusLine" in result.stderr
    assert "devkit-statusline.sh" in (claude_dir / "settings.local.json").read_text()


@pytest.mark.integration
def test_statusline_global_opt_out_dry_run_writes_nothing(tmp_path: Path) -> None:
    claude_dir = tmp_path / "test-project" / ".claude"
    _devkit_local_settings(claude_dir)
    before = (claude_dir / "settings.local.json").read_text()

    result = _run_install_keeping_global_statusline(claude_dir.parent, "--dry-run")

    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"
    assert "[dry-run] DEVKIT_STATUSLINE=global" in result.stdout
    assert (claude_dir / "settings.local.json").read_text() == before


@pytest.mark.integration
@pytest.mark.parametrize("value", ["Global", "1", "off"])
def test_statusline_unrecognised_value_warns_and_installs_devkit_statusline(tmp_path: Path, value: str) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = _run_install_keeping_global_statusline(target_project, value=value)

    assert result.returncode == 0, f"install.sh failed:\nSTDERR:\n{result.stderr}"
    assert f"DEVKIT_STATUSLINE={value} is not recognised" in result.stderr
    settings = json.loads((target_project / ".claude" / "settings.local.json").read_text())
    assert "devkit-statusline.sh" in settings["statusLine"]["command"]


@pytest.mark.integration
@pytest.mark.parametrize(("value", "expected"), [("global", "Opted out (DEVKIT_STATUSLINE=global)"), ("", "NOT active")])
def test_doctor_reports_global_opt_out_as_info_not_error(tmp_path: Path, value: str, expected: str) -> None:
    project = tmp_path / "test-project"
    (project / ".claude").mkdir(parents=True)
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "my-statusline"}}))

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "harness" / "common" / "bin" / "devkit-doctor.sh")],
        capture_output=True,
        text=True,
        check=False,
        cwd=project,
        env={**os.environ, "HOME": str(home), "DEVKIT_STATUSLINE": value},
    )

    assert expected in result.stdout


@pytest.mark.integration
@pytest.mark.parametrize(("target", "harness_dir"), [("claude", ".claude"), ("codex", ".codex"), ("deepseek", ".agents")])
def test_install_ships_shared_lib_beside_hooks(tmp_path: Path, target: str, harness_dir: str) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "python", str(target_project), "--target", target],
        capture_output=True, text=True, check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    lib = target_project / harness_dir / "lib"
    assert (lib / "devkit_config.py").is_file()
    assert (target_project / harness_dir / "hooks" / ".." / "lib" / "devkit_config.py").is_file()
    assert not list(lib.rglob("__pycache__"))
