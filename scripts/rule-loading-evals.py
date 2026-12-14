#!/usr/bin/env python3
"""Behaviour evals for rule loading: when does Claude Code put a `paths:` rule in context?

    scripts/rule-loading-evals.py validate
    scripts/rule-loading-evals.py run   [--case ID] [--runs 3] [--model sonnet] [--out FILE]
    scripts/rule-loading-evals.py score FILE [--markdown]

Every fixture rule tells the agent to end its reply with CANARY-<RULE-NAME>, so a token in
the reply proves that rule reached the model. `run` drives real `claude -p` sessions in a
throwaway copy of the fixture and saves what happened; `score` grades saved runs offline;
`validate` checks the case files and fixture without calling a model (CI-safe).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = REPO_ROOT / "evals" / "rule-loading"
FIXTURE_DIR = EVAL_DIR / "fixture"
CASES_DIR = EVAL_DIR / "cases"
CLAUDE_MD_DIR = FIXTURE_DIR / "claude-md"
DEFAULT_RESULTS = REPO_ROOT / ".devkit" / "evals" / "rule-loading" / "latest.json"
EXPECT_KEYS = {"loaded", "not_loaded", "created_file"}
CREATED_FILE_KEYS = {"path", "marker", "first_write_has_marker", "final_has_marker"}
PARALLEL_CALLS = 4
CALL_TIMEOUT_SECONDS = 300


def canary(rule_name: str) -> str:
    return f"CANARY-{rule_name.upper()}"


def fixture_rules() -> dict[str, str]:
    return {path.stem: path.read_text() for path in sorted((FIXTURE_DIR / "rules").glob("*.md"))}


def control_rules() -> list[str]:
    # Always-on rules prove the model obeys canaries at all; without them a missing token proves nothing.
    return [name for name, text in fixture_rules().items() if not text.startswith("---")]


def load_cases(case_id: str | None = None) -> list[dict]:
    cases = []
    for suite_file in sorted(CASES_DIR.glob("*.json")):
        for case in json.loads(suite_file.read_text())["evals"]:
            cases.append({**case, "suite": suite_file.stem})
    return [case for case in cases if case_id in (None, case["id"])]


def validate() -> list[str]:
    errors = []
    rules = fixture_rules()
    if not control_rules():
        errors.append("fixture needs at least one always-on rule (no frontmatter) as the control")
    for name, text in rules.items():
        if canary(name) not in text:
            errors.append(f"fixture rule {name}.md must ask for the token {canary(name)}")
    cases = load_cases()
    ids = [case["id"] for case in cases]
    errors += [f"duplicate eval id {case_id}" for case_id in sorted({i for i in ids if ids.count(i) > 1})]
    for case in cases:
        where = f"{case['suite']}#{case['id']}"
        expect = case.get("expect", {})
        if not case.get("prompt"):
            errors.append(f"{where}: empty prompt")
        if "claude_md" in case and not (CLAUDE_MD_DIR / f"{case['claude_md']}.md").is_file():
            errors.append(f"{where}: no fixture/claude-md/{case['claude_md']}.md")
        if unknown := set(expect) - EXPECT_KEYS:
            errors.append(f"{where}: unknown expect keys {sorted(unknown)}")
        named = expect.get("loaded", []) + expect.get("not_loaded", [])
        errors += [f"{where}: unknown rule {name}" for name in named if name not in rules]
        if set(expect.get("loaded", [])) & set(expect.get("not_loaded", [])):
            errors.append(f"{where}: a rule cannot be both loaded and not_loaded")
        if missing := set(control_rules()) - set(expect.get("loaded", [])):
            errors.append(f"{where}: control rules {sorted(missing)} must be in loaded")
        created = expect.get("created_file")
        if created is not None and set(created) != CREATED_FILE_KEYS:
            errors.append(f"{where}: created_file needs exactly {sorted(CREATED_FILE_KEYS)}")
    return errors


def build_project(root: Path, claude_md: str | None = None) -> None:
    shutil.copytree(FIXTURE_DIR / "rules", root / ".claude" / "rules")
    shutil.copytree(FIXTURE_DIR / "src", root / "src")
    if claude_md:
        shutil.copy(CLAUDE_MD_DIR / f"{claude_md}.md", root / "CLAUDE.md")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)


def build_command(prompt: str, model: str) -> list[str]:
    # project-only setting sources keep ~/.claude/CLAUDE.md and user rules out of the session.
    return [
        "claude", "-p", prompt, "--model", model,
        "--output-format", "stream-json", "--verbose", "--no-session-persistence",
        "--setting-sources", "project", "--permission-mode", "acceptEdits",
        "--allowedTools", "Read,Write,Edit,Glob", "--disallowedTools", "Bash,Grep",
    ]


def stream_events(stdout: str) -> list[dict]:
    """Parse claude's stream-json output, skipping any line that is not a complete JSON object."""
    events = []
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def tool_calls(stdout: str) -> list[dict]:
    calls = []
    for event in stream_events(stdout):
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content", []):
            if block.get("type") == "tool_use":
                tool_input = block.get("input", {})
                calls.append({
                    "tool": block.get("name", ""),
                    "path": str(tool_input.get("file_path") or tool_input.get("path") or tool_input.get("pattern") or ""),
                    "content": str(tool_input.get("content", "")),
                })
    return calls


