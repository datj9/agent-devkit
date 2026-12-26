#!/usr/bin/env python3
"""Batch-post review findings to a pull request (MR on GitLab) - deterministic and model-proof.

Works on GitHub, GitLab and Bitbucket Cloud through the devkit forge adapter;
the forge is read from the PR URL.

The executing agent writes ONE findings JSON file and runs ONE command; every
error-prone step (URL parsing, diff-anchor computation, context old_line,
dedupe against existing threads, volume capping, position verification) is
code here, not model judgment. Safe to run with weak models.

Usage:
    post-review.py PR_URL FINDINGS_FILE [--dry-run]

FINDINGS_FILE is a JSON array. Each finding:
    {"file": "src/a.ts", "line": 91, "severity": "HIGH", "body": "..."}
    {"severity": "MEDIUM", "body": "PR-wide: tests missing"}   # no file -> general note

Rules enforced:
  - severity must be CRITICAL | HIGH | MEDIUM | LOW; unknown keys rejected
  - "file" and "line" come together or not at all
  - a finding whose file:line is not in the PR diff is NEVER force-posted
    inline - it goes into the single summary note instead
  - findings whose exact body already exists on the PR are skipped
  - more than 15 inline candidates -> only CRITICAL/HIGH stay inline, and if that
    still leaves more than 15 the worst 15 are kept; the rest are consolidated
    into ONE summary note. 15 is a ceiling, not a preference.
  - at most ONE general note per run; nothing is ever deleted or reposted

Exit codes: 0 all posted/skipped cleanly - 1 some posts failed - 2 bad input or
a failed precondition (nothing written).
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path


def _add_devkit_lib() -> None:
    """Put <harness>/lib (config loader + forge adapter) on sys.path."""
    harness = Path(__file__).resolve().parents[3]
    candidates = [harness / "lib", harness.parent / ".codex" / "lib", harness.parent / ".claude" / "lib"]
    if os.environ.get("AGENT_DEVKIT_LIB"):
        candidates.insert(0, Path(os.environ["AGENT_DEVKIT_LIB"]))
    for candidate in candidates:
        if (candidate / "forge" / "__init__.py").is_file():
            sys.path.insert(0, str(candidate))
            return
    raise SystemExit("ERROR: devkit lib not found (<harness>/lib/forge); reinstall agent-devkit or set AGENT_DEVKIT_LIB")


_add_devkit_lib()

from forge import get_forge, parse_pr_url  # noqa: E402
from forge.base import Anchor, ForgeError, build_anchor_map  # noqa: E402

ALLOWED_SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
ALLOWED_KEYS = {"file", "line", "severity", "body"}
MAX_INLINE = 15
SEVERITY_PREFIX = {
    "CRITICAL": "**[CRITICAL]** ",
    "HIGH": "**[HIGH]** ",
    "MEDIUM": "**[MEDIUM]** ",
    "LOW": "**[Suggestion]** ",
}


@dataclass(frozen=True)
class Finding:
    severity: str
    body: str
    file: str | None
    line: int | None

    @property
    def full_body(self) -> str:
        return SEVERITY_PREFIX[self.severity] + self.body


def load_findings(path: str) -> tuple[list[Finding], list[str]]:
    """Parse and strictly validate the findings file. Returns (findings, errors)."""
    errors: list[str] = []
    try:
        with open(path) as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"cannot read findings file {path!r}: {exc}"]

    if not isinstance(raw, list):
        return [], ["findings file must be a JSON array of finding objects"]

    findings: list[Finding] = []
    for index, item in enumerate(raw):
        where = f"finding[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object")
            continue
        unknown = set(item) - ALLOWED_KEYS
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)} - allowed: {sorted(ALLOWED_KEYS)}")
            continue
        severity = item.get("severity")
        body = item.get("body")
        file_path = item.get("file")
        line = item.get("line")
        if severity not in ALLOWED_SEVERITIES:
            errors.append(f"{where}: severity must be one of {ALLOWED_SEVERITIES}, got {severity!r}")
            continue
        if not isinstance(body, str) or not body.strip():
            errors.append(f"{where}: body must be a non-empty string")
            continue
        if (file_path is None) != (line is None):
            errors.append(f"{where}: 'file' and 'line' must be provided together (or both omitted)")
            continue
        if file_path is not None and (not isinstance(file_path, str) or not file_path.strip()):
            errors.append(f"{where}: file must be a non-empty string")
            continue
        if line is not None and (not isinstance(line, int) or isinstance(line, bool) or line < 1):
            errors.append(f"{where}: line must be a positive integer")
            continue
        findings.append(Finding(severity=severity, body=body.strip(), file=file_path, line=line))
    return findings, errors


@dataclass(frozen=True)
class Plan:
    inline: list[tuple[Finding, Anchor]]
    general: list[Finding]  # fileless + unanchorable + demoted-over-cap
    skipped: list[Finding]  # already on the PR


def build_plan(
    findings: list[Finding],
    anchors: dict[tuple[str, int], Anchor],
    existing_bodies: set[str],
) -> Plan:
    inline: list[tuple[Finding, Anchor]] = []
    general: list[Finding] = []
    skipped: list[Finding] = []
    for finding in findings:
        if finding.full_body in existing_bodies:
            skipped.append(finding)
        elif finding.file is None or finding.line is None:
            general.append(finding)
        elif (finding.file, finding.line) in anchors:
            inline.append((finding, anchors[(finding.file, finding.line)]))
        else:
            general.append(finding)  # not in the PR diff - never force-post inline
    if len(inline) > MAX_INLINE:
        keep = [pair for pair in inline if pair[0].severity in ("CRITICAL", "HIGH")]
        demoted = [pair[0] for pair in inline if pair[0].severity not in ("CRITICAL", "HIGH")]
        inline = keep
        general = general + demoted
    if len(inline) > MAX_INLINE:
        # Severity alone does not bound the count: 40 HIGH findings survive the
        # demotion above and would post 40 threads. Every one of them notifies
        # the whole PR, so the cap has to be a real ceiling - worst first, the
        # tail goes to the summary note.
        inline.sort(key=lambda pair: ALLOWED_SEVERITIES.index(pair[0].severity))
        general = general + [pair[0] for pair in inline[MAX_INLINE:]]
        inline = inline[:MAX_INLINE]
    return Plan(inline=inline, general=general, skipped=skipped)


def general_note_body(findings: list[Finding]) -> str:
    lines = ["**Review findings (not line-anchored)**", ""]
    for finding in findings:
        location = f"`{finding.file}:{finding.line}` - " if finding.file else ""
        lines.append(f"- {location}{finding.full_body}")
    return "\n".join(lines)


def post_inline(backend, ref, meta, finding: Finding, anchor: Anchor) -> bool:
    """Post one anchored comment; True only when it landed anchored."""
    try:
        comment = backend.post_inline(ref, meta, finding.file, anchor, finding.full_body)
    except ForgeError as exc:
        # A refused write is FAIL, never NOPOS: "landed unanchored - do NOT
        # repost" is a claim about a comment that exists.
        print(f"FAIL  {finding.file}:{finding.line} :: {exc}", file=sys.stderr)
        return False
    if comment.anchored:
        print(f"OK    {finding.file}:{finding.line}")
        return True
    print(f"NOPOS {finding.file}:{finding.line} (landed unanchored - do NOT repost)", file=sys.stderr)
    return False


def existing_bodies(threads) -> set[str]:
    return {body for thread in threads for body in thread.bodies}


def main(argv: list[str], backend=None) -> int:
    args = [arg for arg in argv if arg != "--dry-run"]
    dry_run = "--dry-run" in argv
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2

    try:
        ref = parse_pr_url(args[0])
        backend = backend or get_forge(ref.forge, ref.host)
    except ForgeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    findings, errors = load_findings(args[1])
    if errors:
        print("ERROR: findings file is invalid - fix these and rerun:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    if not findings:
        print("Nothing to post: findings file is an empty array.")
        return 0

    # Every read below is a precondition for posting anything. A failure here is
    # exit 2 (bad setup, nothing written), never exit 1 - exit 1 tells the agent
    # some posts landed, and acting on that when none did loses the review.
    try:
        meta = backend.pr_meta(ref)
        anchors = build_anchor_map(backend.pr_diffs(ref))
        existing = existing_bodies(backend.list_threads(ref))
    except ForgeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print(f"Nothing was posted. Check the URL and your {ref.forge} credentials.", file=sys.stderr)
        return 2
    plan = build_plan(findings, anchors, existing)

    note_body = general_note_body(plan.general) if plan.general else None
    print(
        f"Plan: {len(plan.inline)} inline - "
        f"{len(plan.general)} into one summary note - {len(plan.skipped)} already on PR (skipped)"
    )
    if dry_run:
        for finding, anchor in plan.inline:
            kind = "ADD" if anchor.old_line is None else f"CTX old_line={anchor.old_line}"
            print(f"  inline  {finding.file}:{finding.line} [{finding.severity}] ({kind})")
        for finding in plan.general:
            print(f"  note    [{finding.severity}] {finding.body[:80]}")
        return 0

    failures = 0
    for finding, anchor in plan.inline:
        if not post_inline(backend, ref, meta, finding, anchor):
            failures += 1
        time.sleep(0.5)

    if note_body:
        if note_body in existing:
            print("SKIP  summary note (identical note already on PR)")
        else:
            try:
                backend.post_comment(ref, note_body)
                print(f"OK    summary note ({len(plan.general)} findings)")
            except ForgeError as exc:
                print(f"FAIL  summary note :: {exc}", file=sys.stderr)
                failures += 1

    print(
        f"Done: {len(plan.inline)} inline attempted, "
        f"{failures} failed, {len(plan.skipped)} skipped as duplicates."
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
