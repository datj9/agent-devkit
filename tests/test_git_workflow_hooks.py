import json
import os
import subprocess
from pathlib import Path

import pytest


HOOKS_DIR = Path(__file__).resolve().parents[1] / "harness" / "common" / "hooks"


def run_hook(hook_name: str, command: str, project_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(HOOKS_DIR / hook_name)],
        input=json.dumps({"tool_input": {"command": command}}),
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)},
    )


def write_git_workflow_config(project_dir: Path, ticket_pattern: str) -> None:
    write_git_workflow_config_data(
        project_dir,
        {
            "branch_types": ["feat", "fix"],
            "commit_types": ["feat", "fix"],
            "ticket_pattern": ticket_pattern,
            "branch_examples": ["feat/JIRA-123"],
            "commit_examples": ["feat: [JIRA-123] add workflow"],
            "ticket_prefixes_doc": "JIRA-<n>",
        },
    )


def write_devkit_config(project_dir: Path, config: dict[str, object]) -> None:
    (project_dir / ".devkit").mkdir(exist_ok=True)
    (project_dir / ".devkit" / "config.json").write_text(json.dumps(config))


def write_git_workflow_config_data(project_dir: Path, git_workflow: dict[str, object]) -> None:
    claude_dir = project_dir / ".claude"
    claude_dir.mkdir()
    (claude_dir / "devkit-plan.json").write_text(json.dumps({"git_workflow": git_workflow}))


@pytest.mark.unit
def test_branch_hook_accepts_default_ticket_pattern(tmp_path: Path) -> None:
    result = run_hook("validate-branch-name.sh", "git checkout -b feat/EP-754", tmp_path)

    assert result.returncode == 0
    assert "Branch 'feat/EP-754' is valid." in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_malformed_branch(tmp_path: Path) -> None:
    result = run_hook("validate-branch-name.sh", "git checkout -b random/garbage", tmp_path)

    assert result.returncode == 1
    assert "Invalid branch name: 'random/garbage'" in result.stdout


@pytest.mark.unit
def test_branch_hook_uses_custom_ticket_pattern(tmp_path: Path) -> None:
    write_git_workflow_config(tmp_path, "JIRA-[0-9]+")

    accepted = run_hook("validate-branch-name.sh", "git checkout -b feat/JIRA-123", tmp_path)
    rejected = run_hook("validate-branch-name.sh", "git checkout -b feat/EP-754", tmp_path)

    assert accepted.returncode == 0
    assert rejected.returncode == 1
    assert "Ticket pattern: JIRA-[0-9]+" in rejected.stdout


@pytest.mark.unit
def test_branch_hook_rejects_revert_branch_type(tmp_path: Path) -> None:
    result = run_hook("validate-branch-name.sh", "git checkout -b revert/LT-8451", tmp_path)

    assert result.returncode == 1
    assert "Invalid branch name: 'revert/LT-8451'" in result.stdout


def init_repo(project_dir: Path, branch: str) -> None:
    subprocess.run(["git", "init", "-q", "-b", branch, str(project_dir)], check=True)


@pytest.mark.unit
@pytest.mark.parametrize("base", ["master", "main"])
def test_branch_hook_accepts_hotfix_off_production_branch(tmp_path: Path, base: str) -> None:
    init_repo(tmp_path, base)

    result = run_hook("validate-branch-name.sh", "git checkout -b hotfix/LT-8451", tmp_path)

    assert result.returncode == 0
    assert "Branch 'hotfix/LT-8451' is valid." in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_hotfix_off_develop(tmp_path: Path) -> None:
    init_repo(tmp_path, "develop")

    result = run_hook("validate-branch-name.sh", "git checkout -b hotfix/LT-8451", tmp_path)

    assert result.returncode == 1
    assert "Invalid base branch for 'hotfix/LT-8451': 'develop'" in result.stdout


