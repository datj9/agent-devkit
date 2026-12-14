"""Skill trigger cases are well-formed, and parsing/scoring of saved runs is deterministic."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("skill_trigger_evals", REPO_ROOT / "scripts" / "skill-trigger-evals.py")
assert _spec and _spec.loader
skill_trigger_evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(skill_trigger_evals)

# Pairs whose descriptions point at each other ("use /x instead"); both sides need cases.
CONFUSABLE_PAIRS = [
    ("review", "quick-review"),
    ("tdd", "test-driven-development"),
    ("diagnose", "debugging"),
    ("grill-me", "grilling"),
    ("git-workflow", "git-collaboration"),
    ("resolving-merge-conflicts", "git-collaboration"),
    ("bugfix", "diagnose"),
]


def _stream(*events: dict) -> str:
    return "\n".join(json.dumps(event) for event in events)


def _skill_call(name: str) -> dict:
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": name}}]}}


@pytest.mark.unit
def test_cases_validate_without_errors() -> None:
    errors, _ = skill_trigger_evals.validate()
    assert errors == []


@pytest.mark.unit
@pytest.mark.parametrize("pair", CONFUSABLE_PAIRS, ids=lambda pair: "/".join(pair))
def test_both_sides_of_a_confusable_pair_have_cases_owned_by_each_other(pair: tuple[str, str]) -> None:
    suites = {suite["skill"]: suite for suite in skill_trigger_evals.load_cases()}
    for skill, other in (pair, pair[::-1]):
        assert skill in suites, f"add evals/skill-triggers/cases/{skill}.json"
        assert any(item["owner"] == other for item in suites[skill]["negative"]), f"{skill} needs a negative owned by {other}"


@pytest.mark.unit
def test_audit_cannot_be_model_invoked_so_quick_audit_guards_it() -> None:
    audit = skill_trigger_evals.skill_index()["audit"]
    assert not skill_trigger_evals.is_invocable(audit)
    quick_audit = next(suite for suite in skill_trigger_evals.load_cases() if suite["skill"] == "quick-audit")
    assert any(item["owner"] == "audit" for item in quick_audit["negative"])


@pytest.mark.unit
def test_frontmatter_reads_quoted_and_folded_descriptions(tmp_path: Path) -> None:
    quoted = tmp_path / "quoted.md"
    quoted.write_text("---\nname: x\ndescription: 'Does X. Use when \"x\".'\n---\nbody\n")
    folded = tmp_path / "folded.md"
    folded.write_text("---\nname: y\ndescription: >\n  Does Y\n  across lines.\nmetadata:\n  status: beta\n---\n")
    assert skill_trigger_evals.frontmatter(quoted)["description"] == 'Does X. Use when "x".'
    trailing = tmp_path / "trailing.md"
    trailing.write_text('---\ndescription: Use when the user says "ship it"\n---\n')
    assert skill_trigger_evals.frontmatter(trailing)["description"] == 'Use when the user says "ship it"'
    assert skill_trigger_evals.frontmatter(folded) == {"name": "y", "description": "Does Y across lines.", "status": "beta"}


@pytest.mark.unit
def test_invoked_skill_takes_the_first_skill_call_and_strips_plugin_prefix() -> None:
    stdout = _stream({"type": "system", "subtype": "init"}, _skill_call("agent-devkit:review"), _skill_call("tdd"))
    assert skill_trigger_evals.invoked_skill(stdout) == "review"
    assert skill_trigger_evals.invoked_skill(_stream({"type": "result", "result": "done"})) is None


@pytest.mark.unit
def test_positive_needs_its_skill_and_negative_needs_anything_else() -> None:
    positive = {"kind": "positive", "skill": "tdd", "expected": "tdd"}
    negative = {"kind": "negative", "skill": "tdd", "expected": "test-driven-development"}
    assert skill_trigger_evals.passes({**positive, "invoked": "tdd"})
    assert not skill_trigger_evals.passes({**positive, "invoked": None})
    assert skill_trigger_evals.passes({**negative, "invoked": None})
    assert not skill_trigger_evals.passes({**negative, "invoked": "tdd"})


@pytest.mark.unit
def test_score_fails_only_below_the_pass_threshold(tmp_path: Path) -> None:
    hit = {"skill": "tdd", "kind": "positive", "prompt": "p", "expected": "tdd", "invoked": "tdd"}
    miss = {**hit, "invoked": None}
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps({"model": "test", "ran_at": "now", "prompts": [hit] * 19 + [miss]}))
    assert skill_trigger_evals.score(results_file, min_pass=95) == 0
    assert skill_trigger_evals.score(results_file, min_pass=96) == 1


@pytest.mark.unit
def test_truncated_json_lines_are_skipped_not_fatal() -> None:
    stdout = '{"type": "assistant", "message": {"content": [\n' + _stream(_skill_call("debugging"))
    assert skill_trigger_evals.invoked_skill(stdout) == "debugging"


@pytest.mark.unit
def test_broken_sessions_are_invalid_and_do_not_pass_negatives(tmp_path: Path) -> None:
    negative = {"skill": "tdd", "kind": "negative", "prompt": "p", "expected": "test-driven-development", "invoked": None}
    broken = {**negative, "error": "no result (exit 1): not logged in"}
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps({"model": "test", "ran_at": "now", "prompts": [negative] * 9 + [broken] * 2}))
    assert skill_trigger_evals.score(results_file, min_pass=95) == 1, "2/11 invalid exceeds the 10% budget"
    results_file.write_text(json.dumps({"model": "test", "ran_at": "now", "prompts": [negative] * 19 + [broken]}))
    assert skill_trigger_evals.score(results_file, min_pass=95) == 0


@pytest.mark.unit
def test_markdown_report_shows_verdict_counts_and_misses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    hit = {"skill": "tdd", "kind": "positive", "prompt": "p", "expected": "tdd", "invoked": "tdd"}
    miss = {**hit, "prompt": "Build it test-first.\nWith detail", "invoked": None}
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps({"model": "m", "claude_version": "9.9", "ran_at": "now", "prompts": [hit, hit, miss]}))

    assert skill_trigger_evals.score(results_file, min_pass=95, markdown=True) == 1
    output = capsys.readouterr().out
    assert output.startswith("#### 🧪 Skill trigger evals — FAIL")
    assert "Claude Code 9.9" in output and "**2/3 (67%)**" in output
    assert "| `tdd` | 2/3 | - |" in output
    assert '<details><summary>1 misses</summary>' in output
    assert '"Build it test-first. …"' in output, "multi-line prompts collapse to their first line"


@pytest.mark.unit
def test_frontmatter_survives_a_list_under_metadata(tmp_path: Path) -> None:
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text("---\nname: n\ndescription: d\nmetadata:\n  status: beta\n  tools:\n    - Notion MCP\n---\n")
    fields = skill_trigger_evals.frontmatter(skill_md)
    assert fields["status"] == "beta" and fields["description"] == "d" and "metadata" not in fields
