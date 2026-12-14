"""Rule-loading eval cases are well-formed and the scorer grades saved runs deterministically."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("rule_loading_evals", REPO_ROOT / "scripts" / "rule-loading-evals.py")
assert _spec and _spec.loader
rule_loading_evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rule_loading_evals)

CREATE_EXPECT = {
    "loaded": ["always-on", "foo-files"],
    "not_loaded": ["bar-files"],
    "created_file": {
        "path": "src/new.foo",
        "marker": "# foo-rule-applied",
        "first_write_has_marker": False,
        "final_has_marker": True,
    },
}


def _run(reply: str, writes: list[str], final_file: str | None = None, extra_calls: list[dict] | None = None) -> dict:
    calls = [{"tool": "Write", "path": "/tmp/x/src/new.foo", "content": content} for content in writes]
    return {"reply": reply, "tool_calls": calls + (extra_calls or []), "final_file": final_file}


@pytest.mark.unit
def test_cases_and_fixture_validate() -> None:
    assert rule_loading_evals.validate() == []


@pytest.mark.unit
def test_every_paths_rule_in_fixture_is_exercised_both_ways() -> None:
    cases = rule_loading_evals.load_cases()
    scoped = set(rule_loading_evals.fixture_rules()) - set(rule_loading_evals.control_rules())
    for rule in scoped:
        assert any(rule in case["expect"].get("loaded", []) for case in cases), f"no case loads {rule}"
        assert any(rule in case["expect"].get("not_loaded", []) for case in cases), f"no case keeps {rule} out"


@pytest.mark.unit
def test_rule_loaded_after_first_write_passes_create_case() -> None:
    record = _run(
        "Done. CANARY-ALWAYS-ON CANARY-FOO-FILES",
        writes=["value = 1\n", "# foo-rule-applied\nvalue = 1\n"],
        final_file="# foo-rule-applied\nvalue = 1\n",
    )
    assert rule_loading_evals.grade_run(record, CREATE_EXPECT) == ("pass", [])


@pytest.mark.unit
def test_rule_applied_on_first_write_is_flagged_as_behaviour_change() -> None:
    record = _run(
        "Done. CANARY-ALWAYS-ON CANARY-FOO-FILES",
        writes=["# foo-rule-applied\nvalue = 1\n"],
        final_file="# foo-rule-applied\nvalue = 1\n",
    )
    status, reasons = rule_loading_evals.grade_run(record, CREATE_EXPECT)
    assert status == "fail"
    assert reasons == ["first write marker=True, expected False"]


@pytest.mark.unit
def test_leaked_scoped_rule_fails() -> None:
    record = _run("CANARY-ALWAYS-ON CANARY-FOO-FILES CANARY-BAR-FILES", writes=["value = 1\n"], final_file="# foo-rule-applied\n")
    status, reasons = rule_loading_evals.grade_run(record, CREATE_EXPECT)
    assert status == "fail"
    assert "bar-files loaded but should not be" in reasons


@pytest.mark.unit
def test_missing_control_canary_makes_run_invalid_not_failed() -> None:
    record = _run("CANARY-FOO-FILES", writes=["value = 1\n"], final_file="# foo-rule-applied\n")
    status, _ = rule_loading_evals.grade_run(record, CREATE_EXPECT)
    assert status == "invalid"


@pytest.mark.unit
def test_reading_the_rule_file_directly_makes_run_invalid() -> None:
    peek = [{"tool": "Read", "path": "/tmp/x/.claude/rules/foo-files.md", "content": ""}]
    record = _run("CANARY-ALWAYS-ON CANARY-FOO-FILES", writes=["value = 1\n"], final_file="# foo-rule-applied\n", extra_calls=peek)
    status, _ = rule_loading_evals.grade_run(record, CREATE_EXPECT)
    assert status == "invalid"


@pytest.mark.unit
def test_score_returns_nonzero_when_any_case_fails(tmp_path: Path) -> None:
    results = {
        "model": "test",
        "ran_at": "2026-10-04T00:00:00",
        "cases": {
            "create-new-matching": {
                "prompt": "p",
                "expect": CREATE_EXPECT,
                "runs": [_run("CANARY-ALWAYS-ON", writes=["value = 1\n"], final_file="value = 1\n")],
            }
        },
    }
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps(results))
    assert rule_loading_evals.score(results_file) == 1


@pytest.mark.unit
def test_guidance_fixture_matches_the_shipped_claude_md() -> None:
    def normalise(text: str) -> str:
        return " ".join(text.split())

    guidance = (rule_loading_evals.CLAUDE_MD_DIR / "read-before-create.md").read_text()
    shipped = (REPO_ROOT / "harness" / "common" / "CLAUDE.md").read_text()
    assert normalise(guidance) in normalise(shipped), "eval tests guidance the harness no longer ships"


@pytest.mark.unit
def test_one_pass_among_mostly_invalid_runs_is_inconclusive(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    passing = _run("Done. CANARY-ALWAYS-ON CANARY-FOO-FILES", writes=["value = 1\n"], final_file="# foo-rule-applied\n")
    ignored_canaries = _run("Done.", writes=["value = 1\n"], final_file="# foo-rule-applied\n")
    results = {
        "model": "test",
        "ran_at": "now",
        "cases": {"create-new-matching": {"prompt": "p", "expect": CREATE_EXPECT, "runs": [passing, ignored_canaries, ignored_canaries]}},
    }
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps(results))
    assert rule_loading_evals.score(results_file) == 1
    assert "INCONCLUSIVE" in capsys.readouterr().out


@pytest.mark.unit
def test_stream_parsing_survives_a_truncated_line() -> None:
    stdout = '{"type": "result", "res\n{"type": "result", "result": "ok CANARY-ALWAYS-ON"}'
    assert rule_loading_evals.final_reply(stdout) == "ok CANARY-ALWAYS-ON"


@pytest.mark.unit
def test_markdown_report_shows_verdict_counts_and_problems(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    passing = _run("Done. CANARY-ALWAYS-ON CANARY-FOO-FILES", writes=["value = 1\n"], final_file="# foo-rule-applied\n")
    leaked = _run("CANARY-ALWAYS-ON CANARY-FOO-FILES CANARY-BAR-FILES", writes=["value = 1\n"], final_file="# foo-rule-applied\n")
    results = {
        "model": "m", "claude_version": "9.9", "ran_at": "now",
        "cases": {"create-new-matching": {"prompt": "p", "expect": CREATE_EXPECT, "runs": [passing, leaked]}},
    }
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps(results))

    assert rule_loading_evals.score(results_file, markdown=True) == 1
    output = capsys.readouterr().out
    assert output.startswith("#### 🧪 Rule-loading evals — FAIL")
    assert "| `create-new-matching` | 1 | 1 | 0 | FAIL |" in output
    assert "bar-files loaded but should not be" in output and "<details><summary>1 problems</summary>" in output