@pytest.mark.unit
def test_branch_hook_accepts_hotfix_with_explicit_production_start_point(tmp_path: Path) -> None:
    init_repo(tmp_path, "develop")

    result = run_hook("validate-branch-name.sh", "git checkout -b hotfix/LT-8451 origin/main", tmp_path)

    assert result.returncode == 0
    assert "Branch 'hotfix/LT-8451' is valid." in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_hotfix_with_explicit_non_production_start_point(tmp_path: Path) -> None:
    init_repo(tmp_path, "main")

    result = run_hook("validate-branch-name.sh", "git checkout -b hotfix/LT-8451 develop", tmp_path)

    assert result.returncode == 1
    assert "Invalid base branch for 'hotfix/LT-8451': 'develop'" in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_hotfix_when_base_is_unknown(tmp_path: Path) -> None:
    result = run_hook("validate-branch-name.sh", "git checkout -b hotfix/LT-8451", tmp_path)

    assert result.returncode == 1
    assert "Cannot determine the base branch" in result.stdout


@pytest.mark.unit
def test_branch_hook_ignores_trailing_shell_operator_as_start_point(tmp_path: Path) -> None:
    init_repo(tmp_path, "main")

    result = run_hook(
        "validate-branch-name.sh",
        "git checkout -b hotfix/LT-8451 && git push -u origin hotfix/LT-8451",
        tmp_path,
    )

    assert result.returncode == 0
    assert "Branch 'hotfix/LT-8451' is valid." in result.stdout


@pytest.mark.unit
def test_commit_hook_accepts_default_commit_message(tmp_path: Path) -> None:
    result = run_hook(
        "validate-commit-msg.sh",
        "git commit -m 'feat(auth): [EP-754] add JWT refresh token endpoint'",
        tmp_path,
    )

    assert result.returncode == 0
    assert "Commit message is valid." in result.stdout


@pytest.mark.unit
def test_branch_hook_accepts_any_uppercase_ticket_prefix_by_default(tmp_path: Path) -> None:
    result = run_hook("validate-branch-name.sh", "git checkout -b fix/PILLAR-121", tmp_path)

    assert result.returncode == 0
    assert "Branch 'fix/PILLAR-121' is valid." in result.stdout


@pytest.mark.unit
def test_branch_hook_accepts_short_ticket_prefix_by_default(tmp_path: Path) -> None:
    result = run_hook("validate-branch-name.sh", "git checkout -b feat/IS-17", tmp_path)

    assert result.returncode == 0
    assert "Branch 'feat/IS-17' is valid." in result.stdout


@pytest.mark.unit
def test_commit_hook_accepts_short_ticket_prefix_by_default(tmp_path: Path) -> None:
    result = run_hook(
        "validate-commit-msg.sh",
        "git commit -m 'feat(db): [IS-17] gcp iam database auth'",
        tmp_path,
    )

    assert result.returncode == 0
    assert "Commit message is valid." in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_lowercase_ticket_when_prefixes_are_configured(tmp_path: Path) -> None:
    write_devkit_config(tmp_path, {"ticket_prefixes": ["PILLAR"]})
    result = run_hook("validate-branch-name.sh", "git checkout -b fix/pillar-121", tmp_path)

    assert result.returncode == 1
    assert "Invalid branch name: 'fix/pillar-121'" in result.stdout


@pytest.mark.unit
def test_commit_hook_accepts_any_ticket_prefix_by_default(tmp_path: Path) -> None:
    result = run_hook(
        "validate-commit-msg.sh",
        "git commit -m 'fix(loan): [PILLAR-121] forward raw additional info'",
        tmp_path,
    )

    assert result.returncode == 0
    assert "Commit message is valid." in result.stdout


@pytest.mark.unit
def test_commit_hook_rejects_malformed_commit_message(tmp_path: Path) -> None:
    result = run_hook("validate-commit-msg.sh", "git commit -m 'bad message'", tmp_path)

    assert result.returncode == 1
    assert "Invalid commit message: 'bad message'" in result.stdout


