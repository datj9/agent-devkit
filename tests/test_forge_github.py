"""GitHub backend of the forge adapter, with `gh` replaced by FakeCli."""

from __future__ import annotations

import pytest

from forge.base import Anchor, ForgeError, PRMeta, PRRef, RepoRef
from forge.github import GitHubForge

from .forge_fakes import Done, FakeCli

REF = PRRef(forge="github", host="github.com", repo="acme/app", number=7)
REPO = RepoRef(forge="github", host="github.com", repo="acme/app")
META = PRMeta(title="T", source_branch="feat", target_branch="main", base_sha="b", start_sha="b", head_sha="h", url="u")

THREADS = {
    "data": {"repository": {"pullRequest": {"reviewThreads": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [{
            "id": "T1", "isResolved": False,
            "comments": {"nodes": [{"databaseId": 11, "body": "finding", "line": 3, "path": "a.py"}]},
        }],
    }}}}
}


def graphql(responses: dict[str, object]):
    """Route graphql POSTs by the operation keyword found in the query."""
    def route(call):
        query = call["body"]["query"]
        for keyword, response in responses.items():
            if keyword in query:
                return response
        return Done(1, "", "unexpected graphql query")
    return route


def forge(routes: dict, host: str = "github.com") -> tuple[GitHubForge, FakeCli]:
    cli = FakeCli(routes)
    return GitHubForge(host=host, cli=cli), cli


@pytest.mark.unit
def test_pr_meta_and_diffs() -> None:
    gh, _ = forge({
        "GET repos/acme/app/pulls/7": {"title": "T", "html_url": "u", "head": {"ref": "feat", "sha": "h"}, "base": {"ref": "main", "sha": "b"}},
        "GET repos/acme/app/pulls/7/files": [{"filename": "a.py", "patch": "@@ -1,1 +1,2 @@\n a\n+b\n"}],
    })
    meta = gh.pr_meta(REF)
    assert (meta.head_sha, meta.base_sha, meta.target_branch) == ("h", "b", "main")
    assert gh.pr_diffs(REF)[0].path == "a.py"


@pytest.mark.unit
def test_failed_gh_call_raises() -> None:
    gh, _ = forge({"GET repos/acme/app/pulls/7": Done(1, '{"message":"Not Found"}', "HTTP 404")})
    with pytest.raises(ForgeError, match="404"):
        gh.pr_meta(REF)


@pytest.mark.unit
def test_graphql_errors_raise() -> None:
    gh, _ = forge({"POST graphql": {"errors": [{"message": "bad credentials"}]}})
    with pytest.raises(ForgeError, match="bad credentials"):
        gh.get_thread(REF, "T1")


@pytest.mark.unit
def test_list_threads_merges_review_threads_and_issue_comments() -> None:
    gh, _ = forge({
        "POST graphql": graphql({"reviewThreads": THREADS}),
        "GET repos/acme/app/issues/7/comments": [{"id": 99, "body": "summary"}],
    })
    threads = gh.list_threads(REF)
    assert threads[0].id == "T1" and threads[0].resolvable and not threads[0].resolved
    assert threads[0].comments[0].anchored and threads[0].comments[0].path == "a.py"
    assert threads[1].comments[0].body == "summary" and not threads[1].resolvable


@pytest.mark.unit
def test_post_inline_targets_head_commit_right_side() -> None:
    gh, cli = forge({"POST repos/acme/app/pulls/7/comments": {"id": 5, "line": 3, "body": "x"}})
    comment = gh.post_inline(REF, META, "a.py", Anchor(3, 2), "x")
    assert cli.calls[0]["body"] == {"body": "x", "commit_id": "h", "path": "a.py", "line": 3, "side": "RIGHT"}
    assert comment.anchored and comment.id == "5"


