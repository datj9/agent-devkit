"""evals-affected maps a branch's changes to the live eval suites it needs."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("evals_affected", REPO_ROOT / "scripts" / "evals-affected.py")
assert _spec and _spec.loader
evals_affected = importlib.util.module_from_spec(_spec)
# @dataclass resolves its module through sys.modules.
sys.modules[_spec.name] = evals_affected
_spec.loader.exec_module(evals_affected)

SKILL = "harness/common/skills/tdd/SKILL.md"


def _diff(*changed: str) -> str:
    return "--- a/x\n+++ b/x\n@@ -1 +1 @@\n" + "\n".join(changed)


# Trigger cases as on disk: skill -> owners of its negative prompts.
CASES = {
    "tdd": {"test-driven-development"},
    "test-driven-development": {"tdd"},
    "diagnose": {"debugging", "bugfix"},
    "bugfix": {"diagnose", "debugging"},
    "debugging": {"diagnose"},
}
INDEX = evals_affected.EvalIndex(trigger_cases=CASES)
REVIEW_INDEX = evals_affected.EvalIndex(
    behaviour_fixtures={"review": {"review-diff", "review-scope"}, "tdd": {"tdd-kata"}},
    behaviour_docs={"review": {"review-scope.md", "code-review-standard.md"}, "tdd": {"SPEC-FORMAT.md"}},
    behaviour_case_skills={"review-scope": "review", "review-single-file": "review"},
    behaviour_markers={"review": {"review-scope.md", "devkit-state.sh"}},
)


@pytest.mark.unit
def test_frontmatter_change_selects_the_skill_and_its_look_alike() -> None:
    plan = evals_affected.plan_for({SKILL: _diff("-description: old", "+description: new")}, set(), {SKILL}, INDEX)
    assert plan.trigger_skills == {"tdd", "test-driven-development"} and not plan.trigger_all and not plan.rule_loading


@pytest.mark.unit
def test_diagnose_change_also_reruns_bugfix_cases() -> None:
    diagnose = "harness/common/skills/diagnose/SKILL.md"
    plan = evals_affected.plan_for({diagnose: _diff("+  status: beta")}, set(), {diagnose}, INDEX)
    assert {"diagnose", "bugfix", "debugging"} <= plan.trigger_skills


@pytest.mark.unit
def test_body_only_skill_edit_needs_no_eval() -> None:
    plan = evals_affected.plan_for({SKILL: _diff("+## Red Flags", "+- something")}, set(), set(), INDEX)
    assert plan == evals_affected.Plan()


@pytest.mark.unit
def test_frontmatter_of_reads_folded_descriptions_and_metadata() -> None:
    before = "---\nname: q\ndescription: >-\n  Old wording\n---\nbody"
    after = "---\nname: q\ndescription: >-\n  New wording\n---\nbody"
    assert evals_affected.frontmatter_of(before) != evals_affected.frontmatter_of(after)
    assert evals_affected.frontmatter_of("no frontmatter") == ""


@pytest.mark.unit
def test_skill_without_trigger_cases_is_named_not_run() -> None:
    zoom = "harness/common/skills/zoom-out/SKILL.md"
    plan = evals_affected.plan_for({zoom: _diff("+description: x")}, set(), {zoom}, INDEX)
    assert plan.trigger_skills == set() and plan.trigger_without_cases == {"zoom-out"}
    text = evals_affected.render(plan, "main")
    assert "run --skill zoom-out" not in text and "no trigger cases yet for zoom-out" in text


@pytest.mark.unit
def test_install_sh_reruns_the_whole_trigger_suite() -> None:
    assert evals_affected.plan_for({"install.sh": _diff("+x")}, set()).trigger_all


@pytest.mark.unit
def test_rule_loading_readme_edit_needs_no_live_run() -> None:
    assert not evals_affected.plan_for({"evals/rule-loading/README.md": _diff("+x")}, set()).rule_loading
    assert evals_affected.plan_for({"evals/rule-loading/cases/paths-scoping.json": _diff("+x")}, set()).rule_loading


@pytest.mark.unit
def test_body_edit_of_a_skill_with_a_behaviour_eval_selects_it() -> None:
    review = "harness/common/skills/review/SKILL.md"
    plan = evals_affected.plan_for({review: _diff("+- [ ] a new exit check")}, set(), set(), REVIEW_INDEX)
    assert plan.behaviour_skills == {"review"} and not plan.trigger_skills


@pytest.mark.unit
def test_fixture_change_selects_every_case_using_it() -> None:
    fixture_file = "evals/skill-behaviour/fixtures/review-diff/change/src/payments/client.ts"
    plan = evals_affected.plan_for({fixture_file: _diff("+x")}, set(), set(), REVIEW_INDEX)
    assert plan.behaviour_skills == {"review"}


@pytest.mark.unit
def test_new_skill_and_new_case_file_are_selected() -> None:
    new_skill = "harness/projects/web/skills/create-queue/SKILL.md"
    case = "evals/skill-triggers/cases/bugfix.json"
    plan = evals_affected.plan_for({new_skill: "", case: _diff("+{}")}, {new_skill}, set(), INDEX)
    assert {"bugfix", "diagnose", "debugging"} <= plan.trigger_skills
    assert plan.trigger_without_cases == {"create-queue"}


@pytest.mark.unit
def test_claude_md_change_runs_both_whole_suites() -> None:
    plan = evals_affected.plan_for({"harness/common/CLAUDE.md": _diff("+a line")}, set())
    assert plan.trigger_all and plan.rule_loading


@pytest.mark.unit
def test_paths_edit_is_flagged_for_a_glob_check_not_an_eval() -> None:
    rule = "harness/typescript/rules/type-safety.md"
    plan = evals_affected.plan_for({rule: _diff('-  - "**/*.ts"', '+  - "src/**/*.ts"')}, set())
    assert plan.scope_changes == [rule] and not plan.rule_loading and not plan.trigger_skills


@pytest.mark.unit
def test_render_says_not_needed_when_nothing_applies() -> None:
    text = evals_affected.render(evals_affected.Plan(), "main")
    assert "skill-triggers: not needed" in text and "rule-loading: not needed" in text
    assert "--markdown" not in text


@pytest.mark.unit
def test_shared_doc_edit_selects_the_skills_that_name_it() -> None:
    shared = "harness/common/skills/_shared/review-scope.md"
    assert evals_affected.plan_for({shared: _diff("+x")}, set(), set(), REVIEW_INDEX).behaviour_skills == {"review"}
    reference = "harness/common/references/code-review-standard.md"
    assert evals_affected.plan_for({reference: _diff("+x")}, set(), set(), REVIEW_INDEX).behaviour_skills == {"review"}


@pytest.mark.unit
def test_behaviour_runner_or_installer_change_reruns_every_behaviour_case() -> None:
    for path in ("scripts/skill-behaviour-evals.py", "install.sh", "harness/common/CLAUDE.md"):
        assert evals_affected.plan_for({path: _diff("+x")}, set(), set(), REVIEW_INDEX).behaviour_skills == {"review", "tdd"}


@pytest.mark.unit
def test_deleted_behaviour_case_is_not_suggested() -> None:
    plan = evals_affected.plan_for({"evals/skill-behaviour/cases/gone.json": _diff("-{}")}, set(), set(), REVIEW_INDEX)
    assert plan.behaviour_skills == set()


@pytest.mark.unit
def test_behaviour_command_uses_three_runs() -> None:
    text = evals_affected.render(evals_affected.Plan(behaviour_skills={"review"}), "main")
    assert "run --skill review --runs 3" in text


@pytest.mark.unit
def test_load_index_reads_the_docs_review_names() -> None:
    index = evals_affected.load_index({})
    assert "review-scope.md" in index.behaviour_docs["review"]
    assert index.behaviour_case_skills["review-scope"] == "review"


@pytest.mark.unit
def test_a_skill_marker_file_edit_selects_its_skill() -> None:
    plan = evals_affected.plan_for({"harness/common/bin/devkit-state.sh": _diff("+x")}, set(), set(), REVIEW_INDEX)
    assert plan.behaviour_skills == {"review"}


@pytest.mark.unit
def test_load_index_reads_skill_markers() -> None:
    assert "devkit-state.sh" in evals_affected.load_index({}).behaviour_markers["review"]
