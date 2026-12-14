#!/usr/bin/env python3
"""Trigger evals: does each prompt route to the right skill, and not to its look-alike?

    scripts/skill-trigger-evals.py validate
    scripts/skill-trigger-evals.py rank  [--min-rank1 PERCENT]
    scripts/skill-trigger-evals.py run   [--skill NAME] [--runs 1] [--model sonnet] [--out FILE] [--min-pass 95]
    scripts/skill-trigger-evals.py score FILE [--min-pass 95] [--markdown]

`validate` (CI-safe) checks the case files and flags skill descriptions that read alike.
`rank` (CI-safe) ranks every prompt against every description lexically — a cheap proxy that
catches a description losing its trigger words. `run` installs the harness into a throwaway
project and records which skill a real `claude -p` session invokes; `score` grades saved runs.
A positive prompt passes when its skill is invoked; a negative prompt passes when it is not.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SKILLS = REPO_ROOT / "harness" / "common" / "skills"
CASES_DIR = REPO_ROOT / "evals" / "skill-triggers" / "cases"
DEFAULT_RESULTS = REPO_ROOT / ".devkit" / "evals" / "skill-triggers" / "latest.json"
MIN_POSITIVES = 3
MIN_NEGATIVES = 2
COLLISION_WARN = 0.15
COLLISION_ERROR = 0.4
DEFAULT_MIN_PASS = 95.0  # live routing is sampled, so one stray miss in ~50 prompts is noise
PARALLEL_CALLS = 4
CALL_TIMEOUT_SECONDS = 180
STOPWORDS = {
    "a", "an", "and", "or", "the", "to", "of", "in", "on", "for", "with", "is", "are",
    "be", "this", "that", "it", "its", "use", "when", "user", "says", "wants", "not", "as",
    "by", "from", "at", "into", "your", "you", "before", "after", "than", "then", "any",
    "all", "one", "each", "per", "via", "over", "about", "instead",
}


def frontmatter(skill_md: Path) -> dict[str, str]:
    lines = skill_md.read_text().splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, str] = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        top_level = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        nested = re.match(r"^\s+([A-Za-z_-]+):\s*(.*)$", line)
        if top_level:
            key, value = top_level.group(1), top_level.group(2).strip()
            if key != "metadata":
                fields[key] = "" if value in (">", "|", ">-", "|-") else unquote(value)
        elif key and key.startswith("metadata") and nested and len(line) - len(line.lstrip()) <= 2:
            # metadata: holds the devkit's own keys (status, bucket, ...); read them as if top-level.
            key = f"metadata.{nested.group(1)}"
            fields[nested.group(1)] = unquote(nested.group(2).strip())
        elif key and line.startswith((" ", "\t")):
            # A continuation: folded scalar text, or a list item under a metadata key.
            field_name = key.removeprefix("metadata.")
            if key != "metadata":
                fields[field_name] = f"{fields.get(field_name, '')} {line.strip()}".strip()
    return fields


def unquote(value: str) -> str:
    is_quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "'\""
    return value[1:-1] if is_quoted else value


def skill_index() -> dict[str, dict[str, str]]:
    skill_files = [*COMMON_SKILLS.glob("*/SKILL.md"), *(REPO_ROOT / "harness" / "projects").glob("*/skills/*/SKILL.md")]
    return {path.parent.name: frontmatter(path) for path in skill_files}


def routable_common_skills() -> dict[str, str]:
    """Description per common skill the model can pick on its own — the set every prompt competes in."""
    common = {path.parent.name for path in COMMON_SKILLS.glob("*/SKILL.md")}
    return {name: meta.get("description", "") for name, meta in skill_index().items() if name in common and is_invocable(meta)}


def is_invocable(meta: dict[str, str]) -> bool:
    return meta.get("disable-model-invocation") != "true" and meta.get("status") not in ("deprecated", "beta")


def load_cases(skill: str | None = None) -> list[dict]:
    suites = [json.loads(path.read_text()) for path in sorted(CASES_DIR.glob("*.json"))]
    return [suite for suite in suites if skill in (None, suite["skill"])]


def prompts_of(suite: dict) -> list[tuple[str, str, str]]:
    """(kind, prompt, expected) — expected is the suite skill for positives, the owner for negatives."""
    positives = [("positive", prompt, suite["skill"]) for prompt in suite.get("positive", [])]
    negatives = [("negative", item["prompt"], item["owner"]) for item in suite.get("negative", [])]
    return positives + negatives


def tokens(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOPWORDS and len(word) > 2]


def similarity(first: str, second: str) -> float:
    left, right = set(tokens(first)), set(tokens(second))
    return len(left & right) / len(left | right) if left | right else 0.0


def description_collisions() -> list[tuple[float, str, str]]:
    common = routable_common_skills()
    pairs = [(similarity(common[a], common[b]), a, b) for a, b in combinations(sorted(common), 2)]
    return sorted((pair for pair in pairs if pair[0] >= COLLISION_WARN), reverse=True)


def validate() -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    skills = skill_index()
    seen_prompts: Counter[str] = Counter()
    for path in sorted(CASES_DIR.glob("*.json")):
        suite = json.loads(path.read_text())
        name = suite.get("skill", "")
        if path.stem != name:
            errors.append(f"{path.name}: file name must match skill {name!r}")
        if name not in skills:
            errors.append(f"{path.name}: unknown skill {name!r}")
            continue
        invocable = is_invocable(skills[name])
        if not invocable and suite.get("positive"):
            errors.append(f"{name}: model invocation is disabled, so it cannot have positive prompts")
        if invocable and len(suite.get("positive", [])) < MIN_POSITIVES:
            errors.append(f"{name}: needs at least {MIN_POSITIVES} positive prompts")
        if len(suite.get("negative", [])) < MIN_NEGATIVES:
            errors.append(f"{name}: needs at least {MIN_NEGATIVES} negative prompts")
        for item in suite.get("negative", []):
            if item.get("owner") not in skills or item.get("owner") == name:
                errors.append(f"{name}: negative owner {item.get('owner')!r} must be another existing skill")
        seen_prompts.update(prompt for _, prompt, _ in prompts_of(suite))
    errors += [f"prompt used twice: {prompt!r}" for prompt, count in seen_prompts.items() if count > 1]
    for score_value, first, second in description_collisions():
        message = f"descriptions of {first} and {second} overlap {score_value:.0%}"
        (errors if score_value >= COLLISION_ERROR else warnings).append(message)
    return errors, warnings


def rank(min_rank1: float | None) -> int:
    skills = routable_common_skills()
    documents = {name: Counter(tokens(f"{name.replace('-', ' ')} {description}")) for name, description in skills.items()}
    document_frequency = Counter(word for counts in documents.values() for word in counts)

    def weight(counts: Counter[str]) -> dict[str, float]:
        return {word: count * math.log((1 + len(documents)) / (1 + document_frequency[word])) for word, count in counts.items()}

    weighted = {name: weight(counts) for name, counts in documents.items()}

    def cosine(query: dict[str, float], document: dict[str, float]) -> float:
        dot = sum(value * document.get(word, 0.0) for word, value in query.items())
        norm = math.sqrt(sum(v * v for v in query.values())) * math.sqrt(sum(v * v for v in document.values()))
        return dot / norm if norm else 0.0

    hits = total = 0
    for suite in load_cases():
        if suite["skill"] not in skills:
            continue
        for prompt in suite.get("positive", []):
            query = weight(Counter(tokens(prompt)))
            ranking = sorted(weighted, key=lambda name: cosine(query, weighted[name]), reverse=True)
            total += 1
            hits += ranking[0] == suite["skill"]
            if ranking[0] != suite["skill"]:
                print(f"  {suite['skill']:<24} ranked #{ranking.index(suite['skill']) + 1} behind {ranking[0]}: {prompt!r}")
    rate = 100 * hits / total if total else 0.0
    print(f"rank-1 rate: {hits}/{total} ({rate:.0f}%) — lexical proxy, see `run` for real routing")
    return 1 if min_rank1 is not None and rate < min_rank1 else 0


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


def invoked_skill(stdout: str) -> str | None:
    for event in stream_events(stdout):
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content", []):
            if block.get("type") == "tool_use" and block.get("name") == "Skill":
                return str(block.get("input", {}).get("skill", "")).split(":")[-1].lstrip("/")
    return None


def build_command(prompt: str, model: str) -> list[str]:
    # Only the Skill tool may run, and hooks are off: we observe routing, not the skill's work.
    return [
        "claude", "-p", prompt, "--model", model,
        "--output-format", "stream-json", "--verbose", "--no-session-persistence",
        "--setting-sources", "project", "--settings", '{"disableAllHooks": true}',
        "--allowedTools", "Skill",
        "--disallowedTools", "Bash,Read,Write,Edit,Glob,Grep,Agent,WebFetch,WebSearch",
        "--max-turns", "2",
    ]


def ask(prompt: str, model: str, project: Path) -> dict:
    """{"invoked": skill or None, "error": reason or None}. --max-turns ends sessions with a
    nonzero exit by design, so a session counts as broken only when it never produced a result."""
    try:
        completed = subprocess.run(
            build_command(prompt, model), cwd=project, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=CALL_TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"invoked": None, "error": "timed out"}
    events = stream_events(completed.stdout)
    if not any(event.get("type") == "result" for event in events):
        return {"invoked": None, "error": f"no result (exit {completed.returncode}): {completed.stderr.strip()[:200]}"}
    return {"invoked": invoked_skill(completed.stdout), "error": None}


def install_harness(project: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(project)],
        capture_output=True, text=True, check=True,
    )


def claude_version() -> str:
    try:
        output = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return output.split()[0] if output.split() else "unknown"


def run(skill: str | None, runs: int, model: str, out_path: Path, min_pass: float) -> int:
    errors, _ = validate()
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 2
    suites = load_cases(skill)
    if not suites:
        print("No case files matched.", file=sys.stderr)
        return 2
    jobs = [(suite["skill"], kind, prompt, expected) for suite in suites for kind, prompt, expected in prompts_of(suite)] * runs
    print(f"Running {len(jobs)} sessions on {model}...")
    with tempfile.TemporaryDirectory(prefix="skill-trigger-") as tmp, ThreadPoolExecutor(PARALLEL_CALLS) as pool:
        project = Path(tmp)
        install_harness(project)
        outcomes = list(pool.map(lambda job: ask(job[2], model, project), jobs))

    results = {"model": model, "claude_version": claude_version(), "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "prompts": []}
    for (suite_skill, kind, prompt, expected), outcome in zip(jobs, outcomes):
        results["prompts"].append({"skill": suite_skill, "kind": kind, "prompt": prompt, "expected": expected, **outcome})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Saved runs to {out_path}")
    return score(out_path, min_pass)


def passes(record: dict) -> bool:
    if record["kind"] == "positive":
        return record["invoked"] == record["skill"]
    return record["invoked"] != record["skill"]


def summarise(results: dict, min_pass: float) -> dict:
    # A broken session says nothing about routing; grading it would pass every negative prompt.
    invalid = [record for record in results["prompts"] if record.get("error")]
    graded = [record for record in results["prompts"] if not record.get("error")]
    rows = []
    for skill in sorted({record["skill"] for record in graded}):
        cells = []
        for kind in ("positive", "negative"):
            subset = [record for record in graded if record["skill"] == skill and record["kind"] == kind]
            cells.append(f"{sum(passes(r) for r in subset)}/{len(subset)}" if subset else "-")
        rows.append((skill, *cells))
    failures = [record for record in graded if not passes(record)]
    total = len(graded)
    rate = 100 * (total - len(failures)) / total if total else 0.0
    too_many_invalid = len(invalid) * 10 > len(results["prompts"])
    return {
        "rows": rows, "failures": failures, "invalid": invalid, "total": total, "rate": rate,
        "ok": total > 0 and rate >= min_pass and not too_many_invalid,
    }


def describe_failure(record: dict) -> str:
    if record["kind"] == "positive":
        return f"{record['skill']} positive → got {record['invoked'] or 'no skill'}"
    return f"{record['skill']} negative → got {record['skill']}, belongs to {record['expected']}"


def render_text(results: dict, summary: dict, min_pass: float) -> str:
    lines = [f"\n{'skill':<26} {'positive':>9} {'negative':>9}"]
    lines += [f"{skill:<26} {positive:>9} {negative:>9}" for skill, positive, negative in summary["rows"]]
    lines.append(
        f"\npassed {summary['total'] - len(summary['failures'])}/{summary['total']} ({summary['rate']:.0f}%, "
        f"need {min_pass:.0f}%), {len(summary['invalid'])} invalid (model: {results['model']}, ran at {results['ran_at']})"
    )
    lines += [f"  invalid  {record['error']}: {record['prompt']!r}" for record in summary["invalid"]]
    lines += [f"  {describe_failure(record)}: {record['prompt']!r}" for record in summary["failures"]]
    return "\n".join(lines)


def first_line(text: str) -> str:
    lines = text.splitlines() or [""]
    return lines[0] + (" …" if len(lines) > 1 else "")


def render_markdown(results: dict, summary: dict, min_pass: float) -> str:
    verdict = "PASS" if summary["ok"] else "FAIL"
    lines = [
        f"#### 🧪 Skill trigger evals — {verdict}",
        "",
        (
            f"{results['model']} · Claude Code {results.get('claude_version', 'unknown')} · {results['ran_at']} · "
            f"**{summary['total'] - len(summary['failures'])}/{summary['total']} ({summary['rate']:.0f}%)**, "
            f"need {min_pass:.0f}% · {len(summary['invalid'])} invalid"
        ),
        "",
        "| Skill | Positive | Negative |",
        "|---|---|---|",
        *[f"| `{skill}` | {positive} | {negative} |" for skill, positive, negative in summary["rows"]],
    ]
    misses = [f"- {describe_failure(record)}: \"{first_line(record['prompt'])}\"" for record in summary["failures"]]
    misses += [f"- invalid ({record['error']}): \"{first_line(record['prompt'])}\"" for record in summary["invalid"]]
    if misses:
        lines += ["", f"<details><summary>{len(misses)} misses</summary>", "", *misses, "", "</details>"]
    return "\n".join(lines)


def score(results_path: Path, min_pass: float = DEFAULT_MIN_PASS, markdown: bool = False) -> int:
    results = json.loads(results_path.read_text())
    summary = summarise(results, min_pass)
    print(render_markdown(results, summary, min_pass) if markdown else render_text(results, summary, min_pass))
    return 0 if summary["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    rank_parser = commands.add_parser("rank")
    rank_parser.add_argument("--min-rank1", type=float)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--skill")
    run_parser.add_argument("--runs", type=int, default=1)
    run_parser.add_argument("--model", default="sonnet")
    run_parser.add_argument("--out", type=Path, default=DEFAULT_RESULTS)
    run_parser.add_argument("--min-pass", type=float, default=DEFAULT_MIN_PASS)
    score_parser = commands.add_parser("score")
    score_parser.add_argument("results", type=Path)
    score_parser.add_argument("--min-pass", type=float, default=DEFAULT_MIN_PASS)
    score_parser.add_argument("--markdown", action="store_true", help="print a block to paste into the MR description")
    args = parser.parse_args()
    if args.command == "validate":
        errors, warnings = validate()
        for warning in warnings:
            print(f"warn: {warning}")
        print("\n".join(errors) if errors else f"OK: {len(load_cases())} case files")
        return 1 if errors else 0
    if args.command == "rank":
        return rank(args.min_rank1)
    if args.command == "run":
        return run(args.skill, args.runs, args.model, args.out, args.min_pass)
    return score(args.results, args.min_pass, args.markdown)


if __name__ == "__main__":
    sys.exit(main())
