#!/usr/bin/env python3
"""Batch-post review findings to a GitLab MR — deterministic and model-proof.

The executing agent writes ONE findings JSON file and runs ONE command; every
error-prone step (URL parsing, diff-anchor computation, context old_line,
dedupe against existing threads, volume capping, position verification) is
code here, not model judgment. Safe to run with weak models.

Usage:
    post-review.py MR_URL FINDINGS_FILE [--dry-run]

FINDINGS_FILE is a JSON array. Each finding:
    {"file": "src/a.ts", "line": 91, "severity": "HIGH", "body": "..."}
    {"severity": "MEDIUM", "body": "MR-wide: tests missing"}   # no file → general note

Rules enforced:
  - severity must be CRITICAL | HIGH | MEDIUM | LOW; unknown keys rejected
  - "file" and "line" come together or not at all
  - a finding whose file:line is not in the MR diff is NEVER force-posted
    inline — it goes into the single summary note instead
  - findings whose exact body already exists on the MR are skipped
  - more than 15 inline candidates → only CRITICAL/HIGH stay inline, and if that
    still leaves more than 15 the worst 15 are kept; the rest are consolidated
    into ONE summary note. 15 is a ceiling, not a preference.
  - at most ONE general note per run; nothing is ever deleted or reposted

Exit codes: 0 all posted/skipped cleanly · 1 some posts failed · 2 bad input or
a failed precondition (nothing written).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from dataclasses import dataclass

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


@dataclass(frozen=True)
class Anchor:
    new_line: int
    old_line: int | None  # set for unchanged context lines, None for added lines


def parse_mr_url(url: str) -> tuple[str, int]:
    """Return (url-encoded project path, MR iid) or raise ValueError."""
    match = re.match(r"https?://[^/]+/(.+?)/-/merge_requests/(\d+)", url.strip())
    if not match:
        raise ValueError(
            f"not a GitLab MR URL: {url!r} — expected https://<host>/<group>/<project>/-/merge_requests/<iid>"
        )
    project_path = urllib.parse.quote(match.group(1), safe="")
    return project_path, int(match.group(2))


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
            errors.append(f"{where}: unknown keys {sorted(unknown)} — allowed: {sorted(ALLOWED_KEYS)}")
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


def glab_json(endpoint: str, *, method: str = "GET", input_file: str | None = None) -> object:
    """Call `glab api` and parse the JSON response. Raises RuntimeError on failure.

    The exit code is checked FIRST and on its own. A rejected call still prints a
    perfectly parseable JSON error body ({"message": "403 Forbidden"}) on stdout,
    so parsing alone reports success: a failed discussions fetch would come back
    as "no existing notes" and silently switch the read-before-write dedupe off,
    duplicating every comment on the next run.
    """
    args = ["glab", "api", "--method", method]
    if input_file is not None:
        args += ["--header", "Content-Type: application/json", "--input", input_file]
    args.append(endpoint)
    completed = subprocess.run(args, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            f"glab api {method} {endpoint} exited {completed.returncode}: "
            f"{completed.stderr[:200].strip()} {completed.stdout[:200].strip()}".strip()
        )
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"glab api {method} {endpoint} returned unparseable output: "
            f"{completed.stdout[:200]} {completed.stderr[:200]}"
        ) from exc


def build_anchor_map(diffs: list[dict[str, object]]) -> dict[tuple[str, int], Anchor]:
    """Walk every diff hunk; map (new_path, new_line) → Anchor for postable lines."""
    anchors: dict[tuple[str, int], Anchor] = {}
    hunk_header = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    for file_diff in diffs:
        new_path = file_diff.get("new_path")
        diff_text = file_diff.get("diff")
        if not isinstance(new_path, str) or not isinstance(diff_text, str):
            continue
        old_line = new_line = 0
        in_hunk = False
        for raw_line in diff_text.splitlines():
            header = hunk_header.match(raw_line)
            if header:
                old_line, new_line = int(header.group(1)), int(header.group(2))
                in_hunk = True
                continue
            if not in_hunk or raw_line.startswith("\\"):
                continue
            if raw_line.startswith("-"):
                old_line += 1
            elif raw_line.startswith("+"):
                anchors[(new_path, new_line)] = Anchor(new_line=new_line, old_line=None)
                new_line += 1
            else:
                anchors[(new_path, new_line)] = Anchor(new_line=new_line, old_line=old_line)
                old_line += 1
                new_line += 1
    return anchors


def fetch_paginated(project: str, mr_iid: int, resource: str) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    page = 1
    while True:
        batch = glab_json(
            f"projects/{project}/merge_requests/{mr_iid}/{resource}?per_page=100&page={page}"
        )
        if not isinstance(batch, list) or not batch:
            break
        results.extend(item for item in batch if isinstance(item, dict))
        if len(batch) < 100:
            break
        page += 1
    return results


def existing_note_bodies(discussions: list[dict[str, object]]) -> set[str]:
    bodies: set[str] = set()
    for discussion in discussions:
        notes = discussion.get("notes")
        if not isinstance(notes, list):
            continue
        for note in notes:
            if isinstance(note, dict) and isinstance(note.get("body"), str):
                bodies.add(note["body"])
    return bodies


@dataclass(frozen=True)
class Plan:
    inline: list[tuple[Finding, Anchor]]
    general: list[Finding]  # fileless + unanchorable + demoted-over-cap
    skipped: list[Finding]  # already on the MR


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
            general.append(finding)  # not in the MR diff — never force-post inline
    if len(inline) > MAX_INLINE:
        keep = [pair for pair in inline if pair[0].severity in ("CRITICAL", "HIGH")]
        demoted = [pair[0] for pair in inline if pair[0].severity not in ("CRITICAL", "HIGH")]
        inline = keep
        general = general + demoted
    if len(inline) > MAX_INLINE:
        # Severity alone does not bound the count: 40 HIGH findings survive the
        # demotion above and would post 40 threads. Every one of them notifies
        # the whole MR, so the cap has to be a real ceiling — worst first, the
        # tail goes to the summary note.
        inline.sort(key=lambda pair: ALLOWED_SEVERITIES.index(pair[0].severity))
        general = general + [pair[0] for pair in inline[MAX_INLINE:]]
        inline = inline[:MAX_INLINE]
    return Plan(inline=inline, general=general, skipped=skipped)


def general_note_body(findings: list[Finding]) -> str:
    lines = ["**Review findings (not line-anchored)**", ""]
    for finding in findings:
        location = f"`{finding.file}:{finding.line}` — " if finding.file else ""
        lines.append(f"- {location}{finding.full_body}")
    return "\n".join(lines)


def post_json(project: str, mr_iid: int, resource: str, payload: dict[str, object]) -> object:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(payload, handle)
        payload_file = handle.name
    try:
        return glab_json(
            f"projects/{project}/merge_requests/{mr_iid}/{resource}",
            method="POST",
            input_file=payload_file,
        )
    finally:
        os.unlink(payload_file)


def post_inline(
    project: str, mr_iid: int, refs: dict[str, str], finding: Finding, anchor: Anchor
) -> bool:
    """Post one anchored discussion; verify position came back non-null."""
    position: dict[str, object] = {
        "position_type": "text",
        "base_sha": refs["base_sha"],
        # start_sha is its own ref in diff_refs and diverges from base_sha as
        # soon as the target branch moves; sending base_sha there gets the
        # position rejected or silently un-anchored.
        "start_sha": refs.get("start_sha") or refs["base_sha"],
        "head_sha": refs["head_sha"],
        "new_path": finding.file,
        "old_path": finding.file,
        "new_line": anchor.new_line,
    }
    if anchor.old_line is not None:
        position["old_line"] = anchor.old_line
    try:
        response = post_json(
            project, mr_iid, "discussions", {"body": finding.full_body, "position": position}
        )
    except RuntimeError as exc:
        print(f"FAIL  {finding.file}:{finding.line} :: {exc}", file=sys.stderr)
        return False
    # "Landed unanchored" is a claim about a comment that exists, so only say it
    # when the response is actually a discussion. Anything else means the write
    # did not happen, and telling the agent not to repost would lose the finding.
    if not isinstance(response, dict) or not isinstance(response.get("notes"), list):
        print(
            f"FAIL  {finding.file}:{finding.line} :: unexpected response from GitLab: {str(response)[:200]}",
            file=sys.stderr,
        )
        return False
    notes = response["notes"]
    anchored = bool(notes and isinstance(notes[0], dict) and notes[0].get("position"))
    if anchored:
        print(f"OK    {finding.file}:{finding.line}")
        return True
    print(f"NOPOS {finding.file}:{finding.line} (landed unanchored — do NOT repost)", file=sys.stderr)
    return False


def main(argv: list[str]) -> int:
    args = [arg for arg in argv if arg != "--dry-run"]
    dry_run = "--dry-run" in argv
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2

    try:
        project, mr_iid = parse_mr_url(args[0])
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    findings, errors = load_findings(args[1])
    if errors:
        print("ERROR: findings file is invalid — fix these and rerun:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    if not findings:
        print("Nothing to post: findings file is an empty array.")
        return 0

    # Every read below is a precondition for posting anything. A failure here is
    # exit 2 (bad setup, nothing written), never exit 1 — exit 1 tells the agent
    # some posts landed, and acting on that when none did loses the review.
    try:
        mr = glab_json(f"projects/{project}/merge_requests/{mr_iid}")
        if not isinstance(mr, dict) or not isinstance(mr.get("diff_refs"), dict):
            print("ERROR: could not fetch MR diff_refs — check the URL and glab auth.", file=sys.stderr)
            return 2
        refs = {key: str(value) for key, value in mr["diff_refs"].items()}

        anchors = build_anchor_map(fetch_paginated(project, mr_iid, "diffs"))
        existing = existing_note_bodies(fetch_paginated(project, mr_iid, "discussions"))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("Nothing was posted. Check the URL and `glab auth status`.", file=sys.stderr)
        return 2
    plan = build_plan(findings, anchors, existing)

    note_body = general_note_body(plan.general) if plan.general else None
    print(
        f"Plan: {len(plan.inline)} inline · "
        f"{len(plan.general)} into one summary note · {len(plan.skipped)} already on MR (skipped)"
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
        if not post_inline(project, mr_iid, refs, finding, anchor):
            failures += 1
        time.sleep(0.5)

    if note_body:
        if note_body in existing:
            print("SKIP  summary note (identical note already on MR)")
        else:
            try:
                post_json(project, mr_iid, "notes", {"body": note_body})
                print(f"OK    summary note ({len(plan.general)} findings)")
            except RuntimeError as exc:
                print(f"FAIL  summary note :: {exc}", file=sys.stderr)
                failures += 1

    print(
        f"Done: {len(plan.inline)} inline attempted, "
        f"{failures} failed, {len(plan.skipped)} skipped as duplicates."
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
