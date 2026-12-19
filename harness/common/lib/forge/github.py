"""GitHub backend: `gh api` (REST + GraphQL) for github.com or GitHub Enterprise.

Review threads (list / reply / resolve) exist only in GraphQL, so those go
through `gh api graphql`; everything else is REST. Secrets are write-only on
GitHub: they list with value None and are written with `gh secret`, which
encrypts the value client-side.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .base import (
    Anchor,
    Comment,
    FileDiff,
    Forge,
    ForgeError,
    PRMeta,
    PRRef,
    RepoRef,
    Thread,
    ci_record,
)
from .transport import CliRunner, call_json_api, run_cli

PER_PAGE = 100
MAX_PAGES = 50

_THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved comments(first: 100) { nodes { databaseId body line path } } }
      }
    }
  }
}"""

_THREAD_QUERY = """
query($id: ID!) {
  node(id: $id) {
    ... on PullRequestReviewThread { id isResolved comments(first: 100) { nodes { databaseId body line path } } }
  }
}"""

_REPLY = """
mutation($id: ID!, $body: String!) {
  addPullRequestReviewThreadReply(input: {pullRequestReviewThreadId: $id, body: $body}) { comment { id } }
}"""

_RESOLVE = "mutation($id: ID!) { resolveReviewThread(input: {threadId: $id}) { thread { isResolved } } }"
_UNRESOLVE = "mutation($id: ID!) { unresolveReviewThread(input: {threadId: $id}) { thread { isResolved } } }"


