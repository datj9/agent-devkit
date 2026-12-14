"""High-stakes skills carry their guardrails, routable skills carry trigger evals, and the impact ledger stays parseable."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from .skill_policy import GATE_SKILLS

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = REPO_ROOT / "harness" / "common" / "skills"
LEDGER = REPO_ROOT / "evals" / "skill-impact.md"
LEDGER_HEADER = "| Date | Skill | Attempted change | Before | After | Outcome |"
GUARDRAIL_BUDGET_LINES = 30

_spec = importlib.util.spec_from_file_location("skill_trigger_evals", REPO_ROOT / "scripts" / "skill-trigger-evals.py")
assert _spec and _spec.loader
skill_trigger_evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(skill_trigger_evals)


# Routable skills written before trigger evals existed. This list only shrinks:
# a new skill ships with evals/skill-triggers/cases/<name>.json instead of an entry here.
WITHOUT_TRIGGER_EVALS = frozenset({
    "claim", "code-simplification", "codebase-design", "context-engineering", "domain-modeling",
    "gap-check", "improve-codebase-architecture", "inbox", "post-gitlab-review", "prd-authoring",
    "prd-review", "prototype", "report-gitlab-issue", "request",
    "reverify-mr", "team", "test-plan-generator", "to-issues", "token-report",
    "ui-design-director", "visual-grounded-explainer", "wizard", "zoom-out",
})


def _section(text: str, heading: str) -> str:
    start = text.index(heading) + len(heading)
    following = re.search(r"^## ", text[start:], re.MULTILINE)
    return text[start:start + following.start()] if following else text[start:]


@pytest.mark.unit
@pytest.mark.parametrize("skill", sorted(GATE_SKILLS))
def test_gate_skill_has_rationalizations_red_flags_and_exit_checklist(skill: str) -> None:
    text = (SKILLS / skill / "SKILL.md").read_text()
    assert "## Common Rationalizations" in text and "## Red Flags" in text, f"/{skill} is missing a guardrail section"

    excuses = [line for line in _section(text, "## Common Rationalizations").splitlines() if line.startswith('| "')]
    flags = [line for line in _section(text, "## Red Flags").splitlines() if line.startswith("- ")]
    checks = [line for line in _section(text, GATE_SKILLS[skill]).splitlines() if line.startswith("- [ ]")]
    assert len(excuses) >= 3, f"/{skill}: at least 3 rationalizations, each quoting the excuse"
    assert len(flags) >= 3, f"/{skill}: at least 3 red flags"
    assert len(checks) >= 3, f"/{skill}: at least 3 exit checks"


@pytest.mark.unit
@pytest.mark.parametrize("skill", sorted(GATE_SKILLS))
def test_guardrails_stay_within_their_line_budget(skill: str) -> None:
    text = (SKILLS / skill / "SKILL.md").read_text()
    headings = ["## Common Rationalizations", "## Red Flags"]
    if GATE_SKILLS[skill] == "## Verification":
        headings.append("## Verification")
    guardrail_lines = sum(len([line for line in _section(text, heading).splitlines() if line.strip()]) for heading in headings)
    assert guardrail_lines <= GUARDRAIL_BUDGET_LINES, f"/{skill} guardrails use {guardrail_lines} lines"


@pytest.mark.unit
def test_every_routable_skill_has_trigger_evals_or_is_grandfathered() -> None:
    routable = set(skill_trigger_evals.routable_common_skills())
    with_cases = {suite["skill"] for suite in skill_trigger_evals.load_cases()}
    missing = sorted(routable - with_cases - WITHOUT_TRIGGER_EVALS)
    assert not missing, f"add evals/skill-triggers/cases/<skill>.json for: {missing}"


@pytest.mark.unit
def test_grandfather_list_only_holds_skills_still_without_evals() -> None:
    routable = set(skill_trigger_evals.routable_common_skills())
    with_cases = {suite["skill"] for suite in skill_trigger_evals.load_cases()}
    assert not WITHOUT_TRIGGER_EVALS - routable, "remove skills that no longer exist or are not routable"
    assert not WITHOUT_TRIGGER_EVALS & with_cases, "remove skills that now have trigger evals"


@pytest.mark.unit
def test_impact_ledger_rows_are_well_formed() -> None:
    lines = LEDGER.read_text().splitlines()
    assert LEDGER_HEADER in lines, "keep the ledger header exactly as written"
    rows = lines[lines.index(LEDGER_HEADER) + 2:]
    for row in filter(None, rows):
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert len(cells) == 6, f"ledger row needs 6 cells: {row}"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", cells[0]), f"ledger date must be YYYY-MM-DD: {row}"
        assert cells[1] in skill_trigger_evals.skill_index(), f"unknown skill in ledger: {row}"
