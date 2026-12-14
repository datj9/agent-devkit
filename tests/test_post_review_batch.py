from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "harness"
    / "common"
    / "skills"
    / "post-gitlab-review"
    / "scripts"
    / "post-review.py"
)

spec = importlib.util.spec_from_file_location("post_review", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
post_review = importlib.util.module_from_spec(spec)
sys.modules["post_review"] = post_review
spec.loader.exec_module(post_review)


@pytest.mark.unit
def test_parse_mr_url_extracts_encoded_path_and_iid() -> None:
    project, iid = post_review.parse_mr_url(
        "https://gitlab.example.com/acme/app/-/merge_requests/42"
    )

    assert project == "acme%2Fapp"
    assert iid == 42


@pytest.mark.unit
def test_parse_mr_url_rejects_non_mr_url() -> None:
    with pytest.raises(ValueError):
        post_review.parse_mr_url("https://gitlab.example.com/acme/app/-/issues/7")


def write_findings(tmp_path: Path, findings: object) -> str:
    path = tmp_path / "findings.json"
    path.write_text(json.dumps(findings))
    return str(path)


@pytest.mark.unit
def test_load_findings_accepts_inline_and_general(tmp_path: Path) -> None:
    path = write_findings(
        tmp_path,
        [
            {"file": "src/a.ts", "line": 91, "severity": "HIGH", "body": "fix guard"},
            {"severity": "MEDIUM", "body": "tests missing"},
        ],
    )

    findings, errors = post_review.load_findings(path)

    assert errors == []
    assert findings[0].file == "src/a.ts" and findings[0].line == 91
    assert findings[1].file is None and findings[1].line is None


@pytest.mark.unit
def test_load_findings_reports_every_invalid_item(tmp_path: Path) -> None:
    path = write_findings(
        tmp_path,
        [
            {"file": "a.ts", "severity": "HIGH", "body": "line missing"},
            {"file": "a.ts", "line": 3, "severity": "BLOCKER", "body": "bad severity"},
            {"file": "a.ts", "line": -1, "severity": "LOW", "body": "bad line"},
            {"file": "a.ts", "line": 3, "severity": "LOW", "body": "ok", "extra": 1},
            {"file": "a.ts", "line": True, "severity": "LOW", "body": "bool line"},
        ],
    )

    findings, errors = post_review.load_findings(path)

    assert findings == []
    assert len(errors) == 5


@pytest.mark.unit
def test_load_findings_rejects_non_array(tmp_path: Path) -> None:
    path = write_findings(tmp_path, {"severity": "HIGH", "body": "x"})

    findings, errors = post_review.load_findings(path)

    assert findings == []
    assert "JSON array" in errors[0]


SAMPLE_DIFF = (
    "@@ -10,4 +10,5 @@\n"
    " context_line_a\n"
    "-removed_line\n"
    "+added_line_one\n"
    "+added_line_two\n"
    " context_line_b\n"
)


@pytest.mark.unit
def test_build_anchor_map_computes_add_and_context_lines() -> None:
    anchors = post_review.build_anchor_map([{"new_path": "src/a.ts", "diff": SAMPLE_DIFF}])

    assert anchors[("src/a.ts", 11)].old_line is None  # added line
    assert anchors[("src/a.ts", 12)].old_line is None  # added line
    # context after a deletion: old counter advanced past the removed line
    assert anchors[("src/a.ts", 13)].old_line == 12
    assert ("src/a.ts", 99) not in anchors


def make_finding(severity: str, body: str, file: str | None = None, line: int | None = None):
    return post_review.Finding(severity=severity, body=body, file=file, line=line)


@pytest.mark.unit
def test_build_plan_skips_existing_and_folds_unanchorable_into_note() -> None:
    anchors = post_review.build_anchor_map([{"new_path": "src/a.ts", "diff": SAMPLE_DIFF}])
    anchored = make_finding("HIGH", "fix this", "src/a.ts", 11)
    off_diff = make_finding("MEDIUM", "not in diff", "src/a.ts", 500)
    duplicate = make_finding("LOW", "already there", "src/a.ts", 12)
    existing = {duplicate.full_body}

    plan = post_review.build_plan([anchored, off_diff, duplicate], anchors, existing)

    assert [pair[0] for pair in plan.inline] == [anchored]
    assert plan.general == [off_diff]
    assert plan.skipped == [duplicate]


@pytest.mark.unit
def test_build_plan_demotes_medium_and_low_past_inline_cap() -> None:
    diff = "@@ -1,0 +1,30 @@\n" + "+line\n" * 30
    anchors = post_review.build_anchor_map([{"new_path": "src/a.ts", "diff": diff}])
    findings = [make_finding("MEDIUM", f"issue {n}", "src/a.ts", n) for n in range(1, 17)]
    findings.append(make_finding("CRITICAL", "the real bug", "src/a.ts", 20))

    plan = post_review.build_plan(findings, anchors, set())

    assert [pair[0].severity for pair in plan.inline] == ["CRITICAL"]
    assert len(plan.general) == 16


@pytest.mark.unit
def test_build_plan_caps_inline_even_when_every_finding_is_high() -> None:
    """Demoting MEDIUM/LOW is not a cap: 40 HIGH findings post 40 threads, and
    every one of them notifies the whole MR."""
    diff = "@@ -1,0 +1,40 @@\n" + "+line\n" * 40
    anchors = post_review.build_anchor_map([{"new_path": "src/a.ts", "diff": diff}])
    findings = [make_finding("HIGH", f"issue {n}", "src/a.ts", n) for n in range(1, 41)]

    plan = post_review.build_plan(findings, anchors, set())

    assert len(plan.inline) == post_review.MAX_INLINE
    assert len(plan.general) == 40 - post_review.MAX_INLINE


@pytest.mark.unit
def test_build_plan_keeps_the_worst_findings_inline_when_it_truncates() -> None:
    diff = "@@ -1,0 +1,20 @@\n" + "+line\n" * 20
    anchors = post_review.build_anchor_map([{"new_path": "src/a.ts", "diff": diff}])
    findings = [make_finding("HIGH", f"high {n}", "src/a.ts", n) for n in range(1, 18)]
    findings.append(make_finding("CRITICAL", "the real bug", "src/a.ts", 18))

    plan = post_review.build_plan(findings, anchors, set())

    assert plan.inline[0][0].severity == "CRITICAL"
    assert len(plan.inline) == post_review.MAX_INLINE
    assert [finding.severity for finding in plan.general] == ["HIGH", "HIGH", "HIGH"]


@pytest.mark.unit
def test_general_note_body_lists_location_and_severity() -> None:
    note = post_review.general_note_body(
        [
            make_finding("MEDIUM", "not in diff", "src/a.ts", 500),
            make_finding("LOW", "consider renaming"),
        ]
    )

    assert note.startswith("**Review findings (not line-anchored)**")
    assert "- `src/a.ts:500` — **[MEDIUM]** not in diff" in note
    assert "- **[Suggestion]** consider renaming" in note


# ── a failed API call must never read as a successful empty one ─────────────


class FakeCompleted:
    def __init__(self, returncode: int, stdout: str, stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.mark.unit
def test_glab_json_raises_when_glab_fails_despite_a_parseable_body(monkeypatch) -> None:
    """`glab api` prints its error as JSON on stdout, so parsing alone succeeds.
    Only the exit code distinguishes a 403 from a real response."""
    monkeypatch.setattr(
        post_review.subprocess,
        "run",
        lambda *a, **k: FakeCompleted(1, '{"message":"403 Forbidden"}'),
    )

    with pytest.raises(RuntimeError, match="403 Forbidden"):
        post_review.glab_json("projects/1/merge_requests/2/discussions")


@pytest.mark.unit
def test_fetch_paginated_does_not_turn_a_failed_read_into_an_empty_list(monkeypatch) -> None:
    """An empty discussions list silently disables the read-before-write dedupe,
    so the next run duplicates every comment."""
    monkeypatch.setattr(
        post_review.subprocess,
        "run",
        lambda *a, **k: FakeCompleted(1, '{"message":"403 Forbidden"}'),
    )

    with pytest.raises(RuntimeError):
        post_review.fetch_paginated("proj", 42, "discussions")


@pytest.mark.unit
def test_main_exits_2_when_the_preflight_read_fails(tmp_path: Path, capsys, monkeypatch) -> None:
    """Exit 1 means 'some posts failed' — reporting that when nothing was even
    read would tell the user comments partially landed."""
    findings = write_findings(tmp_path, [{"severity": "HIGH", "body": "x"}])

    def boom(*args, **kwargs):
        raise RuntimeError("glab api GET ... exited 1: token expired")

    monkeypatch.setattr(post_review, "glab_json", boom)

    code = post_review.main(["https://git.example.com/g/p/-/merge_requests/42", findings])

    assert code == 2
    assert "Nothing was posted" in capsys.readouterr().err


# ── inline position and write-failure reporting ─────────────────────────────

REFS = {
    "base_sha": "b" * 40,
    "start_sha": "s" * 40,
    "head_sha": "h" * 40,
}


@pytest.mark.unit
def test_post_inline_sends_start_sha_not_base_sha(monkeypatch) -> None:
    """start_sha diverges from base_sha the moment the target branch moves, and a
    position carrying the wrong one is rejected or silently un-anchored."""
    captured: dict[str, object] = {}

    def fake_post(project, mr_iid, resource, payload):
        captured.update(payload)
        return {"notes": [{"id": 1, "position": payload["position"]}]}

    monkeypatch.setattr(post_review, "post_json", fake_post)
    finding = make_finding("HIGH", "fix", "src/a.ts", 11)

    assert post_review.post_inline("proj", 42, REFS, finding, post_review.Anchor(11, None))
    assert captured["position"]["start_sha"] == "s" * 40
    assert captured["position"]["base_sha"] == "b" * 40


@pytest.mark.unit
def test_post_inline_reports_a_rejected_write_as_fail_not_nopos(monkeypatch, capsys) -> None:
    """'landed unanchored — do NOT repost' is a claim about a comment that exists.
    Saying it about a write that was refused loses the finding."""
    def fake_post(*args, **kwargs):
        raise RuntimeError("glab api POST ... exited 1: 400 Bad Request")

    monkeypatch.setattr(post_review, "post_json", fake_post)
    finding = make_finding("HIGH", "fix", "src/a.ts", 11)

    assert not post_review.post_inline("proj", 42, REFS, finding, post_review.Anchor(11, None))
    err = capsys.readouterr().err
    assert "FAIL" in err and "NOPOS" not in err


@pytest.mark.unit
def test_post_inline_reports_a_non_discussion_response_as_fail(monkeypatch, capsys) -> None:
    monkeypatch.setattr(post_review, "post_json", lambda *a, **k: {"message": "403 Forbidden"})
    finding = make_finding("HIGH", "fix", "src/a.ts", 11)

    assert not post_review.post_inline("proj", 42, REFS, finding, post_review.Anchor(11, None))
    err = capsys.readouterr().err
    assert "FAIL" in err and "NOPOS" not in err


@pytest.mark.unit
def test_post_inline_still_reports_nopos_for_a_real_unanchored_note(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        post_review, "post_json", lambda *a, **k: {"notes": [{"id": 5, "position": None}]}
    )
    finding = make_finding("HIGH", "fix", "src/a.ts", 11)

    assert not post_review.post_inline("proj", 42, REFS, finding, post_review.Anchor(11, None))
    assert "NOPOS" in capsys.readouterr().err