class GitHubForge(Forge):
    name = "github"

    def __init__(self, host: str = "github.com", cli: CliRunner | None = None) -> None:
        self.host = host or "github.com"
        self._cli = cli or run_cli

    # --- transport ---------------------------------------------------------

    def _api(self, method: str, endpoint: str, body: Any = None) -> Any:
        return call_json_api(self._cli, ["gh", "api", "--hostname", self.host], method, endpoint, body=body)

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        response = self._api("POST", "graphql", {"query": query, "variables": variables})
        if not isinstance(response, dict):
            raise ForgeError(f"unexpected GraphQL response: {str(response)[:200]}")
        if response.get("errors"):
            messages = "; ".join(str(e.get("message", e)) for e in response["errors"])
            raise ForgeError(f"GitHub GraphQL error: {messages}")
        return response.get("data") or {}

    def _pages(self, endpoint: str, list_key: str | None = None) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        separator = "&" if "?" in endpoint else "?"
        for page in range(1, MAX_PAGES + 1):
            payload = self._api("GET", f"{endpoint}{separator}per_page={PER_PAGE}&page={page}")
            batch = payload.get(list_key, []) if list_key and isinstance(payload, dict) else payload
            if not isinstance(batch, list) or not batch:
                break
            results.extend(item for item in batch if isinstance(item, dict))
            if len(batch) < PER_PAGE:
                break
        return results

    @staticmethod
    def _repo(repo: str) -> str:
        return f"repos/{repo}"

    def _pr(self, ref: PRRef) -> str:
        return f"repos/{ref.repo}/pulls/{ref.number}"

    def _repo_flag(self, repo: str) -> str:
        return repo if self.host == "github.com" else f"{self.host}/{repo}"

    # --- pull requests ----------------------------------------------------

    def pr_meta(self, ref: PRRef) -> PRMeta:
        pr = self._api("GET", self._pr(ref))
        if not isinstance(pr, dict):
            raise ForgeError(f"unexpected pull request response: {str(pr)[:200]}")
        head, base = pr.get("head") or {}, pr.get("base") or {}
        return PRMeta(
            title=str(pr.get("title", "")),
            source_branch=str(head.get("ref", "")),
            target_branch=str(base.get("ref", "")),
            base_sha=str(base.get("sha", "")),
            start_sha=str(base.get("sha", "")),
            head_sha=str(head.get("sha", "")),
            url=str(pr.get("html_url", "")),
        )

    def pr_diffs(self, ref: PRRef) -> list[FileDiff]:
        return [
            FileDiff(item["filename"], item["patch"])
            for item in self._pages(f"{self._pr(ref)}/files")
            if isinstance(item.get("filename"), str) and isinstance(item.get("patch"), str)
        ]

    @staticmethod
    def _review_thread(node: dict[str, Any]) -> Thread:
        comments = (node.get("comments") or {}).get("nodes") or []
        return Thread(
            id=str(node.get("id", "")),
            comments=tuple(
                Comment(
                    str(c.get("databaseId", "")),
                    str(c.get("body", "")),
                    c.get("line") is not None,
                    c.get("path"),
                    c.get("line"),
                )
                for c in comments
            ),
            resolvable=True,
            resolved=bool(node.get("isResolved")),
        )

    def _review_threads(self, ref: PRRef) -> list[Thread]:
        owner, _, name = ref.repo.partition("/")
        threads: list[Thread] = []
        after: str | None = None
        for _ in range(MAX_PAGES):
            data = self._graphql(_THREADS_QUERY, {"owner": owner, "name": name, "number": ref.number, "after": after})
            pr = ((data.get("repository") or {}).get("pullRequest") or {})
            block = pr.get("reviewThreads") or {}
            threads.extend(self._review_thread(node) for node in block.get("nodes") or [])
            info = block.get("pageInfo") or {}
            if not info.get("hasNextPage"):
                break
            after = info.get("endCursor")
        return threads

    def list_threads(self, ref: PRRef) -> list[Thread]:
        general = [
            Thread(f"issuecomment-{c.get('id')}", (Comment(str(c.get("id")), str(c.get("body", "")), False),), False, False)
            for c in self._pages(f"repos/{ref.repo}/issues/{ref.number}/comments")
        ]
        return self._review_threads(ref) + general

    def get_thread(self, ref: PRRef, thread_id: str) -> Thread:
        node = self._graphql(_THREAD_QUERY, {"id": thread_id}).get("node")
        if not isinstance(node, dict):
            raise ForgeError(f"review thread {thread_id} not found")
        return self._review_thread(node)

    def post_comment(self, ref: PRRef, body: str) -> None:
        self._api("POST", f"repos/{ref.repo}/issues/{ref.number}/comments", {"body": body})

    def post_inline(self, ref: PRRef, meta: PRMeta, path: str, anchor: Anchor, body: str) -> Comment:
        payload = {"body": body, "commit_id": meta.head_sha, "path": path, "line": anchor.new_line, "side": "RIGHT"}
        response = self._api("POST", f"{self._pr(ref)}/comments", payload)
        if not isinstance(response, dict) or "id" not in response:
            raise ForgeError(f"unexpected response from GitHub: {str(response)[:200]}")
        return Comment(str(response["id"]), body, response.get("line") is not None)

    def reply(self, ref: PRRef, thread_id: str, body: str) -> None:
        self._graphql(_REPLY, {"id": thread_id, "body": body})

    def set_resolved(self, ref: PRRef, thread_id: str, resolved: bool) -> None:
        self._graphql(_RESOLVE if resolved else _UNRESOLVE, {"id": thread_id})

    def delete_comment(self, ref: PRRef, comment_id: str) -> None:
        self._api("DELETE", f"repos/{ref.repo}/pulls/comments/{comment_id}")

    # --- issues -----------------------------------------------------------

    def create_issue(self, repo: RepoRef, title: str, body: str, labels: list[str]) -> str:
        payload: dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = list(labels)
        issue = self._api("POST", f"repos/{repo.repo}/issues", payload)
        if not isinstance(issue, dict) or not issue.get("html_url"):
            raise ForgeError(f"issue creation returned no URL: {str(issue)[:200]}")
        return str(issue["html_url"])

    # --- Actions variables + secrets (scope "*" = repo, else environment) --

    def _scope_base(self, repo: str, scope: str) -> str:
        if scope == "*":
            return f"repos/{repo}/actions"
        return f"repos/{repo}/environments/{quote(scope, safe='')}"

    def ci_variables(self, repo: RepoRef, key: str) -> dict[str, dict[str, Any]]:
        scopes = ["*"] + [str(e.get("name")) for e in self._pages(f"repos/{repo.repo}/environments", "environments")]
        found: dict[str, dict[str, Any]] = {}
        for scope in scopes:
            base = self._scope_base(repo.repo, scope)
            for item in self._pages(f"{base}/variables", "variables"):
                if item.get("name") == key:
                    found[scope] = ci_record(key, item.get("value"), scope, False)
            for item in self._pages(f"{base}/secrets", "secrets"):
                if item.get("name") == key and scope not in found:
                    found[scope] = ci_record(key, None, scope, True, write_only=True)
        return found

    def _secret(self, action: str, repo: str, key: str, scope: str, value: str | None = None) -> None:
        args = ["gh", "secret", action, key, "-R", self._repo_flag(repo)]
        if scope != "*":
            args += ["--env", scope]
        done = self._cli(args, value)
        if done.returncode != 0:
            raise ForgeError(f"gh secret {action} {key} failed: {(done.stderr or '').strip()[:200]}")

    def ci_create(self, repo: RepoRef, key: str, value: str, scope: str, attributes: dict[str, Any]) -> None:
        if attributes.get("masked"):
            self._secret("set", repo.repo, key, scope, value)
            return
        self._api("POST", f"{self._scope_base(repo.repo, scope)}/variables", {"name": key, "value": value})

    def ci_update(self, repo: RepoRef, key: str, scope: str, value: str, masked: bool = False) -> None:
        if masked:
            self._secret("set", repo.repo, key, scope, value)
            return
        endpoint = f"{self._scope_base(repo.repo, scope)}/variables/{quote(key, safe='')}"
        self._api("PATCH", endpoint, {"name": key, "value": value})

    def ci_delete(self, repo: RepoRef, key: str, scope: str, masked: bool = False) -> None:
        if masked:
            self._secret("delete", repo.repo, key, scope)
            return
        self._api("DELETE", f"{self._scope_base(repo.repo, scope)}/variables/{quote(key, safe='')}")