@pytest.mark.unit
def test_commit_hook_uses_custom_commit_types(tmp_path: Path) -> None:
    write_git_workflow_config(tmp_path, "JIRA-[0-9]+")

    accepted = run_hook("validate-commit-msg.sh", "git commit -m 'fix: [JIRA-123] add workflow'", tmp_path)
    rejected = run_hook("validate-commit-msg.sh", "git commit -m 'chore: [JIRA-123] add workflow'", tmp_path)

    assert accepted.returncode == 0
    assert rejected.returncode == 1
    assert "feat" in rejected.stdout and "fix" in rejected.stdout
    assert "chore" not in rejected.stdout.split("Valid types:")[1]


@pytest.mark.unit
def test_branch_hook_rejects_malformed_json_config(tmp_path: Path) -> None:
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "devkit-plan.json").write_text("{ not valid json")

    result = run_hook("validate-branch-name.sh", "git checkout -b feat/EP-754", tmp_path)

    assert result.returncode == 1
    assert "Invalid git workflow config" in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_branch_types_with_regex_metacharacters(tmp_path: Path) -> None:
    write_git_workflow_config_data(
        tmp_path,
        {
            "branch_types": ["feat", "fix|.*"],
            "ticket_pattern": "EP-[0-9]+",
        },
    )

    result = run_hook("validate-branch-name.sh", "git checkout -b feat/EP-754", tmp_path)

    assert result.returncode == 1
    assert "Invalid branch types" in result.stdout
    assert "fix|.*" in result.stdout


@pytest.mark.unit
def test_branch_hook_rejects_invalid_ticket_pattern(tmp_path: Path) -> None:
    write_git_workflow_config_data(
        tmp_path,
        {
            "branch_types": ["feat"],
            "ticket_pattern": "EP-[0-9",
        },
    )

    result = run_hook("validate-branch-name.sh", "git checkout -b feat/EP-754", tmp_path)

    assert result.returncode == 1
    assert "Invalid ticket pattern" in result.stdout


@pytest.mark.unit
def test_commit_hook_rejects_malformed_json_config(tmp_path: Path) -> None:
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "devkit-plan.json").write_text("{ not valid json")

    result = run_hook(
        "validate-commit-msg.sh",
        "git commit -m 'feat(auth): [EP-754] add JWT refresh token endpoint'",
        tmp_path,
    )

    assert result.returncode == 1
    assert "Invalid git workflow config" in result.stdout


@pytest.mark.unit
def test_commit_hook_rejects_commit_types_with_regex_metacharacters(tmp_path: Path) -> None:
    write_git_workflow_config_data(
        tmp_path,
        {
            "commit_types": ["feat", "fix|.*"],
            "ticket_pattern": "EP-[0-9]+",
        },
    )

    result = run_hook(
        "validate-commit-msg.sh",
        "git commit -m 'feat(auth): [EP-754] add JWT refresh token endpoint'",
        tmp_path,
    )

    assert result.returncode == 1
    assert "Invalid commit types" in result.stdout
    assert "fix|.*" in result.stdout


@pytest.mark.unit
def test_pr_hook_allows_glab_create_with_assignee_and_reviewer(tmp_path: Path) -> None:
    result = run_hook(
        "validate-pr-create.sh",
        'glab mr create --title "[EP-754] auth bootstrap" --assignee @me --reviewer alice,bob',
        tmp_path,
    )

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_pr_hook_blocks_glab_create_missing_reviewer(tmp_path: Path) -> None:
    result = run_hook(
        "validate-pr-create.sh",
        'glab mr create --title "[EP-754] auth bootstrap" --assignee @me',
        tmp_path,
    )

    assert result.returncode == 0
    assert '"permissionDecision":"deny"' in result.stdout.replace(" ", "")
    assert "missing: reviewer" in result.stdout


@pytest.mark.unit
def test_pr_hook_blocks_glab_create_missing_assignee_and_reviewer(tmp_path: Path) -> None:
    result = run_hook(
        "validate-pr-create.sh",
        'glab mr create --title "[EP-754] auth bootstrap" --label feat',
        tmp_path,
    )

    assert result.returncode == 0
    assert '"permissionDecision":"deny"' in result.stdout.replace(" ", "")
    assert "missing: assignee and reviewer" in result.stdout


