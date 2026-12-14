#!/usr/bin/env python3
"""Which live eval suites does this branch need? Prints the commands to run.

    scripts/evals-affected.py [--base REF]

Compares the working tree (committed, uncommitted and untracked changes) against the merge
base with REF (default: origin/HEAD, then main, then master). Live evals cost tokens, so
run only what a change can actually move — see evals/README.md.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_FILE = re.compile(r"^harness/(?:common|projects/[^/]+)/skills/([^/]+)/SKILL\.md$")
TRIGGER_CASE = re.compile(r"^evals/skill-triggers/cases/([^/]+)\.json$")
RULE_FILE = re.compile(r"^harness/.+/rules/.+\.md$")
TRIGGER_CASES = REPO_ROOT / "evals" / "skill-triggers" / "cases"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
# Whole-suite inputs: anything that changes how every prompt or rule is presented. The trigger
# runner installs the harness with install.sh, so it decides which skills compete.
SKILL_SUITE_INPUTS = ("scripts/skill-trigger-evals.py", "harness/common/CLAUDE.md", "install.sh")
RULE_SUITE_INPUTS = ("scripts/rule-loading-evals.py", "harness/common/CLAUDE.md")
RULE_SUITE_PREFIXES = ("evals/rule-loading/cases/", "evals/rule-loading/fixture/")
BEHAVIOUR_CASES = REPO_ROOT / "evals" / "skill-behaviour" / "cases"
BEHAVIOUR_CASE = re.compile(r"^evals/skill-behaviour/cases/([^/]+)\.json$")
BEHAVIOUR_FIXTURE = re.compile(r"^evals/skill-behaviour/fixtures/([^/]+)/")
# The behaviour runner installs the harness and grades with its own script.
BEHAVIOUR_SUITE_INPUTS = ("scripts/skill-behaviour-evals.py", "install.sh", "harness/common/CLAUDE.md")
# Docs a skill pulls in by name: an edit there changes the skill's behaviour without touching SKILL.md.
SKILL_DOC = re.compile(r"^harness/common/(?:skills/_shared|references)/([^/]+\.md)$")


@dataclass
class Plan:
    trigger_skills: set[str] = field(default_factory=set)
    trigger_all: bool = False
    trigger_without_cases: set[str] = field(default_factory=set)
    rule_loading: bool = False
    behaviour_skills: set[str] = field(default_factory=set)
    scope_changes: list[str] = field(default_factory=list)


def changed_lines(diff_text: str) -> list[str]:
    return [line[1:] for line in diff_text.splitlines() if line[:1] in "+-" and not line.startswith(("+++", "---"))]


@dataclass
class EvalIndex:
    """What the eval suites cover, read from disk once."""

    trigger_cases: dict[str, set[str]] = field(default_factory=dict)  # skill -> owners of its negatives
    behaviour_fixtures: dict[str, set[str]] = field(default_factory=dict)  # skill -> fixtures its cases use
    behaviour_docs: dict[str, set[str]] = field(default_factory=dict)  # skill -> _shared/references docs it names
    behaviour_case_skills: dict[str, str] = field(default_factory=dict)  # case id on disk -> skill
    behaviour_markers: dict[str, set[str]] = field(default_factory=dict)  # skill -> files its skill_markers name


def frontmatter_of(text: str) -> str:
    match = FRONTMATTER.match(text.replace("\r\n", "\n"))
    return match.group(1) if match else ""


def plan_for(
    diffs: dict[str, str],
    new_files: set[str],
    frontmatter_changed: set[str] | None = None,
    index: EvalIndex | None = None,
) -> Plan:
    """diffs maps each changed path to its unified diff; new_files are added or untracked paths;
    frontmatter_changed are SKILL.md paths whose frontmatter differs from the merge base."""
    frontmatter_changed = frontmatter_changed or set()
    index = index or EvalIndex()
    plan = Plan()
    for path, diff_text in diffs.items():
        edits = changed_lines(diff_text)
        is_new = path in new_files
        if path in SKILL_SUITE_INPUTS:
            plan.trigger_all = True
        if path in RULE_SUITE_INPUTS or path.startswith(RULE_SUITE_PREFIXES):
            plan.rule_loading = True
        if path in BEHAVIOUR_SUITE_INPUTS:
            plan.behaviour_skills |= set(index.behaviour_fixtures)
        # Any frontmatter key can move routing: description, name, status, disable-model-invocation.
        if (match := SKILL_FILE.match(path)) and (is_new or path in frontmatter_changed):
            plan.trigger_skills.add(match.group(1))
        if match := TRIGGER_CASE.match(path):
            plan.trigger_skills.add(match.group(1))
        # Trigger evals only read the description; a body edit is what behaviour evals catch.
        if (match := SKILL_FILE.match(path)) and match.group(1) in index.behaviour_fixtures:
            plan.behaviour_skills.add(match.group(1))
        if Path(path).name in {marker for markers in index.behaviour_markers.values() for marker in markers}:
            plan.behaviour_skills |= {skill for skill, markers in index.behaviour_markers.items() if Path(path).name in markers}
        if match := SKILL_DOC.match(path):
            plan.behaviour_skills |= {skill for skill, docs in index.behaviour_docs.items() if match.group(1) in docs}
        # A deleted case file has nothing left to run.
        if (match := BEHAVIOUR_CASE.match(path)) and match.group(1) in index.behaviour_case_skills:
            plan.behaviour_skills.add(index.behaviour_case_skills[match.group(1)])
        if match := BEHAVIOUR_FIXTURE.match(path):
            plan.behaviour_skills |= {skill for skill, fixtures in index.behaviour_fixtures.items() if match.group(1) in fixtures}
        if RULE_FILE.match(path) and (is_new or any(re.match(r'^(paths:|\s+- ")', line) for line in edits)):
            plan.scope_changes.append(path)
    # A routing change shows up in the look-alike's cases too, in both directions.
    look_alikes = set()
    for skill in plan.trigger_skills:
        look_alikes |= index.trigger_cases.get(skill, set())
        look_alikes |= {other for other, owners in index.trigger_cases.items() if skill in owners}
    selected = plan.trigger_skills | look_alikes
    plan.trigger_skills = {skill for skill in selected if skill in index.trigger_cases}
    plan.trigger_without_cases = selected - set(index.trigger_cases)
    return plan


def render(plan: Plan, base_label: str) -> str:
    lines = [f"Compared against {base_label}.", ""]
    if plan.trigger_all:
        lines += ["skill-triggers: whole suite", "  scripts/skill-trigger-evals.py run --runs 3"]
    elif plan.trigger_skills:
        lines.append(f"skill-triggers: {', '.join(sorted(plan.trigger_skills))}")
        lines += [f"  scripts/skill-trigger-evals.py run --skill {skill} --runs 3" for skill in sorted(plan.trigger_skills)]
    elif plan.trigger_without_cases:
        lines.append("skill-triggers: nothing runnable")
    else:
        lines.append("skill-triggers: not needed")
    if plan.trigger_without_cases and not plan.trigger_all:
        lines.append(f"  no trigger cases yet for {', '.join(sorted(plan.trigger_without_cases))} — add evals/skill-triggers/cases/<skill>.json")
    if plan.rule_loading:
        lines += ["rule-loading: whole suite", "  scripts/rule-loading-evals.py run --runs 3"]
    else:
        lines.append("rule-loading: not needed")
    if plan.behaviour_skills:
        lines.append(f"skill-behaviour: {', '.join(sorted(plan.behaviour_skills))} (slow: minutes per run)")
        lines += [f"  scripts/skill-behaviour-evals.py run --skill {skill} --runs 3" for skill in sorted(plan.behaviour_skills)]
    else:
        lines.append("skill-behaviour: not needed")
    if plan.scope_changes:
        lines += ["", "paths: changed — check the globs still match the target repo's files:"]
        lines += [f"  {path}" for path in sorted(plan.scope_changes)]
    if plan.trigger_all or plan.trigger_skills or plan.rule_loading or plan.behaviour_skills:
        lines += ["", "Add --markdown to `score` for a block to paste into the MR description."]
    return "\n".join(lines)


def load_index(trigger_cases: dict[str, set[str]]) -> EvalIndex:
    index = EvalIndex(trigger_cases=trigger_cases)
    for path in BEHAVIOUR_CASES.glob("*.json"):
        case = json.loads(path.read_text())
        index.behaviour_case_skills[path.stem] = case["skill"]
        index.behaviour_fixtures.setdefault(case["skill"], set()).add(case["fixture"])
        index.behaviour_markers.setdefault(case["skill"], set()).update(case.get("skill_markers", []))
    for skill in index.behaviour_fixtures:
        skill_md = REPO_ROOT / "harness" / "common" / "skills" / skill / "SKILL.md"
        named = set(re.findall(r"(?:_shared|references)/([\w.-]+\.md)", skill_md.read_text())) if skill_md.is_file() else set()
        index.behaviour_docs[skill] = named
    return index


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout


def git_show(ref: str, path: str) -> str:
    shown = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    return shown.stdout if shown.returncode == 0 else ""


def resolve_base(requested: str | None) -> str:
    candidates = [requested] if requested else ["origin/HEAD", "main", "master"]
    for candidate in candidates:
        verified = subprocess.run(["git", "rev-parse", "--verify", "--quiet", candidate], cwd=REPO_ROOT, capture_output=True, check=False)
        if verified.returncode == 0:
            return candidate
    raise SystemExit(f"no base ref found among {candidates}; pass --base")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", help="ref to compare against (default: origin/HEAD, main, master)")
    args = parser.parse_args()

    base = resolve_base(args.base)
    merge_base = git("merge-base", base, "HEAD").strip()
    tracked = [path for path in git("diff", "--name-only", merge_base).splitlines() if path]
    untracked = {path for path in git("ls-files", "--others", "--exclude-standard").splitlines() if path}
    added = {path for path in git("diff", "--name-only", "--diff-filter=A", merge_base).splitlines() if path}
    diffs = {path: git("diff", "-U0", merge_base, "--", path) for path in tracked}
    diffs.update({path: "" for path in untracked})
    frontmatter_changed = {
        path for path in tracked
        if SKILL_FILE.match(path) and (REPO_ROOT / path).is_file()
        and frontmatter_of(git_show(merge_base, path)) != frontmatter_of((REPO_ROOT / path).read_text())
    }
    trigger_cases = {
        case["skill"]: {item["owner"] for item in case.get("negative", [])}
        for case in (json.loads(path.read_text()) for path in TRIGGER_CASES.glob("*.json"))
    }

    plan = plan_for(diffs, added | untracked, frontmatter_changed, load_index(trigger_cases))
    print(render(plan, f"{base} (merge-base {merge_base[:7]})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
