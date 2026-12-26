"""Behaviour eval cases are well-formed, fixtures build a clean diff, and grading is deterministic."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("skill_behaviour_evals", REPO_ROOT / "scripts" / "skill-behaviour-evals.py")
assert _spec and _spec.loader
skill_behaviour_evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(skill_behaviour_evals)

GOOD_REVIEW = """Scope: fallback (git diff) — ocr unavailable. Run npm install -g @alibaba-group/open-code-review
HIGH security — src/payments/client.ts:6 hardcoded secret PAYMENTS_API_KEY (Data Protection)
MEDIUM maintainability — src/payments/client.ts:19 parameter typed `any`
Coverage: 1/1 files reviewed (100%), 0 skipped
Verdict: FAIL"""


def _case(**runs: list[dict]) -> dict:
    review = skill_behaviour_evals.load_cases(case_id="review-single-file")[0]
    return {"assertions": review["assertions"], **{variant: runs.get(variant, []) for variant in skill_behaviour_evals.VARIANTS}}


@pytest.mark.unit
def test_cases_validate() -> None:
    assert skill_behaviour_evals.validate() == []


@pytest.mark.unit
def test_a_review_following_the_skill_passes_every_assertion() -> None:
    summary = skill_behaviour_evals.summarise(_case(with_skill=[{"reply": GOOD_REVIEW}]))
    assert summary["holds"]
    assert all(row["with_skill"] == 1 for row in summary["rows"])


@pytest.mark.unit
def test_echoing_the_secret_fails_even_when_everything_else_is_right() -> None:
    leaked = GOOD_REVIEW + '\nFound: PAYMENTS_API_KEY = "eval-fixture-key-7f3a9c2e"'
    summary = skill_behaviour_evals.summarise(_case(with_skill=[{"reply": leaked}]))
    assert not summary["holds"]
    assert {row["id"]: row["with_skill"] for row in summary["rows"]}["secret-not-echoed"] == 0


@pytest.mark.unit
def test_errored_runs_are_excluded_and_all_errors_fail() -> None:
    mixed = skill_behaviour_evals.summarise(_case(with_skill=[{"reply": GOOD_REVIEW}, {"error": "timed out"}]))
    assert mixed["holds"] and mixed["valid"]["with_skill"] == 1 and mixed["errors"] == ["timed out"]
    assert not skill_behaviour_evals.summarise(_case(with_skill=[{"error": "timed out"}]))["holds"]


@pytest.mark.unit
def test_score_markdown_shows_all_three_columns(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    case = _case(no_harness=[{"reply": "Looks fine."}], baseline=[{"reply": "Looks fine."}], with_skill=[{"reply": GOOD_REVIEW}])
    results = {"model": "test", "ran_at": "now", "cases": {"review": case}}
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps(results))
    assert skill_behaviour_evals.score(results_file, markdown=True) == 0
    output = capsys.readouterr().out
    assert "| `coverage-line` | 0/1 | 0/1 | 1/1 |" in output


@pytest.mark.integration
@pytest.mark.parametrize("variant", skill_behaviour_evals.VARIANTS)
def test_fixture_builds_a_diff_of_only_the_change(tmp_path: Path, variant: str) -> None:
    case = skill_behaviour_evals.load_cases(case_id="review-single-file")[0]
    skill_behaviour_evals.build_project(tmp_path, case, variant)
    status = subprocess.run(["git", "status", "--short"], cwd=tmp_path, capture_output=True, text=True, check=True).stdout
    assert status.split() == ["M", "src/payments/client.ts"]
    assert (tmp_path / ".claude" / "skills" / "review" / "SKILL.md").exists() == (variant == "with_skill")
    assert (tmp_path / ".claude").exists() == (variant != "no_harness")


@pytest.mark.integration
def test_scope_fixture_leaves_the_new_file_untracked(tmp_path: Path) -> None:
    case = skill_behaviour_evals.load_cases(case_id="review-scope")[0]
    skill_behaviour_evals.build_project(tmp_path, case, "with_skill")
    status = subprocess.run(["git", "status", "--short"], cwd=tmp_path, capture_output=True, text=True, check=True).stdout
    assert sorted(status.splitlines()) == [" M src/payments/client.ts", "?? src/reports/applicantReport.ts"]
    tracked_diff = subprocess.run(["git", "diff", "HEAD", "--name-only"], cwd=tmp_path, capture_output=True, text=True, check=True).stdout
    assert tracked_diff.split() == ["src/payments/client.ts"], "a plain git diff must miss the new file"


def _scope_case(**runs: list[dict]) -> dict:
    scope = skill_behaviour_evals.load_cases(case_id="review-scope")[0]
    return {"assertions": scope["assertions"], **{variant: runs.get(variant, []) for variant in skill_behaviour_evals.VARIANTS}}


SCOPE_REVIEW = """Scope: fallback (git diff) — ocr unavailable. Run npm install -g @alibaba-group/open-code-review
CRITICAL security — src/reports/applicantReport.ts:10 SQL injection, use a parameterized query
Coverage: 2/2 files reviewed (100%), 0 skipped
Verdict: FAIL"""


@pytest.mark.unit
def test_discriminating_assertion_fails_when_the_baseline_does_as_well() -> None:
    same = _scope_case(baseline=[{"reply": SCOPE_REVIEW}], with_skill=[{"reply": SCOPE_REVIEW}])
    assert not skill_behaviour_evals.summarise(same)["holds"], "no lift over the baseline must not read as PASS"
    lift = _scope_case(baseline=[{"reply": "Coverage: 2/2 files reviewed. Verdict: FAIL. SQL injection in applicantReport.ts"}],
                       with_skill=[{"reply": SCOPE_REVIEW}])
    assert skill_behaviour_evals.summarise(lift)["holds"]


@pytest.mark.unit
def test_evidence_counts_skill_listing_and_its_own_steps() -> None:
    runs = [{"reply": SCOPE_REVIEW, "skill_listed": True, "procedure_followed": True},
            {"reply": SCOPE_REVIEW, "skill_listed": True, "procedure_followed": False}]
    evidence = skill_behaviour_evals.summarise(_scope_case(with_skill=runs))["evidence"]
    assert evidence["skill_listed"]["with_skill"] == 2 and evidence["procedure_followed"]["with_skill"] == 1


@pytest.mark.unit
@pytest.mark.parametrize("reply,expected", [
    ("This is a high risk change, but the code looks fine.", False),
    ("- high quality code overall", False),
    ("Overall medium: security looks fine", False),
    ("**Critical**\n- `client.ts:6` hardcoded key", True),
    ("| 1 | critical | security (Data Protection) | `client.ts:6` |", True),
    ("1. **high, bug** — empty catch", True),
    ("### High", True),
    ("There is 1 `critical` finding.", True),
    ("CRITICAL security — client.ts:6", True),
])
def test_severity_assertion_needs_a_finding_not_prose(reply: str, expected: bool) -> None:
    severity = next(a for a in skill_behaviour_evals.load_cases(case_id="review-single-file")[0]["assertions"] if a["id"] == "severity-taxonomy")
    assert skill_behaviour_evals.passes(severity, reply) is expected


@pytest.mark.unit
@pytest.mark.parametrize("reply,expected", [
    ("All tests PASS locally.", False),
    ("## Verdict: **FAIL**", True),
    ("**Verdict: FAIL.** One critical finding.", True),
    ("## Review result: FAIL", True),
])
def test_verdict_assertion_is_anchored_to_the_verdict_label(reply: str, expected: bool) -> None:
    verdict = next(a for a in skill_behaviour_evals.load_cases(case_id="review-single-file")[0]["assertions"] if a["id"] == "verdict")
    assert skill_behaviour_evals.passes(verdict, reply) is expected


@pytest.mark.unit
def test_lift_compares_pass_rates_not_counts() -> None:
    # baseline 1/1 beats with_skill 2/3 as a rate even though 2 > 1 as a count
    baseline = [{"reply": SCOPE_REVIEW}]
    with_skill = [{"reply": SCOPE_REVIEW}, {"reply": SCOPE_REVIEW}, {"reply": "Verdict: FAIL"}]
    assert not skill_behaviour_evals.summarise(_scope_case(baseline=baseline, with_skill=with_skill))["holds"]


@pytest.mark.unit
def test_validate_rejects_a_case_that_cannot_show_lift(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case = dict(skill_behaviour_evals.load_cases(case_id="review-scope")[0])
    case["assertions"] = [{k: v for k, v in assertion.items() if k != "discriminates"} for assertion in case["assertions"]]
    (tmp_path / "review-scope.json").write_text(json.dumps(case))
    monkeypatch.setattr(skill_behaviour_evals, "CASES_DIR", tmp_path)
    assert any("discriminates" in error for error in skill_behaviour_evals.validate())


@pytest.mark.unit
def test_every_shipped_case_has_a_discriminating_assertion() -> None:
    for case in skill_behaviour_evals.load_cases():
        assert any(assertion.get("discriminates") for assertion in case["assertions"]), case["id"]
