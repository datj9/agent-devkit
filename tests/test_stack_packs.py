"""Optional stack packs: harness/packs/<name>/, installed only with --pack."""

from __future__ import annotations

import codecs
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKS = REPO_ROOT / "harness" / "packs"
# Retired internal codenames, rot13-encoded so this file does not reintroduce them.
CODENAMES = re.compile(codecs.decode("fnghea|whcvgre|erthyhf|tnalzrq|nypbe|cubobf|qncuavf|cbynevf", "rot13"), re.I)

requires_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="install.sh needs jq to merge rule packs")


def install(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    project.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), *args, str(project)],
        capture_output=True, text=True, check=False,
    )


@pytest.mark.unit
def test_every_pack_has_scoped_rules_and_a_valid_review_pack() -> None:
    names = sorted(p.name for p in PACKS.iterdir() if p.is_dir())
    assert {"react-antd", "hasura", "django-drf"} <= set(names)
    for name in names:
        rules = list((PACKS / name / "rules").glob("*.md"))
        assert rules, f"{name} has no rules"
        review = PACKS / name / "opencodereview" / "rule.json"
        if review.exists():
            paths = [r["path"] for r in json.loads(review.read_text())["rules"]]
            assert "**/*" not in paths, f"{name} review pack must not declare a catch-all"


@pytest.mark.unit
def test_base_language_rules_are_stack_neutral() -> None:
    for language in ("typescript", "python"):
        for path in (REPO_ROOT / "harness" / language).rglob("*"):
            if path.is_file() and path.suffix in (".md", ".json"):
                text = path.read_text()
                assert not CODENAMES.search(text), path
                for marker in ("@ui/", "from `antd`", "en_get_", "HistoricalRecords", "remote_schemas.yaml"):
                    assert marker not in text, f"{path}: stack-specific '{marker}' belongs in a pack"


@pytest.mark.integration
@requires_jq
def test_default_install_ships_no_pack(tmp_path: Path) -> None:
    project = tmp_path / "p"
    result = install(project, "typescript")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (project / ".claude" / "rules" / "packs").exists()
    rules = json.loads((project / ".opencodereview" / "rule.json").read_text())["rules"]
    assert not any("@ui/" in r["rule"] for r in rules)


@pytest.mark.integration
@requires_jq
def test_pack_flag_installs_rules_and_prepends_review_rules(tmp_path: Path) -> None:
    project = tmp_path / "p"
    result = install(project, "typescript", "--pack", "react-antd", "--pack", "hasura")
    assert result.returncode == 0, result.stdout + result.stderr

    assert (project / ".claude" / "rules" / "packs" / "react-antd" / "react-antd.md").is_file()
    assert (project / ".claude" / "rules" / "packs" / "hasura" / "hasura-graphql.md").is_file()
    rules = json.loads((project / ".opencodereview" / "rule.json").read_text())["rules"]
    paths = [r["path"] for r in rules]
    tsx = [r for r in rules if r["path"] == "**/*.{tsx,jsx}"]
    assert "@ui/" in tsx[0]["rule"], "the pack's rule must win first-match"
    assert paths[-1] == "**/*"


@pytest.mark.integration
def test_pack_rules_reach_codex_target(tmp_path: Path) -> None:
    project = tmp_path / "p"
    result = install(project, "python", "--pack", "django-drf", "--target", "codex")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (project / ".codex" / "rules" / "packs" / "django-drf" / "django-drf.md").is_file()


@pytest.mark.integration
def test_unknown_pack_is_rejected(tmp_path: Path) -> None:
    result = install(tmp_path / "p", "typescript", "--pack", "nope")
    assert result.returncode == 1
    assert "Unknown --pack: nope" in result.stdout