@pytest.mark.unit
def test_pr_hook_blocks_api_create_missing_assignee(tmp_path: Path) -> None:
    result = run_hook(
        "validate-pr-create.sh",
        'curl -s --request POST --data \'{"source_branch": "feat/EP-754", "reviewer_ids": [12]}\' '
        '"https://gitlab.example.com/api/v4/projects/group%2Frepo/merge_requests"',
        tmp_path,
    )

    assert result.returncode == 0
    assert '"permissionDecision":"deny"' in result.stdout.replace(" ", "")
    assert "missing: assignee" in result.stdout


@pytest.mark.unit
def test_pr_hook_allows_api_create_with_assignee_and_reviewer(tmp_path: Path) -> None:
    result = run_hook(
        "validate-pr-create.sh",
        'curl -s --request POST --data \'{"assignee_ids": [7], "reviewer_ids": [12, 15]}\' '
        '"https://gitlab.example.com/api/v4/projects/group%2Frepo/merge_requests"',
        tmp_path,
    )

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_pr_hook_ignores_api_posts_to_mr_subresources(tmp_path: Path) -> None:
    result = run_hook(
        "validate-pr-create.sh",
        "curl -s --request POST "
        '"https://gitlab.example.com/api/v4/projects/group%2Frepo/merge_requests/42/notes"',
        tmp_path,
    )

    assert result.returncode == 0
    assert "deny" not in result.stdout


@pytest.mark.unit
def test_pr_hook_ignores_unrelated_commands(tmp_path: Path) -> None:
    result = run_hook("validate-pr-create.sh", "git status && glab mr list", tmp_path)

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.unit
@pytest.mark.parametrize("branch", ["chore/deps", "chore/deps-qc", "chore/deps-uat", "chore/deps-2026.09"])
def test_branch_hook_accepts_default_ticketless_deps_branch(tmp_path: Path, branch: str) -> None:
    result = run_hook("validate-branch-name.sh", f"git checkout -b {branch}", tmp_path)

    assert result.returncode == 0
    assert f"Branch '{branch}' is valid." in result.stdout


@pytest.mark.unit
@pytest.mark.parametrize("branch", ["chore/depsomething", "feat/deps", "chore/deps-"])
def test_branch_hook_rejects_near_miss_ticketless_branch(tmp_path: Path, branch: str) -> None:
    write_devkit_config(tmp_path, {"ticket_prefixes": ["PROJ"]})
    result = run_hook("validate-branch-name.sh", f"git checkout -b {branch}", tmp_path)

    assert result.returncode == 1
    assert f"Invalid branch name: '{branch}'" in result.stdout


@pytest.mark.unit
def test_branch_hook_rejection_lists_the_ticketless_allowance(tmp_path: Path) -> None:
    write_devkit_config(tmp_path, {"ticket_prefixes": ["PROJ"]})
    result = run_hook("validate-branch-name.sh", "git checkout -b chore/whatever", tmp_path)

    assert result.returncode == 1
    assert "Ticketless branches allowed: chore/deps(-[a-z0-9._-]+)?" in result.stdout


@pytest.mark.unit
def test_branch_hook_empty_ticketless_pattern_requires_a_ticket(tmp_path: Path) -> None:
    write_git_workflow_config_data(
        tmp_path,
        {
            "branch_types": ["feat", "chore"],
            "ticket_pattern": "EP-[0-9]+",
            "ticketless_branch_pattern": "",
        },
    )

    result = run_hook("validate-branch-name.sh", "git checkout -b chore/deps", tmp_path)

    assert result.returncode == 1
    assert "Invalid branch name: 'chore/deps'" in result.stdout
    assert "Ticketless branches allowed" not in result.stdout


