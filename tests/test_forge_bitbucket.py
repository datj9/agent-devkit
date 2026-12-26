"""Bitbucket Cloud backend of the forge adapter, with REST replaced by FakeHttp."""

from __future__ import annotations

import pytest

from forge import bitbucket
from forge.base import Anchor, ForgeError, PRMeta, PRRef, RepoRef
from forge.bitbucket import BitbucketForge

from .forge_fakes import FakeHttp

REF = PRRef(forge="bitbucket", host="bitbucket.org", repo="team/svc", number=3)
REPO = RepoRef(forge="bitbucket", host="bitbucket.org", repo="team/svc")
PR = "2.0/repositories/team/svc/pullrequests/3"
META = PRMeta(title="T", source_branch="feat", target_branch="main", base_sha="b", start_sha="b", head_sha="h", url="u")
RAW_DIFF = (
    "diff --git a/old.py b/new.py\n"
    "index 1..2 100644\n"
    "--- a/old.py\n"
    "+++ b/new.py\n"
    "@@ -1,2 +1,3 @@\n a\n+b\n c\n"
    "diff --git a/other.py b/other.py\n"
    "--- a/other.py\n"
    "+++ b/other.py\n"
    "@@ -5,1 +5,1 @@\n-x\n+y\n"
)


def forge(routes: dict) -> tuple[BitbucketForge, FakeHttp]:
    http = FakeHttp(routes)
    return BitbucketForge(host="bitbucket.org", http=http), http


@pytest.mark.unit
def test_pr_meta_and_raw_diff_split_per_file() -> None:
    bb, http = forge({
        f"GET {PR}": {
            "title": "T", "links": {"html": {"href": "u"}},
            "source": {"branch": {"name": "feat"}, "commit": {"hash": "h"}},
            "destination": {"branch": {"name": "main"}, "commit": {"hash": "b"}},
        },
        f"GET {PR}/diff": RAW_DIFF,
    })
    meta = bb.pr_meta(REF)
    assert (meta.head_sha, meta.base_sha, meta.source_branch) == ("h", "b", "feat")
    diffs = bb.pr_diffs(REF)
    assert [d.path for d in diffs] == ["new.py", "other.py"]
    assert diffs[0].diff.startswith("@@ -1,2 +1,3 @@")
    assert http.calls[1]["text"] is True


@pytest.mark.unit
def test_threads_group_replies_under_root_and_follow_next_pages() -> None:
    page2 = "https://api.bitbucket.org/2.0/repositories/team/svc/pullrequests/3/comments?page=2"
    bb, _ = forge({
        f"GET {PR}/comments?pagelen=100": {"values": [
            {"id": 11, "content": {"raw": "finding"}, "inline": {"path": "a.py", "to": 3}},
            {"id": 12, "content": {"raw": "general"}, "resolution": {"type": "comment_resolution"}},
        ], "next": page2},
        "GET 2.0/repositories/team/svc/pullrequests/3/comments?page=2": {"values": [
            {"id": 13, "content": {"raw": "reply"}, "parent": {"id": 11}},
            {"id": 14, "content": {"raw": "gone"}, "deleted": True},
        ]},
    })
    threads = bb.list_threads(REF)
    assert [t.id for t in threads] == ["11", "12"]
    assert [c.body for c in threads[0].comments] == ["finding", "reply"]
    assert threads[0].comments[0].anchored and not threads[0].resolved
    assert (threads[0].comments[0].path, threads[0].comments[0].line) == ("a.py", 3)
    assert threads[1].resolved and threads[1].resolvable
    assert bb.get_thread(REF, "11").comments[1].body == "reply"


@pytest.mark.unit
def test_post_inline_reply_summary_resolve_reopen_delete() -> None:
    bb, http = forge({
        f"POST {PR}/comments": lambda call: {"id": 20, "inline": call["body"].get("inline")},
        f"POST {PR}/comments/11/resolve": {},
        f"DELETE {PR}/comments/11/resolve": "",
        f"DELETE {PR}/comments/20": "",
    })
    comment = bb.post_inline(REF, META, "a.py", Anchor(3, None), "x")
    bb.reply(REF, "11", "thanks")
    bb.post_comment(REF, "summary")
    bb.set_resolved(REF, "11", True)
    bb.set_resolved(REF, "11", False)
    bb.delete_comment(REF, "20")
    assert comment.anchored and comment.id == "20"
    bodies = [c["body"] for c in http.calls]
    assert bodies[0] == {"content": {"raw": "x"}, "inline": {"path": "a.py", "to": 3}}
    assert bodies[1] == {"content": {"raw": "thanks"}, "parent": {"id": 11}}
    assert bodies[2] == {"content": {"raw": "summary"}}
    assert [c["method"] for c in http.calls[3:]] == ["POST", "DELETE", "DELETE"]


@pytest.mark.unit
def test_create_issue() -> None:
    bb, http = forge({"POST 2.0/repositories/team/svc/issues": {"links": {"html": {"href": "https://bitbucket.org/team/svc/issues/4"}}}})
    assert bb.create_issue(REPO, "T", "B", []).endswith("/issues/4")
    assert http.calls[0]["body"] == {"title": "T", "content": {"raw": "B"}}


@pytest.mark.unit
def test_pipeline_variables_repo_and_deployment_scopes() -> None:
    env_vars = "2.0/repositories/team/svc/deployments_config/environments/%7Be1%7D/variables"
    bb, http = forge({
        "GET 2.0/repositories/team/svc/pipelines_config/variables?pagelen=100": {"values": [{"uuid": "{v1}", "key": "K", "value": "r", "secured": False}]},
        "GET 2.0/repositories/team/svc/environments?pagelen=100": {"values": [{"uuid": "{e1}", "name": "Production"}]},
        f"GET {env_vars}?pagelen=100": {"values": [{"uuid": "{v2}", "key": "K", "secured": True}]},
        "POST 2.0/repositories/team/svc/pipelines_config/variables": {},
        "PUT 2.0/repositories/team/svc/pipelines_config/variables/%7Bv1%7D": {},
        f"DELETE {env_vars}/%7Bv2%7D": "",
    })
    found = bb.ci_variables(REPO, "K")
    assert found["*"]["value"] == "r"
    assert found["Production"]["value"] is None and found["Production"]["masked"] is True
    bb.ci_create(REPO, "K", "v", "*", {"masked": True})
    bb.ci_update(REPO, "K", "*", "v2")
    bb.ci_delete(REPO, "K", "Production")
    writes = http.writes()
    assert writes[0]["body"] == {"key": "K", "value": "v", "secured": True}
    assert writes[1]["body"] == {"key": "K", "value": "v2", "secured": False}
    assert writes[2]["method"] == "DELETE"


@pytest.mark.unit
def test_auth_header_prefers_token_then_app_password_else_error() -> None:
    assert bitbucket.auth_header({"BITBUCKET_TOKEN": "t"}) == "Bearer t"
    basic = bitbucket.auth_header({"BITBUCKET_USERNAME": "u", "BITBUCKET_APP_PASSWORD": "p"})
    assert basic == "Basic dTpw"
    with pytest.raises(ForgeError, match="BITBUCKET_TOKEN"):
        bitbucket.auth_header({})


@pytest.mark.unit
def test_data_center_host_is_rejected_clearly() -> None:
    with pytest.raises(ForgeError, match="Bitbucket Cloud"):
        BitbucketForge(host="bitbucket.internal", http=FakeHttp())
