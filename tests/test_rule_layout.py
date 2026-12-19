import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HARNESS = REPO_ROOT / "harness"
SHARED = HARNESS / "common" / "skills" / "_shared"
REFERENCES = HARNESS / "common" / "references"
RULE_REFERENCE = re.compile(r"(?<![\w.-])rules/(?:(typescript|python)/)?([\w-]+\.md)")
SHARED_REFERENCE = re.compile(r"skills/_shared/([\w.-]+\.md)")
INSTALLED_REFERENCE = re.compile(r"(?<![\w.-])(?:\.claude/|common/)?references/([\w.-]+\.md)")
RELATIVE_LINK = re.compile(r"\]\((?![a-z][a-z0-9+.-]*:|/|#)([^)#\s]+\.md)(?:#[^)]*)?\)")


def _harness_markdown() -> list[Path]:
    return [*HARNESS.rglob("*.md"), REPO_ROOT / "README.md"]


@pytest.mark.unit
def test_rule_references_point_at_existing_rules() -> None:
    # A bare rules/<file> is a top-level rule; language rules always live under rules/<language>/.
    top_level_dirs = [HARNESS / "common" / "rules", HARNESS / "deepseek" / "rules", *HARNESS.glob("projects/*/rules")]
    rule_names = {path.name for folder in top_level_dirs for path in folder.glob("*.md")}
    language_rules = {f"{path.parent.parent.name}/{path.name}" for path in HARNESS.glob("*/rules/*.md")}
    dangling = [
        f"{doc.relative_to(REPO_ROOT)}: rules/{match.group(1) + '/' if match.group(1) else ''}{match.group(2)}"
        for doc in _harness_markdown()
        for match in RULE_REFERENCE.finditer(doc.read_text())
        if (f"{match.group(1)}/{match.group(2)}" not in language_rules if match.group(1) else match.group(2) not in rule_names)
    ]
    assert not dangling, "References to rules that no longer exist:\n" + "\n".join(dangling)


@pytest.mark.unit
def test_shared_references_point_at_existing_files() -> None:
    dangling = [
        f"{doc.relative_to(REPO_ROOT)}: skills/_shared/{match.group(1)}"
        for doc in _harness_markdown()
        for match in SHARED_REFERENCE.finditer(doc.read_text())
        if not (SHARED / match.group(1)).is_file()
    ]
    assert not dangling, "References to missing shared standards:\n" + "\n".join(dangling)


@pytest.mark.unit
def test_reference_mentions_point_at_existing_references() -> None:
    # Skip a skill's own references/ folder and the devkit's root design docs.
    dangling = [
        f"{doc.relative_to(REPO_ROOT)}: references/{match.group(1)}"
        for doc in _harness_markdown()
        for match in INSTALLED_REFERENCE.finditer(doc.read_text())
        if not (REFERENCES / match.group(1)).is_file()
        and not (doc.parent / "references" / match.group(1)).is_file()
        and not (REPO_ROOT / "references" / match.group(1)).is_file()
    ]
    assert not dangling, "References to missing on-demand standards:\n" + "\n".join(dangling)


@pytest.mark.unit
def test_relative_links_between_rules_references_and_skills_resolve() -> None:
    linking_docs = [
        *(HARNESS / "common" / "agents").glob("*.md"),
        *(HARNESS / "common" / "rules").glob("*.md"),
        *REFERENCES.glob("*.md"),
        *SHARED.glob("*.md"),
        *(HARNESS / "common" / "skills").glob("*/SKILL.md"),
        *HARNESS.glob("*/rules/*.md"),
    ]
    broken = [
        f"{doc.relative_to(REPO_ROOT)}: {match.group(1)}"
        for doc in linking_docs
        for match in RELATIVE_LINK.finditer(doc.read_text())
        if not (doc.parent / match.group(1)).resolve().is_file()
    ]
    assert not broken, "Relative links that do not resolve:\n" + "\n".join(broken)


@pytest.mark.unit
def test_language_type_safety_rules_are_path_scoped() -> None:
    for language, glob in [("typescript", '"**/*.ts"'), ("python", '"**/*.py"')]:
        text = (HARNESS / language / "rules" / "type-safety.md").read_text()
        frontmatter = text.split("---", 2)[1]
        assert text.startswith("---\n") and "paths:" in frontmatter and glob in frontmatter


def _scope_globs(rule: Path) -> list[str]:
    frontmatter = rule.read_text().split("---", 2)[1]
    return re.findall(r'^\s*-\s*"([^"]+)"', frontmatter, re.MULTILINE)


@pytest.mark.unit
def test_hasura_pack_rule_does_not_match_frontend_client_queries() -> None:
    globs = _scope_globs(HARNESS / "packs" / "hasura" / "rules" / "hasura-graphql.md")
    assert globs, "hasura-graphql.md lost its paths: scope"
    assert all(glob.startswith("src/") for glob in globs), f"frontends keep .gql under packages/, keep backend-only globs: {globs}"


@pytest.mark.unit
def test_react_antd_pack_pins_the_jest_test_location() -> None:
    text = (HARNESS / "packs" / "react-antd" / "rules" / "react-antd.md").read_text()
    location = text.split("## Tests", 1)[1].split("##", 1)[0]
    assert "`test/<mirror of apps|packages path>" in location


@pytest.mark.unit
@pytest.mark.parametrize("language", ["typescript", "python"])
def test_testing_rules_stay_always_on(language: str) -> None:
    # Where a new test file goes must be known before its first Write; a paths: rule loads after it.
    assert not (HARNESS / language / "rules" / "testing.md").read_text().startswith("---")


@pytest.mark.unit
def test_every_reference_describes_what_it_covers_and_when_to_read_it() -> None:
    for reference in sorted(REFERENCES.glob("*.md")):
        text = reference.read_text()
        assert text.startswith("---\n"), f"{reference.name} has no frontmatter"
        frontmatter = text.split("---", 2)[1]
        match = re.search(r"^description: (.+)$", frontmatter, re.MULTILINE)
        assert match, f"{reference.name} has no description"
        assert "Read before " in match.group(1), f"{reference.name} description must say when to read it"
        assert ": " not in match.group(1), f"{reference.name} description must stay a plain YAML scalar"


@pytest.mark.unit
def test_paths_frontmatter_is_written_as_a_list() -> None:
    # install.sh and Claude Code both read `paths:` as a YAML list; an inline value is ignored.
    for rule in sorted(HARNESS.rglob("rules/**/*.md")):
        text = rule.read_text()
        if not text.startswith("---"):
            continue
        frontmatter = text.split("---", 2)[1]
        for line in frontmatter.splitlines():
            if line.startswith("paths:"):
                assert line.strip() == "paths:", f"{rule.relative_to(REPO_ROOT)}: put globs on '  - \"glob\"' lines"
                assert _scope_globs(rule), f"{rule.relative_to(REPO_ROOT)}: paths: has no globs"
