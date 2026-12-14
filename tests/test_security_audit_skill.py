"""Smoke checks for the vendored Cloudflare security-audit skill."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "harness" / "common" / "skills" / "security-audit"
UPSTREAM = SKILL_DIR / "upstream"


@pytest.mark.unit
def test_security_audit_skill_packaging() -> None:
    """Local wrapper + upstream mirror must stay discoverable and attributed."""
    skill = (SKILL_DIR / "SKILL.md").read_text()
    assert skill.startswith("---\n")
    assert "name: security-audit" in skill
    assert "disable-model-invocation: true" in skill
    assert "LOCAL.md" in skill
    assert "upstream/WORKFLOW.md" in skill

    local = (SKILL_DIR / "LOCAL.md").read_text()
    assert "/audit" in local
    assert "live" in local.lower()

    upstream_meta = (SKILL_DIR / "UPSTREAM.md").read_text()
    assert "c1c8a8c1471069fb0e188eeaff69b8e8db6564a8" in upstream_meta

    license_text = (SKILL_DIR / "LICENSE.cloudflare").read_text()
    assert "Cloudflare" in license_text
    assert "MIT License" in license_text

    for required in [
        "WORKFLOW.md",
        "RECONNAISSANCE.md",
        "HUNTING.md",
        "VALIDATION-AND-REPORTING.md",
        "ATTACK-CLASSES.md",
        "report-schema.json",
        "validate-findings.cjs",
        "validate-coverage-ledger.cjs",
        "validate-findings.test.cjs",
        "validate-coverage-ledger.test.cjs",
    ]:
        assert (UPSTREAM / required).exists(), f"missing upstream/{required}"

    schema = json.loads((UPSTREAM / "report-schema.json").read_text())
    assert isinstance(schema, dict)


@pytest.mark.unit
def test_no_nested_skill_md_in_security_audit() -> None:
    """Only the top-level SKILL.md may exist; nested ones register as extra skills."""
    assert sorted(SKILL_DIR.rglob("SKILL.md")) == [SKILL_DIR / "SKILL.md"]
    assert (UPSTREAM / "WORKFLOW.md").is_file()


@pytest.mark.unit
def test_claude_md_lists_security_audit() -> None:
    body = (REPO_ROOT / "harness" / "common" / "CLAUDE.md").read_text()
    assert "/security-audit" in body
    assert "/audit" in body


@pytest.mark.unit
def test_upstream_validators_pass_their_own_suite() -> None:
    """Keep Cloudflare's zero-dep validators green after vendoring."""
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    for script in ["validate-findings.test.cjs", "validate-coverage-ledger.test.cjs"]:
        result = subprocess.run(
            ["node", str(UPSTREAM / script)],
            cwd=UPSTREAM,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, (
            f"{script} failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


@pytest.mark.unit
def test_install_copies_security_audit_skill(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    target_project.mkdir()

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )

    installed = target_project / ".claude" / "skills" / "security-audit"
    assert (installed / "SKILL.md").exists()
    assert (installed / "upstream" / "validate-findings.cjs").exists()
    assert (installed / "LOCAL.md").exists()
