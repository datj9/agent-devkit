"""Skill policy shared by the manifest and guardrail tests."""

# Skills whose mistakes ship: they gate merges, write code, or touch git history.
# Value = the heading that holds the exit checklist (diagnose already had one).
# Only these may move guardrail sections out of the 100-line budget, and only they are capped at 30.
GATE_SKILLS = {
    "review": "## Verification",
    "tdd": "## Verification",
    "bugfix": "## Verification",
    "feature": "## Verification",
    "git-workflow": "## Verification",
    "diagnose": "## Phase 6 — Cleanup + handoff",
}