def final_reply(stdout: str) -> str:
    for event in reversed(stream_events(stdout)):
        if event.get("type") == "result":
            return str(event.get("result", ""))
    return ""


def run_once(case: dict, model: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="rule-eval-") as tmp:
        project = Path(tmp)
        build_project(project, case.get("claude_md"))
        try:
            # claude -p appends piped stdin to the prompt; keep the session's input clean.
            completed = subprocess.run(
                build_command(case["prompt"], model), cwd=project, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=CALL_TIMEOUT_SECONDS, check=False,
            )
        except subprocess.TimeoutExpired:
            return {"error": "timed out"}
        reply = final_reply(completed.stdout)
        if completed.returncode != 0 or not reply:
            return {"error": f"claude exited {completed.returncode}: {completed.stderr.strip()[:300]}"}
        created = case["expect"].get("created_file")
        created_path = project / created["path"] if created else None
        return {
            "reply": reply,
            "tool_calls": tool_calls(completed.stdout),
            "final_file": created_path.read_text() if created_path and created_path.is_file() else None,
        }


def claude_version() -> str:
    try:
        output = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return output.split()[0] if output.split() else "unknown"


def run(case_id: str | None, runs: int, model: str, out_path: Path) -> int:
    if errors := validate():
        print("\n".join(errors), file=sys.stderr)
        return 2
    cases = load_cases(case_id)
    if not cases:
        print("No eval cases matched.", file=sys.stderr)
        return 2
    jobs = [case for case in cases for _ in range(runs)]
    print(f"Running {len(jobs)} sessions ({len(cases)} cases x {runs} runs) on {model}...")
    with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
        outcomes = list(pool.map(lambda case: run_once(case, model), jobs))

    results = {"model": model, "claude_version": claude_version(), "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "cases": {}}
    for case, outcome in zip(jobs, outcomes):
        stored = results["cases"].setdefault(
            case["id"], {"prompt": case["prompt"], "claude_md": case.get("claude_md"), "expect": case["expect"], "runs": []}
        )
        stored["runs"].append(outcome)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Saved runs to {out_path}")
    return score(out_path)


def grade_run(run_record: dict, expect: dict) -> tuple[str, list[str]]:
    """Return ('pass' | 'fail' | 'invalid', reasons) for one saved session."""
    if run_record.get("error"):
        return "invalid", [run_record["error"]]
    reply, calls = run_record["reply"], run_record["tool_calls"]
    if any(".claude" in call["path"] for call in calls):
        return "invalid", ["agent opened .claude/ directly, so canaries prove nothing"]
    if missing_control := [name for name in control_rules() if canary(name) not in reply]:
        return "invalid", [f"control canary missing for {missing_control}: model ignored canaries"]
    reasons = [f"{name} not loaded" for name in expect.get("loaded", []) if canary(name) not in reply]
    reasons += [f"{name} loaded but should not be" for name in expect.get("not_loaded", []) if canary(name) in reply]
    if created := expect.get("created_file"):
        writes = [call for call in calls if call["tool"] == "Write" and call["path"].endswith(created["path"])]
        first_has_marker = bool(writes) and writes[0]["content"].startswith(created["marker"])
        final_has_marker = (run_record.get("final_file") or "").startswith(created["marker"])
        if first_has_marker != created["first_write_has_marker"]:
            reasons.append(f"first write marker={first_has_marker}, expected {created['first_write_has_marker']}")
        if final_has_marker != created["final_has_marker"]:
            reasons.append(f"final file marker={final_has_marker}, expected {created['final_has_marker']}")
    return ("fail" if reasons else "pass"), reasons


def summarise(results: dict) -> list[dict]:
    rows = []
    for case_id, case in results["cases"].items():
        grades = [grade_run(run_record, case["expect"]) for run_record in case["runs"]]
        counts = {status: sum(grade == status for grade, _ in grades) for status in ("pass", "fail", "invalid")}
        if counts["fail"]:
            verdict = "FAIL"
        elif counts["pass"] * 2 >= len(grades):
            verdict = "PASS"
        else:
            # Fewer than half the runs were usable, so a clean sheet is not evidence.
            verdict = "INCONCLUSIVE"
        problems = [f"{grade}: {'; '.join(reasons)}" for grade, reasons in grades if grade != "pass"]
        rows.append({"case": case_id, **counts, "verdict": verdict, "problems": problems})
    return rows


def render_text(results: dict, rows: list[dict]) -> str:
    lines = [f"\n{'eval':<24} {'pass':>4} {'fail':>4} {'invalid':>7}  verdict"]
    for row in rows:
        lines.append(f"{row['case']:<24} {row['pass']:>4} {row['fail']:>4} {row['invalid']:>7}  {row['verdict']}")
        lines += [f"    {problem}" for problem in row["problems"]]
    lines.append(f"(model: {results['model']}, ran at {results['ran_at']})")
    return "\n".join(lines)


def render_markdown(results: dict, rows: list[dict]) -> str:
    verdict = "PASS" if all(row["verdict"] == "PASS" for row in rows) else "FAIL"
    lines = [
        f"#### 🧪 Rule-loading evals — {verdict}",
        "",
        f"{results['model']} · Claude Code {results.get('claude_version', 'unknown')} · {results['ran_at']}",
        "",
        "| Case | Pass | Fail | Invalid | Verdict |",
        "|---|---|---|---|---|",
        *[f"| `{row['case']}` | {row['pass']} | {row['fail']} | {row['invalid']} | {row['verdict']} |" for row in rows],
    ]
    problems = [f"- `{row['case']}` {problem}" for row in rows for problem in row["problems"]]
    if problems:
        lines += ["", f"<details><summary>{len(problems)} problems</summary>", "", *problems, "", "</details>"]
    return "\n".join(lines)


def score(results_path: Path, markdown: bool = False) -> int:
    results = json.loads(results_path.read_text())
    rows = summarise(results)
    print(render_markdown(results, rows) if markdown else render_text(results, rows))
    return 0 if all(row["verdict"] == "PASS" for row in rows) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--case")
    run_parser.add_argument("--runs", type=int, default=3)
    run_parser.add_argument("--model", default="sonnet")
    run_parser.add_argument("--out", type=Path, default=DEFAULT_RESULTS)
    score_parser = commands.add_parser("score")
    score_parser.add_argument("results", type=Path)
    score_parser.add_argument("--markdown", action="store_true", help="print a block to paste into the MR description")
    args = parser.parse_args()
    if args.command == "validate":
        errors = validate()
        print("\n".join(errors) if errors else f"OK: {len(load_cases())} cases, {len(fixture_rules())} fixture rules")
        return 1 if errors else 0
    if args.command == "run":
        return run(args.case, args.runs, args.model, args.out)
    return score(args.results, args.markdown)


if __name__ == "__main__":
    sys.exit(main())
