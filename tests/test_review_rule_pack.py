"""Tests for the open-code-review rule pack installed by install.sh.

The pack is what makes /review and /audit deterministic: same repo, same file
globs, same checklist text, regardless of who runs the review. These tests guard
the two properties that break the standard silently — merge order (first-match
wins, so language globs must precede the common fallback) and the security pack
staying security-only.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_PACK = REPO_ROOT / "harness" / "common" / "opencodereview" / "rule.json"
SECURITY_PACK = REPO_ROOT / "harness" / "common" / "opencodereview" / "security-rule.json"
LANGUAGE_PACKS = {
    "typescript": REPO_ROOT / "harness" / "typescript" / "opencodereview" / "rule.json",
    "python": REPO_ROOT / "harness" / "python" / "opencodereview" / "rule.json",
}

requires_jq = pytest.mark.skipif(
    shutil.which("jq") is None, reason="install.sh needs jq to merge rule packs"
)


def install(target_project: Path, *languages: str) -> subprocess.CompletedProcess[str]:
    target_project.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), *languages, str(target_project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"install.sh failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    return result


@pytest.mark.unit
def test_source_packs_are_valid_json_with_rules() -> None:
    for pack_path in [COMMON_PACK, SECURITY_PACK, *LANGUAGE_PACKS.values()]:
        pack = json.loads(pack_path.read_text())
        assert pack["rules"], f"{pack_path} has no rules"
        for entry in pack["rules"]:
            assert entry["path"], f"{pack_path} has a rule with an empty path"
            assert entry["rule"].strip(), f"{pack_path} rule {entry['path']} has empty rule text"


@pytest.mark.unit
def test_common_pack_fallback_is_declared_last() -> None:
    """`**/*` matches everything, so any rule after it is unreachable."""
    paths = [entry["path"] for entry in json.loads(COMMON_PACK.read_text())["rules"]]
    assert paths[-1] == "**/*", f"catch-all must be last, got order: {paths}"
    assert paths.count("**/*") == 1


@pytest.mark.unit
def test_language_packs_declare_no_catch_all() -> None:
    """A catch-all in a language pack would shadow every common rule below it."""
    for language, pack_path in LANGUAGE_PACKS.items():
        paths = [entry["path"] for entry in json.loads(pack_path.read_text())["rules"]]
        assert "**/*" not in paths, f"{language} pack must not declare a catch-all"


@pytest.mark.unit
@requires_jq
def test_install_writes_merged_pack_with_language_rules_first(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    install(target_project, "typescript")

    installed = json.loads((target_project / ".opencodereview" / "rule.json").read_text())
    paths = [entry["path"] for entry in installed["rules"]]

    typescript_paths = [
        entry["path"] for entry in json.loads(LANGUAGE_PACKS["typescript"].read_text())["rules"]
    ]
    common_paths = [entry["path"] for entry in json.loads(COMMON_PACK.read_text())["rules"]]

    assert paths == typescript_paths + common_paths
    assert paths[-1] == "**/*"


@pytest.mark.unit
@requires_jq
def test_install_merges_multiple_languages_before_common(tmp_path: Path) -> None:
    target_project = tmp_path / "test-project"
    install(target_project, "typescript", "python")

    installed = json.loads((target_project / ".opencodereview" / "rule.json").read_text())
    paths = [entry["path"] for entry in installed["rules"]]

    catch_all_index = paths.index("**/*")
    assert "**/*.{tsx,jsx}" in paths[:catch_all_index]
    assert "**/*.py" in paths[:catch_all_index]
    # Excludes are unioned, not concatenated — no duplicates.
    assert len(installed["exclude"]) == len(set(installed["exclude"]))


@pytest.mark.unit
@requires_jq
def test_install_excludes_agent_harness_directories(tmp_path: Path) -> None:
    """Harness dirs are installed artefacts, not reviewable code."""
    target_project = tmp_path / "test-project"
    install(target_project, "typescript")

    excludes = json.loads((target_project / ".opencodereview" / "rule.json").read_text())["exclude"]
    for harness_dir in [".claude/**", ".codex/**", ".opencodereview/**"]:
        assert harness_dir in excludes


@pytest.mark.unit
@requires_jq
def test_install_writes_security_pack_verbatim(tmp_path: Path) -> None:
    """The audit pack overrides all layers, so it must never pick up language rules."""
    target_project = tmp_path / "test-project"
    install(target_project, "typescript", "python")

    installed = (target_project / ".opencodereview" / "security-rule.json").read_text()
    assert installed == SECURITY_PACK.read_text()

    rules = json.loads(installed)["rules"]
    assert len(rules) == 1 and rules[0]["path"] == "**/*"


@pytest.mark.unit
def test_security_pack_covers_every_security_category() -> None:
    rule_text = json.loads(SECURITY_PACK.read_text())["rules"][0]["rule"]
    for category in ["Access Control", "Data Protection", "Audit Logging", "Secure Development"]:
        assert category in rule_text, f"security pack does not cover {category}"
    for control in ["A.9.4.1", "A.9.4.2", "A.10.1.1", "A.12.4.1", "A.14.2.5"]:
        assert control not in rule_text, f"security pack must not cite {control}"
    assert "ISO 27001" not in rule_text, "security pack must not mention ISO 27001"


@pytest.mark.unit
def test_review_skills_reference_the_shared_scope_procedure() -> None:
    """Drift guard: the skills must point at review-scope.md, not inline the steps."""
    skills_dir = REPO_ROOT / "harness" / "common" / "skills"
    assert (skills_dir / "_shared" / "review-scope.md").exists()
    for skill in ["review", "audit"]:
        body = (skills_dir / skill / "SKILL.md").read_text()
        assert "_shared/review-scope.md" in body, f"/{skill} does not reference review-scope.md"


@pytest.mark.unit
def test_standard_forbids_llm_backed_ocr_modes() -> None:
    """Delegation mode is the security boundary — keep the prohibition explicit."""
    standard = (REPO_ROOT / "harness" / "common" / "references" / "code-review-standard.md").read_text()
    assert "delegation mode" in standard.lower()
    assert "ocr config provider" in standard
    assert "ocr review" in standard