@pytest.mark.unit
def test_branch_hook_uses_custom_ticketless_pattern(tmp_path: Path) -> None:
    write_git_workflow_config_data(
        tmp_path,
        {
            "branch_types": ["feat", "chore"],
            "ticket_pattern": "EP-[0-9]+",
            "ticketless_branch_pattern": "chore/renovate",
        },
    )

    accepted = run_hook("validate-branch-name.sh", "git checkout -b chore/renovate", tmp_path)
    rejected = run_hook("validate-branch-name.sh", "git checkout -b chore/deps", tmp_path)

    assert accepted.returncode == 0
    assert rejected.returncode == 1


@pytest.mark.unit
def test_branch_hook_rejects_invalid_ticketless_pattern(tmp_path: Path) -> None:
    write_git_workflow_config_data(
        tmp_path,
        {
            "branch_types": ["chore"],
            "ticket_pattern": "EP-[0-9]+",
            "ticketless_branch_pattern": "chore/deps[",
        },
    )

    result = run_hook("validate-branch-name.sh", "git checkout -b chore/deps", tmp_path)

    assert result.returncode == 1
    assert "Invalid ticketless branch pattern" in result.stdout


@pytest.mark.unit
def test_branch_hook_still_enforces_hotfix_base_on_a_ticketless_branch(tmp_path: Path) -> None:
    init_repo(tmp_path, "develop")
    write_git_workflow_config_data(
        tmp_path,
        {
            "branch_types": ["hotfix"],
            "ticket_pattern": "EP-[0-9]+",
            "ticketless_branch_pattern": "hotfix/emergency",
        },
    )

    result = run_hook("validate-branch-name.sh", "git checkout -b hotfix/emergency", tmp_path)

    assert result.returncode == 1
    assert "Invalid base branch for 'hotfix/emergency': 'develop'" in result.stdout


# -- neutral defaults: no config, any ticket or none; ticket_prefixes enforced --


@pytest.mark.unit
@pytest.mark.parametrize("branch", ["feat/PROJ-123", "fix/login-timeout", "chore/AB1-9"])
def test_branch_hook_accepts_any_ticket_or_slug_without_config(tmp_path: Path, branch: str) -> None:
    result = run_hook("validate-branch-name.sh", f"git checkout -b {branch}", tmp_path)

    assert result.returncode == 0, result.stdout


@pytest.mark.unit
def test_branch_hook_enforces_configured_ticket_prefixes(tmp_path: Path) -> None:
    write_devkit_config(tmp_path, {"ticket_prefixes": ["PROJ", "OPS"]})

    assert run_hook("validate-branch-name.sh", "git checkout -b feat/OPS-7", tmp_path).returncode == 0
    rejected = run_hook("validate-branch-name.sh", "git checkout -b feat/EP-754", tmp_path)
    slug = run_hook("validate-branch-name.sh", "git checkout -b feat/login", tmp_path)

    assert rejected.returncode == 1 and "PROJ,OPS" in rejected.stdout
    assert slug.returncode == 1


@pytest.mark.unit
def test_commit_hook_enforces_configured_ticket_prefixes_on_bracketed_ids(tmp_path: Path) -> None:
    write_devkit_config(tmp_path, {"ticket_prefixes": ["PROJ"]})

    ok = run_hook("validate-commit-msg.sh", "git commit -m 'feat: [PROJ-1] add x'", tmp_path)
    no_ticket = run_hook("validate-commit-msg.sh", "git commit -m 'chore: tidy'", tmp_path)
    wrong = run_hook("validate-commit-msg.sh", "git commit -m 'feat: [EP-754] add x'", tmp_path)

    assert ok.returncode == 0 and no_ticket.returncode == 0
    assert wrong.returncode == 1 and "Invalid ticket id" in wrong.stdout


@pytest.mark.unit
def test_hooks_carry_no_team_specific_ticket_prefixes() -> None:
    for name in ("validate-branch-name.sh", "validate-commit-msg.sh"):
        text = (HOOKS_DIR / name).read_text()
        assert "EP|LT" not in text and "PILLAR" not in text, name
