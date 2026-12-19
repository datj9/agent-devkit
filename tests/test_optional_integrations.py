"""Notion, Testmo and the team inbox are optional and off by default."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK = REPO_ROOT / "harness" / "common" / "hooks" / "team-inbox.sh"
SKILLS = REPO_ROOT / "harness" / "common" / "skills"


def _run_hook(project: Path, home: Path) -> subprocess.CompletedProcess[str]:
    identity = home / "identity.json"
    identity.write_text(json.dumps({"name": "x"}))
    return subprocess.run(
        ["bash", str(HOOK)], text=True, capture_output=True, check=False, cwd=project,
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(project),
            "DEVKIT_IDENTITY_FILE": str(identity),
            "DEVKIT_INBOX_CACHE": str(home / "missing-cache.json"),
        },
    )


@pytest.mark.integration
def test_team_inbox_hook_is_silent_unless_enabled(tmp_path: Path) -> None:
    project = tmp_path / "p"
    project.mkdir()
    assert _run_hook(project, tmp_path).stdout == ""

    (project / ".devkit").mkdir()
    (project / ".devkit" / "config.json").write_text(json.dumps({"integrations": {"team_inbox": {"enabled": True}}}))
    assert "Team inbox" in _run_hook(project, tmp_path).stdout


@pytest.mark.unit
@pytest.mark.parametrize(
    "skill",
    ["prd-authoring", "prd-review", "test-plan-generator", "gap-check", "to-issues",
     "claim", "dispatch", "inbox", "request", "team"],
)
def test_integration_skills_declare_a_gate_with_a_fallback(skill: str) -> None:
    text = (SKILLS / skill / "SKILL.md").read_text()
    assert "Integration gate" in text and "_shared/integrations.md" in text


@pytest.mark.unit
def test_no_hardcoded_notion_database_ids() -> None:
    for path in SKILLS.rglob("*.md"):
        assert "collection://" not in path.read_text(), path
