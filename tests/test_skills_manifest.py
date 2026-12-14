"""Manifest test for harness/common/skills.

Enforces the frontmatter contract and registration rules from
.devkit/matt-alignment/SPECS.md Task 7 so common skills don't rot: every
skill declares valid bucket/status, every promoted-or-beta skill is
discoverable from the three places an engineer actually looks (CLAUDE.md,
README.md, ask-devkit), and the 11 skills ported from mattpocock/skills stay
clean of GitHub-specific vocabulary and cross-skill folder links.

Pure filesystem/string checks, no I/O beyond reading files already in the
repo, no subprocess calls -> @pytest.mark.unit.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from .skill_policy import GATE_SKILLS


REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "harness" / "common" / "skills"
CLAUDE_MD = REPO_ROOT / "harness" / "common" / "CLAUDE.md"
README_MD = REPO_ROOT / "README.md"
ASK_DEVKIT_SKILL = SKILLS_DIR / "ask-devkit" / "SKILL.md"

FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n", re.S)

VALID_BUCKETS = {"engineering", "productivity", "team", "product"}
VALID_STATUSES = {"promoted", "beta", "deprecated"}

# Verified against current line counts (Task 7): these predate the 100-line
# budget and are grandfathered rather than rewritten in this MR.
GRANDFATHERED = {
    "context-engineering",
    "code-simplification",
    "prd-authoring",
    "test-plan-generator",
    "git-workflow",
    "prd-review",
    "reverify-mr",
    "feature",
    "report-gitlab-issue",
    "post-gitlab-review",
    "dispatch",
    "deps",
}

# The 11 skills ported from mattpocock/skills in this MR (D5 in SPECS.md).
PORTED_SKILLS = {
    "wayfinder",
    "wizard",
    "implement",
    "resolving-merge-conflicts",
    "domain-modeling",
    "codebase-design",
    "grilling",
    "handoff",
    "to-questionnaire",
    "wait-what",
    "ask-devkit",
}

# User-invoked among the ported skills: reachable only via slash command.
USER_INVOKED_PORTED = {"wayfinder", "implement", "ask-devkit", "handoff", "to-questionnaire", "wait-what"}
MODEL_INVOKED_PORTED = PORTED_SKILLS - USER_INVOKED_PORTED

_RELATIVE_LINK = re.compile(r"\.\./")
_GH_WORD = re.compile(r"\bgh\b")
_GITHUB = re.compile(r"(?i)github")
_PULL_REQUEST = re.compile(r"(?i)pull request")


def _skill_dirs() -> list[Path]:
    return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))


_FRONTMATTER_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):\s?(.*)$")


def _frontmatter(skill_md: Path) -> dict[str, object]:
    """Line-based frontmatter parser (no PyYAML dependency).

    Only handles the flat `key: value` shape every skill's frontmatter
    actually uses — no nested mappings/lists. Normalizes CRLF to LF first so
    both line-ending styles parse the same.
    """
    text = skill_md.read_text().replace("\r\n", "\n")
    match = FRONTMATTER.match(text)
    assert match is not None, f"{skill_md}: missing YAML frontmatter"

    parsed: dict[str, object] = {}
    current_key = None
    for line in match.group(1).splitlines():
        if not line.strip():
            continue
        if line[0] in (" ", "\t", "-"):
            if current_key == "metadata":
                # The devkit's own keys live under metadata: as one-line strings (see
                # references/skill-authoring.md); readers like install.sh assume that shape.
                nested = _FRONTMATTER_LINE.match(line[2:]) if line.startswith("  ") and line[2] != " " else None
                value = nested.group(2).strip() if nested else ""
                assert nested and value and value not in (">", "|", ">-", "|-"), (
                    f"{skill_md}: metadata values must be one-line `  key: value` strings, got {line!r}"
                )
                parsed[nested.group(1)] = _scalar(value)
            # Anything else indented continues a folded scalar like `description: >-`.
            continue
        line_match = _FRONTMATTER_LINE.match(line)
        assert line_match, f"{skill_md}: unparsable frontmatter line: {line!r}"
        current_key = line_match.group(1)
        if current_key == "metadata":
            continue
        key, value = line_match.group(1), line_match.group(2).strip()
        parsed[key] = _scalar(value)
    return parsed


def _scalar(value: str) -> object:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    if value in ("true", "false"):
        return value == "true"
    return value


def _top_level_keys(skill_md: Path) -> list[str]:
    match = FRONTMATTER.match(skill_md.read_text().replace("\r\n", "\n"))
    assert match is not None, f"{skill_md}: missing YAML frontmatter"
    return [line.split(":", 1)[0] for line in match.group(1).splitlines() if line and line[0] not in (" ", "\t", "-")]


@pytest.mark.unit
def test_every_skill_has_valid_frontmatter():
    for skill_dir in _skill_dirs():
        skill_md = skill_dir / "SKILL.md"
        assert skill_md.is_file(), f"{skill_dir.name}: no SKILL.md"
        frontmatter = _frontmatter(skill_md)

        assert frontmatter.get("name") == skill_dir.name, (
            f"{skill_md}: frontmatter name '{frontmatter.get('name')}' must equal directory name '{skill_dir.name}'"
        )
        description = frontmatter.get("description")
        assert isinstance(description, str) and description.strip(), f"{skill_md}: description must be non-empty"

        bucket = frontmatter.get("bucket")
        assert bucket in VALID_BUCKETS, f"{skill_md}: bucket '{bucket}' must be one of {sorted(VALID_BUCKETS)}"

        status = frontmatter.get("status")
        assert status in VALID_STATUSES, f"{skill_md}: status '{status}' must be one of {sorted(VALID_STATUSES)}"


# Keys Claude Code reads (code.claude.com/docs/en/skills.md, "Frontmatter reference"). Anything
# else goes under metadata: — claude.ai and Agent Skills packaging reject unknown top-level keys.
CLAUDE_FRONTMATTER_KEYS = {
    "name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
    "user-invocable", "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent",
    "background", "hooks", "paths", "shell", "metadata", "license", "compatibility",
}


@pytest.mark.unit
@pytest.mark.parametrize(
    "skill_md",
    sorted([*SKILLS_DIR.glob("*/SKILL.md"), *(REPO_ROOT / "harness" / "projects").glob("*/skills/*/SKILL.md")]),
    ids=lambda path: f"{path.parents[2].name}/{path.parent.name}" if path.parents[1].name == "skills" else path.parent.name,
)
def test_frontmatter_uses_only_keys_claude_code_reads(skill_md: Path):
    unknown = sorted(set(_top_level_keys(skill_md)) - CLAUDE_FRONTMATTER_KEYS)
    assert not unknown, f"{skill_md}: move {unknown} under metadata:"


@pytest.mark.unit
def test_skill_names_are_unique():
    names = [d.name for d in _skill_dirs()]
    duplicates = {n for n in names if names.count(n) > 1}
    assert not duplicates, f"duplicate skill directory names: {sorted(duplicates)}"


@pytest.mark.unit
def test_every_promoted_skill_registered():
    claude_md_text = CLAUDE_MD.read_text()
    readme_text = README_MD.read_text()
    ask_devkit_text = ASK_DEVKIT_SKILL.read_text()

    for skill_dir in _skill_dirs():
        frontmatter = _frontmatter(skill_dir / "SKILL.md")
        if frontmatter.get("status") == "deprecated":
            continue
        name = skill_dir.name
        token = f"/{name}"

        assert re.search(rf"(?<![\w/-]){re.escape(token)}(?![\w-])", claude_md_text), (
            f"{name} missing from harness/common/CLAUDE.md"
        )
        assert re.search(rf"(?<![\w/-]){re.escape(token)}(?![\w-])", readme_text), f"{name} missing from README.md"
        assert re.search(rf"(?<![\w/-]){re.escape(token)}(?![\w-])", ask_devkit_text), (
            f"{name} missing from harness/common/skills/ask-devkit/SKILL.md"
        )


@pytest.mark.unit
def test_deprecated_skills_absent_from_ask_devkit():
    ask_devkit_text = ASK_DEVKIT_SKILL.read_text()
    for skill_dir in _skill_dirs():
        frontmatter = _frontmatter(skill_dir / "SKILL.md")
        if frontmatter.get("status") != "deprecated":
            continue
        name = skill_dir.name
        token = f"/{name}"
        assert not re.search(rf"(?<![\w/-]){re.escape(token)}(?![\w-])", ask_devkit_text), (
            f"deprecated skill {name} must not appear in ask-devkit/SKILL.md"
        )


def _budgeted_lines(text: str, skill: str) -> list[str]:
    """SKILL.md lines that count toward the budget. A gate skill's guardrail sections are exempt
    (they must stay in context to work) and capped at 30 lines in test_skill_guardrails.py."""
    # The `metadata:` header only regroups keys that used to sit at top level; it adds no content.
    text = "\n".join(line for line in text.splitlines() if line != "metadata:")
    if skill not in GATE_SKILLS:
        return text.splitlines()
    guardrails = ("## Common Rationalizations", "## Red Flags", "## Verification")
    counted, in_guardrail = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            in_guardrail = line.strip() in guardrails
        if not in_guardrail:
            counted.append(line)
    while counted and not counted[-1].strip():
        counted.pop()
    return counted


@pytest.mark.unit
def test_skill_md_line_budget():
    for skill_dir in _skill_dirs():
        if skill_dir.name in GRANDFATHERED:
            continue
        skill_md = skill_dir / "SKILL.md"
        line_count = len(_budgeted_lines(skill_md.read_text(), skill_dir.name))
        assert line_count <= 100, (
            f"{skill_md}: {line_count} lines exceeds the 100-line SKILL.md budget "
            f"(add {skill_dir.name} to GRANDFATHERED only if it's a real pre-existing violator)"
        )


@pytest.mark.unit
def test_ported_skills_have_no_cross_skill_links():
    for name in PORTED_SKILLS:
        skill_dir = SKILLS_DIR / name
        for path in sorted(skill_dir.rglob("*")):
            if not path.is_file():
                continue
            text = path.read_text(errors="ignore")
            assert not _RELATIVE_LINK.search(text), f"{path}: contains a '../' cross-skill-folder link"


@pytest.mark.unit
def test_ported_skills_have_no_github_vocabulary():
    for name in PORTED_SKILLS:
        skill_dir = SKILLS_DIR / name
        for path in sorted(skill_dir.rglob("*")):
            if not path.is_file():
                continue
            text = path.read_text(errors="ignore")
            gh_match = _GH_WORD.search(text)
            assert gh_match is None, f"{path}: contains standalone 'gh' (GitHub CLI reference)"
            assert not _GITHUB.search(text), f"{path}: contains 'GitHub' text"
            assert not _PULL_REQUEST.search(text), f"{path}: contains 'pull request' text"


@pytest.mark.unit
def test_ported_skills_carry_upstream_attribution():
    for name in PORTED_SKILLS:
        frontmatter = _frontmatter(SKILLS_DIR / name / "SKILL.md")
        assert frontmatter.get("upstream"), f"{name}/SKILL.md: ported skill must carry upstream:"
        assert frontmatter.get("source") == "agent-devkit", f"{name}/SKILL.md: ported skill must carry source: agent-devkit"


@pytest.mark.unit
def test_user_invoked_ported_skills_disable_model_invocation():
    for name in USER_INVOKED_PORTED:
        skill_md = SKILLS_DIR / name / "SKILL.md"
        frontmatter = _frontmatter(skill_md)
        assert frontmatter.get("disable-model-invocation") is True, (
            f"{skill_md}: user-invoked skill must set disable-model-invocation: true"
        )
        description = frontmatter.get("description", "")
        assert "use when" not in description.lower(), f"{skill_md}: user-invoked skill description must not contain 'Use when'"


@pytest.mark.unit
def test_model_invoked_ported_skills_have_trigger_phrases():
    for name in MODEL_INVOKED_PORTED:
        skill_md = SKILLS_DIR / name / "SKILL.md"
        frontmatter = _frontmatter(skill_md)
        assert not frontmatter.get("disable-model-invocation"), (
            f"{skill_md}: model-invoked skill must not set disable-model-invocation"
        )
        description = frontmatter.get("description", "")
        assert "use when" in description.lower(), f"{skill_md}: model-invoked skill description must contain 'Use when'"
        triggers = description.lower().split("use when", 1)[1]
        assert re.search(r'"[^"]+"', triggers), f"{skill_md}: 'Use when' clause must list quoted trigger phrases"


@pytest.mark.unit
def test_frontmatter_parser_handles_crlf_and_lf(tmp_path: Path):
    """The line-based parser (no PyYAML) must accept both line-ending styles."""
    lf_skill = tmp_path / "SKILL.md"
    lf_skill.write_text(
        "---\nname: foo\ndescription: LF fixture.\nstatus: promoted\n---\n\nBody.\n"
    )
    assert _frontmatter(lf_skill) == {
        "name": "foo",
        "description": "LF fixture.",
        "status": "promoted",
    }

    crlf_skill = tmp_path / "SKILL-crlf.md"
    crlf_skill.write_bytes(
        b"---\r\nname: foo\r\ndescription: CRLF fixture.\r\nstatus: promoted\r\n---\r\n\r\nBody.\r\n"
    )
    assert _frontmatter(crlf_skill) == {
        "name": "foo",
        "description": "CRLF fixture.",
        "status": "promoted",
    }


@pytest.mark.unit
def test_frontmatter_parser_ignores_status_mentioned_in_body(tmp_path: Path):
    """A `status:` line inside a fenced code block in the body (not the
    frontmatter) must not be picked up as the skill's status."""
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text(
        "---\n"
        "name: foo\n"
        "description: Fixture with no status field, just a bucket.\n"
        "bucket: engineering\n"
        "---\n\n"
        "# foo\n\n"
        "```\n"
        "status: deprecated\n"
        "```\n"
    )
    frontmatter = _frontmatter(skill_md)
    assert "status" not in frontmatter