@pytest.mark.unit
def test_reply_resolve_reopen_via_graphql_and_summary_and_delete() -> None:
    gh, cli = forge({
        "POST graphql": graphql({
            "addPullRequestReviewThreadReply": {"data": {"addPullRequestReviewThreadReply": {"comment": {"id": "c"}}}},
            "unresolveReviewThread": {"data": {"unresolveReviewThread": {"thread": {"isResolved": False}}}},
            "resolveReviewThread": {"data": {"resolveReviewThread": {"thread": {"isResolved": True}}}},
        }),
        "POST repos/acme/app/issues/7/comments": {"id": 1},
        "DELETE repos/acme/app/pulls/comments/5": "",
    })
    gh.reply(REF, "T1", "ok")
    gh.set_resolved(REF, "T1", True)
    gh.set_resolved(REF, "T1", False)
    gh.post_comment(REF, "summary")
    gh.delete_comment(REF, "5")
    queries = [c["body"]["query"] for c in cli.calls if c["endpoint"] == "graphql"]
    assert "addPullRequestReviewThreadReply" in queries[0]
    assert queries[1].lstrip().startswith("mutation") and "resolveReviewThread" in queries[1]
    assert "unresolveReviewThread" in queries[2]
    assert cli.calls[0]["body"]["variables"] == {"id": "T1", "body": "ok"}


@pytest.mark.unit
def test_create_issue() -> None:
    gh, cli = forge({"POST repos/acme/app/issues": {"html_url": "https://github.com/acme/app/issues/3"}})
    assert gh.create_issue(REPO, "T", "B", ["bug"]).endswith("/issues/3")
    assert cli.calls[0]["body"] == {"title": "T", "body": "B", "labels": ["bug"]}


@pytest.mark.unit
def test_ci_variables_lists_repo_and_environment_scopes_with_secrets_write_only() -> None:
    gh, _ = forge({
        "GET repos/acme/app/actions/variables": {"variables": [{"name": "K", "value": "repo-v"}]},
        "GET repos/acme/app/actions/secrets": {"secrets": [{"name": "TOKEN"}]},
        "GET repos/acme/app/environments": {"environments": [{"name": "prod"}]},
        "GET repos/acme/app/environments/prod/variables": {"variables": [{"name": "K", "value": "prod-v"}]},
        "GET repos/acme/app/environments/prod/secrets": {"secrets": [{"name": "K2"}]},
    })
    found = gh.ci_variables(REPO, "K")
    assert found["*"]["value"] == "repo-v" and found["prod"]["value"] == "prod-v"
    secret = gh.ci_variables(REPO, "TOKEN")["*"]
    assert secret["value"] is None and secret["masked"] is True


@pytest.mark.unit
def test_ci_writes_use_variables_api_or_gh_secret_with_value_on_stdin() -> None:
    gh, cli = forge({
        "POST repos/acme/app/actions/variables": {},
        "PATCH repos/acme/app/environments/prod/variables/K": {},
        "DELETE repos/acme/app/actions/variables/K": "",
        "SECRET SET TOKEN": "",
        "SECRET DELETE TOKEN": "",
    })
    gh.ci_create(REPO, "K", "v", "*", {})
    gh.ci_update(REPO, "K", "prod", "v2")
    gh.ci_delete(REPO, "K", "*")
    gh.ci_create(REPO, "TOKEN", "s3cr3t", "prod", {"masked": True})
    gh.ci_delete(REPO, "TOKEN", "*", masked=True)
    assert cli.calls[0]["body"] == {"name": "K", "value": "v"}
    assert cli.calls[1]["body"] == {"name": "K", "value": "v2"}
    secret_set = cli.calls[3]
    assert "s3cr3t" not in secret_set["args"] and secret_set["input"] == "s3cr3t"
    assert secret_set["args"][-2:] == ["--env", "prod"]
    assert "acme/app" in cli.calls[4]["args"]


@pytest.mark.unit
def test_enterprise_host_is_pinned() -> None:
    gh, cli = forge({"GET repos/acme/app/pulls/7": {"head": {}, "base": {}}}, host="ghe.example.com")
    gh.pr_meta(PRRef(forge="github", host="ghe.example.com", repo="acme/app", number=7))
    assert cli.calls[0]["host"] == "ghe.example.com"
