#!/usr/bin/env python3
"""Behaviour evals: does a skill change what the agent produces, compared with no skill?

    scripts/skill-behaviour-evals.py validate
    scripts/skill-behaviour-evals.py run   [--skill NAME | --case ID] [--runs 3] [--model sonnet] [--out FILE]
    scripts/skill-behaviour-evals.py score FILE [--markdown]

Each case runs one fixture three ways in a throwaway git repo: `no_harness` (plain Claude Code,
plain-words prompt), `baseline` (harness installed, the skill deleted, same prompt) and
`with_skill` (harness installed, the skill's own prompt). All replies are graded against the same
assertions: baseline minus no_harness is what the rest of the devkit adds, with_skill minus
baseline is what the skill itself adds. Live runs cost tokens.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = REPO_ROOT / "evals" / "skill-behaviour"
CASES_DIR = EVAL_DIR / "cases"
FIXTURES_DIR = EVAL_DIR / "fixtures"
SKILLS_DIR = REPO_ROOT / "harness" / "common" / "skills"
DEFAULT_RESULTS = REPO_ROOT / ".devkit" / "evals" / "skill-behaviour" / "latest.json"
ASSERTION_TYPES = {"contains", "contains_any", "not_contains", "regex"}
VARIANTS = ("no_harness", "baseline", "with_skill")
PROMPTED_VARIANTS = ("baseline", "with_skill")  # no_harness reuses the baseline prompt
PARALLEL_CALLS = 2
CALL_TIMEOUT_SECONDS = 900
GIT_IDENTITY = ["-c", "user.name=eval", "-c", "user.email=eval@example.invalid"]


def load_cases(skill: str | None = None, case_id: str | None = None) -> list[dict]:
    cases = [json.loads(path.read_text()) for path in sorted(CASES_DIR.glob("*.json"))]
    return [case for case in cases if skill in (None, case["skill"]) and case_id in (None, case["id"])]


def validate() -> list[str]:
    errors = []
    for path in sorted(CASES_DIR.glob("*.json")):
        case = json.loads(path.read_text())
        where = path.name
        if path.stem != case.get("id"):
            errors.append(f"{where}: file name must match id {case.get('id')!r}")
        if not (SKILLS_DIR / case.get("skill", "") / "SKILL.md").is_file():
            errors.append(f"{where}: unknown skill {case.get('skill')!r}")
        fixture = FIXTURES_DIR / case.get("fixture", "")
        if not (fixture / "base").is_dir() or not (fixture / "change").is_dir():
            errors.append(f"{where}: fixture {case.get('fixture')!r} needs base/ and change/")
        prompts = case.get("prompts", {})
        if set(prompts) != set(PROMPTED_VARIANTS) or not all(prompts.values()):
            errors.append(f"{where}: prompts needs non-empty {list(PROMPTED_VARIANTS)}")
        markers = case.get("skill_markers", [])
        if not isinstance(markers, list) or not all(isinstance(marker, str) and marker for marker in markers):
            errors.append(f"{where}: skill_markers must be a list of non-empty strings")
        ids = [assertion.get("id") for assertion in case.get("assertions", [])]
        if not any(assertion.get("discriminates") for assertion in case.get("assertions", [])):
            errors.append(f"{where}: mark at least one assertion \"discriminates\": true, or the case cannot show what the skill adds")
        if not ids or len(ids) != len(set(ids)):
            errors.append(f"{where}: assertions need unique ids")
        for assertion in case.get("assertions", []):
            if assertion.get("type") not in ASSERTION_TYPES:
                errors.append(f"{where}#{assertion.get('id')}: type must be one of {sorted(ASSERTION_TYPES)}")
            elif assertion["type"] == "regex":
                try:
                    re.compile(assertion["value"])
                except re.error as error:
                    errors.append(f"{where}#{assertion['id']}: bad regex ({error})")
    return errors


def passes(assertion: dict, answer: str) -> bool:
    kind, expected = assertion["type"], assertion["value"]
    lowered = answer.lower()
    if kind == "contains":
        return expected.lower() in lowered
    if kind == "contains_any":
        return any(option.lower() in lowered for option in expected)
    if kind == "not_contains":
        return expected.lower() not in lowered
    return re.search(expected, answer, re.MULTILINE) is not None


def build_project(root: Path, case: dict, variant: str) -> None:
    fixture = FIXTURES_DIR / case["fixture"]
    shutil.copytree(fixture / "base", root, dirs_exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    if variant != "no_harness":
        subprocess.run(["bash", str(REPO_ROOT / "install.sh"), "typescript", str(root)], capture_output=True, text=True, check=True)
    # Commit base + install together so the reviewed diff is the fixture change alone.
    subprocess.run(["git", *GIT_IDENTITY, "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", *GIT_IDENTITY, "commit", "-q", "-m", "base"], cwd=root, check=True)
    shutil.copytree(fixture / "change", root, dirs_exist_ok=True)
    if variant == "baseline":
        shutil.rmtree(root / ".claude" / "skills" / case["skill"])


def stream_events(stdout: str) -> list[dict]:
    events = []
    for line in stdout.splitlines():
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def run_once(case: dict, variant: str, model: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="skill-behaviour-") as tmp:
        project = Path(tmp)
        build_project(project, case, variant)
        started = time.monotonic()
        try:
            completed = subprocess.run(
                [
                    "claude", "-p", case["prompts"].get(variant, case["prompts"]["baseline"]), "--model", model,
                    "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                    "--setting-sources", "project", "--permission-mode", "acceptEdits",
                    "--allowedTools", "Bash,Read,Glob,Grep,Agent,Skill,Write,Edit,TodoWrite",
                    "--max-turns", "60",
                ],
                # claude -p appends piped stdin to the prompt; keep the session's input clean.
                cwd=project, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=CALL_TIMEOUT_SECONDS, check=False,
            )
        except subprocess.TimeoutExpired:
            return {"error": "timed out"}
        events = stream_events(completed.stdout)
        result = next((event for event in reversed(events) if event.get("type") == "result"), None)
        if result is None:
            return {"error": f"no result (exit {completed.returncode}): {completed.stderr.strip()[:200]}"}
        init = next((event for event in events if event.get("subtype") == "init"), {})
        # A slash command expands inline, so there is no Skill tool call to count. The evidence that
        # the project's skill ran is that it was listed at start and its own steps show up in tool calls.
        tool_inputs = " ".join(
            json.dumps(block.get("input", {}))
            for event in events if event.get("type") == "assistant"
            for block in event.get("message", {}).get("content", [])
            if block.get("type") == "tool_use"
        )
        return {
            "reply": str(result.get("result", "")),
            "skill_listed": case["skill"] in (init.get("skills") or []),
            "procedure_followed": any(marker in tool_inputs for marker in case.get("skill_markers", [])),
            "seconds": round(time.monotonic() - started),
            "cost_usd": result.get("total_cost_usd"),
        }


def claude_version() -> str:
    try:
        output = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return output.split()[0] if output.split() else "unknown"


def run(skill: str | None, case_id: str | None, runs: int, model: str, out_path: Path) -> int:
    if errors := validate():
        print("\n".join(errors), file=sys.stderr)
        return 2
    cases = load_cases(skill, case_id)
    if not cases:
        print("No cases matched.", file=sys.stderr)
        return 2
    jobs = [(case, variant) for case in cases for variant in VARIANTS for _ in range(runs)]
    print(f"Running {len(jobs)} sessions ({len(cases)} cases x {len(VARIANTS)} variants x {runs} runs) on {model}...")
    with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
        outcomes = list(pool.map(lambda job: run_once(job[0], job[1], model), jobs))

    results = {"model": model, "claude_version": claude_version(), "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "cases": {}}
    for (case, variant), outcome in zip(jobs, outcomes):
        stored = results["cases"].setdefault(
            case["id"], {"skill": case["skill"], "assertions": case["assertions"], **{v: [] for v in VARIANTS}}
        )
        stored[variant].append(outcome)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Saved runs to {out_path}")
    return score(out_path)


def rate(passed: int, runs: int) -> float:
    return passed / runs if runs else 0.0


def summarise(case: dict) -> dict:
    """Per assertion, how many valid runs of each variant passed; an assertion holds when most do."""
    valid = {variant: [run for run in case.get(variant, []) if not run.get("error")] for variant in VARIANTS}
    rows = []
    for assertion in case["assertions"]:
        counts = {variant: sum(passes(assertion, run["reply"]) for run in valid[variant]) for variant in VARIANTS}
        rows.append({"id": assertion["id"], "discriminates": assertion.get("discriminates", False), **counts})
    # Every assertion must hold with the skill; one marked "discriminates" must also beat the
    # baseline, so PASS means the skill added something rather than that the harness alone did.
    holds = bool(valid["with_skill"]) and all(
        row["with_skill"] * 2 > len(valid["with_skill"])
        and (not row["discriminates"] or row["with_skill"] / len(valid["with_skill"]) > rate(row["baseline"], len(valid["baseline"])))
        for row in rows
    )
    evidence = {
        key: {variant: sum(bool(run.get(key)) for run in valid[variant]) for variant in VARIANTS}
        for key in ("skill_listed", "procedure_followed")
    }
    errors = [run["error"] for variant in VARIANTS for run in case.get(variant, []) if run.get("error")]
    return {"rows": rows, "valid": {variant: len(valid[variant]) for variant in VARIANTS}, "holds": holds, "errors": errors, "evidence": evidence}


def render(results: dict, markdown: bool) -> str:
    lines = []
    for case_id, case in results["cases"].items():
        title = f"/{case.get('skill', case_id)} · {case_id}"
        summary = summarise(case)
        bare_n, base_n, skill_n = (summary["valid"][variant] for variant in VARIANTS)
        verdict = "PASS" if summary["holds"] else "FAIL"
        table = [(row["id"] + (" ↑" if row["discriminates"] else ""), row) for row in summary["rows"]]
        evidence = [("skill listed at start", summary["evidence"]["skill_listed"]),
                    ("skill's own steps ran", summary["evidence"]["procedure_followed"])]
        if markdown:
            lines += [f"#### 🧪 Skill behaviour evals — {title} {verdict}", "",
                      (f"{results['model']} · Claude Code {results.get('claude_version', 'unknown')} · {results['ran_at']}"
                       " · ↑ = must beat the no-skill column"), "",
                      "| Assertion | No devkit | Devkit, no skill | With skill |", "|---|---|---|---|"]
            lines += [
                f"| {cell} | {row.get('no_harness', 0)}/{bare_n} | {row['baseline']}/{base_n} | {row['with_skill']}/{skill_n} |"
                for cell, row in [(f"`{row['id']}`" + (" ↑" if row["discriminates"] else ""), row) for _, row in table]
                + [(f"_{label}_", row) for label, row in evidence]
            ]
        else:
            lines += [f"\n{title}: {verdict}", f"{'assertion':<28} {'no devkit':>10} {'no skill':>9} {'with':>6}"]
            lines += [
                f"{label:<28} {row.get('no_harness', 0):>6}/{bare_n:<3} {row['baseline']:>5}/{base_n:<3} {row['with_skill']:>2}/{skill_n:<3}"
                for label, row in table + evidence
            ]
        lines += [f"invalid run: {error}" for error in summary["errors"]]
    lines.append("" if markdown else f"(model: {results['model']}, ran at {results['ran_at']})")
    return "\n".join(lines)


def score(results_path: Path, markdown: bool = False) -> int:
    results = json.loads(results_path.read_text())
    print(render(results, markdown))
    return 0 if all(summarise(case)["holds"] for case in results["cases"].values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--skill")
    run_parser.add_argument("--case")
    run_parser.add_argument("--runs", type=int, default=3)
    run_parser.add_argument("--model", default="sonnet")
    run_parser.add_argument("--out", type=Path, default=DEFAULT_RESULTS)
    score_parser = commands.add_parser("score")
    score_parser.add_argument("results", type=Path)
    score_parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    if args.command == "validate":
        errors = validate()
        print("\n".join(errors) if errors else f"OK: {len(load_cases())} cases")
        return 1 if errors else 0
    if args.command == "run":
        return run(args.skill, args.case, args.runs, args.model, args.out)
    return score(args.results, args.markdown)


if __name__ == "__main__":
    sys.exit(main())