@pytest.mark.unit
def test_every_devkit_skill_declares_source():
    project_skill_mds = sorted((REPO_ROOT / "harness" / "projects").glob("*/skills/*/SKILL.md"))
    common_skill_mds = [skill_dir / "SKILL.md" for skill_dir in _skill_dirs()]
    for skill_md in common_skill_mds + project_skill_mds:
        source = _frontmatter(skill_md).get("source")
        assert source == "agent-devkit", f"{skill_md}: must declare source: agent-devkit (got {source!r})"


@pytest.mark.unit
def test_guardrail_headings_do_not_exempt_a_non_gate_skill():
    text = "---\nname: x\n---\n" + "line\n" * 95 + "## Common Rationalizations\n" + "| \"a\" | b |\n" * 20
    assert len(_budgeted_lines(text, "not-a-gate-skill")) > 100
    assert len(_budgeted_lines(text, "review")) <= 100


@pytest.mark.unit
@pytest.mark.parametrize("metadata_block", ["  tools:\n    - Notion MCP\n", "  note: >-\n    folded text\n", "  status:\n"])
def test_metadata_values_must_be_single_line_strings(tmp_path: Path, metadata_block: str):
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text(f"---\nname: x\ndescription: d\nmetadata:\n{metadata_block}---\n")
    with pytest.raises(AssertionError, match="one-line"):
        _frontmatter(skill_md)
