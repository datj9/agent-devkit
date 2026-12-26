"""GitLab backend of the forge adapter, with `glab` replaced by FakeCli."""

from __future__ import annotations

import pytest

from forge.base import Anchor, ForgeError, PRRef, RepoRef
from forge.gitlab import GitLabForge

from .forge_fakes import Done, FakeCli

REF = PRRef(forge="gitlab", host="gitlab.example.com", repo="acme/app", number=42)
REPO = RepoRef(forge="gitlab", host="gitlab.example.com", repo="acme/app")
MR = "projects/acme%2Fapp/merge_requests/42"
DIFF = "@@ -40,3 +40,4 @@\n ctx_a\n ctx_b\n+added\n ctx_c\n"


def forge(routes: dict) -> tuple[GitLabForge, FakeCli]:
    cli = FakeCli(routes)
    return GitLabForge(host="gitlab.example.com", cli=cli), cli


@pytest.mark.unit
def test_failed_glab_call_raises_even_with_parseable_body() -> None:
    gl, _ = forge({f"GET {MR}": Done(1, '{"message":"403 Forbidden"}')})
    with pytest.raises(ForgeError, match="403"):
        gl.pr_meta(REF)


@pytest.mark.unit
def test_pr_meta_reads_diff_refs_and_pins_hostname() -> None:
    gl, cli = forge({
        f"GET {MR}": {
            "title": "T", "source_branch": "feat/x", "target_branch": "main", "web_url": "u",
            "diff_refs": {"base_sha": "b", "start_sha": "s", "head_sha": "h"},
        }
    })
    meta = gl.pr_meta(REF)
    assert (meta.base_sha, meta.start_sha, meta.head_sha) == ("b", "s", "h")
    assert (meta.source_branch, meta.target_branch) == ("feat/x", "main")
    assert cli.calls[0]["host"] == "gitlab.example.com"


@pytest.mark.unit
def test_diffs_and_threads_paginate_and_fail_loudly() -> None:
    gl, _ = forge({
        f"GET {MR}/diffs": [{"new_path": "a.py", "diff": DIFF}],
        f"GET {MR}/discussions": [
            {"id": "d1", "notes": [{"id": 1, "body": "x", "position": {"new_line": 1}, "resolvable": True, "resolved": True}]},
            {"id": "d2", "notes": [{"id": 2, "body": "general", "position": None}]},
        ],
    })
    assert gl.pr_diffs(REF)[0].path == "a.py"
    threads = gl.list_threads(REF)
    assert threads[0].resolved and threads[0].comments[0].anchored
    assert not threads[1].resolvable and not threads[1].comments[0].anchored

    broken, _ = forge({f"GET {MR}/discussions": Done(1, '{"message":"401"}')})
    with pytest.raises(ForgeError):
        broken.list_threads(REF)


@pytest.mark.unit
def test_post_inline_sends_start_sha_and_context_old_line() -> None:
    gl, cli = forge({
        f"POST {MR}/discussions": lambda call: {"id": "d", "notes": [{"id": 9, "body": call["body"]["body"], "position": call["body"]["position"]}]},
    })
    meta = gl_meta()
    comment = gl.post_inline(REF, meta, "a.py", Anchor(new_line=41, old_line=41), "body")
    position = cli.calls[0]["body"]["position"]
    assert position["start_sha"] == "s" and position["base_sha"] == "b"
    assert position["old_line"] == 41 and position["new_line"] == 41
    assert comment.anchored and comment.id == "9"


@pytest.mark.unit
def test_post_inline_reports_unanchored_and_rejects_non_discussion() -> None:
    gl, _ = forge({f"POST {MR}/discussions": {"id": "d", "notes": [{"id": 5, "position": None}]}})
    assert not gl.post_inline(REF, gl_meta(), "a.py", Anchor(42, None), "b").anchored

    bad, _ = forge({f"POST {MR}/discussions": {"message": "403 Forbidden"}})
    with pytest.raises(ForgeError):
        bad.post_inline(REF, gl_meta(), "a.py", Anchor(42, None), "b")


@pytest.mark.unit
def test_reply_resolve_reopen_delete_and_summary_endpoints() -> None:
    gl, cli = forge({
        f"POST {MR}/discussions/d1/notes": {"id": 3},
        f"PUT {MR}/discussions/d1?resolved=true": {},
        f"PUT {MR}/discussions/d1?resolved=false": {},
        f"DELETE {MR}/notes/7": "",
        f"POST {MR}/notes": {"id": 4},
    })
    gl.reply(REF, "d1", "thanks")
    gl.set_resolved(REF, "d1", True)
    gl.set_resolved(REF, "d1", False)
    gl.delete_comment(REF, "7")
    gl.post_comment(REF, "summary")
    assert [c["method"] for c in cli.calls] == ["POST", "PUT", "PUT", "DELETE", "POST"]
    assert cli.calls[0]["body"] == {"body": "thanks"}


@pytest.mark.unit
def test_create_issue_returns_web_url() -> None:
    gl, cli = forge({"POST projects/acme%2Fapp/issues": {"web_url": "https://gitlab.example.com/acme/app/-/issues/1"}})
    url = gl.create_issue(REPO, "Title", "Body", ["bug", "p2"])
    assert url.endswith("/issues/1")
    assert cli.calls[0]["body"] == {"title": "Title", "description": "Body", "labels": "bug,p2"}


@pytest.mark.unit
def test_ci_variables_crud() -> None:
    variables = [
        {"key": "K", "value": "v1", "environment_scope": "dev", "masked": False},
        {"key": "K", "value": "v2", "environment_scope": "prod", "masked": True},
        {"key": "OTHER", "value": "x", "environment_scope": "dev"},
    ]
    gl, cli = forge({
        "GET projects/acme%2Fapp/variables?per_page=100": variables,
        "POST projects/acme%2Fapp/variables": {},
        "PUT projects/acme%2Fapp/variables/K?filter%5Benvironment_scope%5D=dev": {},
        "DELETE projects/acme%2Fapp/variables/K?filter%5Benvironment_scope%5D=dev": "",
    })
    found = gl.ci_variables(REPO, "K")
    assert sorted(found) == ["dev", "prod"] and found["prod"]["masked"] is True
    gl.ci_create(REPO, "K", "v", "qa", {"protected": True})
    gl.ci_update(REPO, "K", "dev", "new")
    gl.ci_delete(REPO, "K", "dev")
    assert "--paginate" in cli.calls[0]["args"]
    assert cli.calls[1]["body"] == {"key": "K", "value": "v", "environment_scope": "qa", "protected": True}
    assert cli.calls[2]["body"] == {"value": "new"}


def gl_meta():
    from forge.base import PRMeta

    return PRMeta(title="T", source_branch="s", target_branch="t", base_sha="b", start_sha="s", head_sha="h", url="u")


@pytest.mark.unit
def test_threads_expose_anchor_path_and_line() -> None:
    gl, _ = forge({f"GET {MR}/discussions": [
        {"id": "d1", "notes": [{"id": 1, "body": "x", "position": {"new_path": "a.py", "new_line": 7}}]},
    ]})
    comment = gl.list_threads(REF)[0].comments[0]
    assert (comment.path, comment.line) == ("a.py", 7)
