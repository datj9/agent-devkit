"""Bitbucket Cloud backend: REST 2.0 at api.bitbucket.org.

Auth (first match wins): BITBUCKET_TOKEN (repository/workspace access token,
sent as Bearer) or BITBUCKET_USERNAME + BITBUCKET_APP_PASSWORD (Basic).

Threads: a top-level PR comment and its replies (`parent`). Resolving uses
POST/DELETE .../comments/<id>/resolve, which Bitbucket Cloud supports on
top-level comments only - so a thread id is always the root comment id.
CI variables are Pipelines variables: scope "*" = repository variables, any
other scope = the deployment environment with that name. Secured variables
list with value None.

Bitbucket Data Center / Server uses a different API and is not supported.
"""

from __future__ import annotations

import base64
import os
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
    split_unified_diff,
)
from .transport import UrlHttp

API = "https://api.bitbucket.org/2.0"
MAX_PAGES = 50


def auth_header(env: dict[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    if env.get("BITBUCKET_TOKEN"):
        return f"Bearer {env['BITBUCKET_TOKEN']}"
    user, password = env.get("BITBUCKET_USERNAME"), env.get("BITBUCKET_APP_PASSWORD")
    if user and password:
        return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    raise ForgeError(
        "Bitbucket credentials missing: export BITBUCKET_TOKEN, or BITBUCKET_USERNAME and "
        "BITBUCKET_APP_PASSWORD (see setup/forge-bitbucket.md)"
    )


class BitbucketForge(Forge):
    name = "bitbucket"

    def __init__(self, host: str = "bitbucket.org", http: Any = None) -> None:
        if host and host not in ("bitbucket.org", "api.bitbucket.org"):
            raise ForgeError(
                f"{host} looks like Bitbucket Data Center; only Bitbucket Cloud (bitbucket.org) is supported"
            )
        self.host = "bitbucket.org"
        self._http = http or UrlHttp(auth_header)

    # --- transport ---------------------------------------------------------

    def _call(self, method: str, path: str, body: Any = None, text: bool = False) -> Any:
        url = path if path.startswith("https://") else f"{API}/{path}"
        return self._http.request(method, url, body, text)

    def _pages(self, path: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        separator = "&" if "?" in path else "?"
        url: str | None = f"{path}{separator}pagelen=100"
        for _ in range(MAX_PAGES):
            if not url:
                break
            payload = self._call("GET", url)
            if not isinstance(payload, dict):
                raise ForgeError(f"unexpected Bitbucket page: {str(payload)[:200]}")
            results.extend(item for item in payload.get("values") or [] if isinstance(item, dict))
            url = payload.get("next")
        return results

    @staticmethod
    def _repo(repo: str) -> str:
        return f"repositories/{repo}"

    def _pr(self, ref: PRRef) -> str:
        return f"repositories/{ref.repo}/pullrequests/{ref.number}"

    # --- pull requests ----------------------------------------------------

    def pr_meta(self, ref: PRRef) -> PRMeta:
        pr = self._call("GET", self._pr(ref))
        if not isinstance(pr, dict):
            raise ForgeError(f"unexpected pull request response: {str(pr)[:200]}")
        source, destination = pr.get("source") or {}, pr.get("destination") or {}
        base_sha = str((destination.get("commit") or {}).get("hash", ""))
        return PRMeta(
            title=str(pr.get("title", "")),
            source_branch=str((source.get("branch") or {}).get("name", "")),
            target_branch=str((destination.get("branch") or {}).get("name", "")),
            base_sha=base_sha,
            start_sha=base_sha,
            head_sha=str((source.get("commit") or {}).get("hash", "")),
            url=str(((pr.get("links") or {}).get("html") or {}).get("href", "")),
        )

    def pr_diffs(self, ref: PRRef) -> list[FileDiff]:
        raw = self._call("GET", f"{self._pr(ref)}/diff", text=True)
        return split_unified_diff(raw if isinstance(raw, str) else "")

    def _all_threads(self, ref: PRRef) -> list[Thread]:
        comments = [c for c in self._pages(f"{self._pr(ref)}/comments") if not c.get("deleted")]
        roots = [c for c in comments if not c.get("parent")]
        children: dict[str, list[dict[str, Any]]] = {}
        for comment in comments:
            parent = (comment.get("parent") or {}).get("id")
            if parent is not None:
                children.setdefault(str(parent), []).append(comment)

        def as_comment(item: dict[str, Any]) -> Comment:
            body = str((item.get("content") or {}).get("raw", ""))
            inline = item.get("inline") or {}
            return Comment(str(item.get("id", "")), body, bool(inline), inline.get("path"), inline.get("to"))

        return [
            Thread(
                id=str(root.get("id", "")),
                comments=(as_comment(root), *(as_comment(c) for c in children.get(str(root.get("id")), []))),
                resolvable=True,
                resolved=bool(root.get("resolution")),
            )
            for root in roots
        ]

    def list_threads(self, ref: PRRef) -> list[Thread]:
        return self._all_threads(ref)

    def get_thread(self, ref: PRRef, thread_id: str) -> Thread:
        for thread in self._all_threads(ref):
            if thread.id == str(thread_id):
                return thread
        raise ForgeError(f"comment thread {thread_id} not found on PR {ref.number}")

    def post_comment(self, ref: PRRef, body: str) -> None:
        self._call("POST", f"{self._pr(ref)}/comments", {"content": {"raw": body}})

    def post_inline(self, ref: PRRef, meta: PRMeta, path: str, anchor: Anchor, body: str) -> Comment:
        payload = {"content": {"raw": body}, "inline": {"path": path, "to": anchor.new_line}}
        response = self._call("POST", f"{self._pr(ref)}/comments", payload)
        if not isinstance(response, dict) or "id" not in response:
            raise ForgeError(f"unexpected response from Bitbucket: {str(response)[:200]}")
        return Comment(str(response["id"]), body, bool(response.get("inline")))

    def reply(self, ref: PRRef, thread_id: str, body: str) -> None:
        self._call("POST", f"{self._pr(ref)}/comments", {"content": {"raw": body}, "parent": {"id": int(thread_id)}})

    def set_resolved(self, ref: PRRef, thread_id: str, resolved: bool) -> None:
        self._call("POST" if resolved else "DELETE", f"{self._pr(ref)}/comments/{thread_id}/resolve")

    def delete_comment(self, ref: PRRef, comment_id: str) -> None:
        self._call("DELETE", f"{self._pr(ref)}/comments/{comment_id}")

    # --- issues -----------------------------------------------------------

    def create_issue(self, repo: RepoRef, title: str, body: str, labels: list[str]) -> str:
        # Bitbucket issues have no free-form labels; they are dropped.
        issue = self._call("POST", f"{self._repo(repo.repo)}/issues", {"title": title, "content": {"raw": body}})
        href = ((issue or {}).get("links") or {}).get("html", {}).get("href") if isinstance(issue, dict) else None
        if not href:
            raise ForgeError(f"issue creation returned no URL (is the issue tracker enabled?): {str(issue)[:200]}")
        return str(href)

    # --- Pipelines variables ----------------------------------------------

    def _environments(self, repo: str) -> dict[str, str]:
        return {str(e.get("name")): str(e.get("uuid")) for e in self._pages(f"{self._repo(repo)}/environments")}

    def _variables_path(self, repo: str, scope: str) -> str:
        if scope == "*":
            return f"{self._repo(repo)}/pipelines_config/variables"
        uuid = self._environments(repo).get(scope)
        if not uuid:
            raise ForgeError(f"no deployment environment named {scope!r} in {repo}")
        return f"{self._repo(repo)}/deployments_config/environments/{quote(uuid, safe='')}/variables"

    def _find(self, repo: str, key: str, scope: str) -> tuple[str, dict[str, Any]]:
        path = self._variables_path(repo, scope)
        for item in self._pages(path):
            if item.get("key") == key:
                return path, item
        raise ForgeError(f"{key} does not exist in scope {scope!r}")

    def ci_variables(self, repo: RepoRef, key: str) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        scopes = {"*": f"{self._repo(repo.repo)}/pipelines_config/variables"}
        for name, uuid in self._environments(repo.repo).items():
            scopes[name] = f"{self._repo(repo.repo)}/deployments_config/environments/{quote(uuid, safe='')}/variables"
        for scope, path in scopes.items():
            for item in self._pages(path):
                if item.get("key") == key:
                    secured = bool(item.get("secured"))
                    found[scope] = ci_record(key, None if secured else item.get("value"), scope, secured)
        return found

    def ci_create(self, repo: RepoRef, key: str, value: str, scope: str, attributes: dict[str, Any]) -> None:
        body = {"key": key, "value": value, "secured": bool(attributes.get("masked"))}
        self._call("POST", self._variables_path(repo.repo, scope), body)

    def ci_update(self, repo: RepoRef, key: str, scope: str, value: str, masked: bool = False) -> None:
        path, item = self._find(repo.repo, key, scope)
        body = {"key": key, "value": value, "secured": bool(item.get("secured") or masked)}
        self._call("PUT", f"{path}/{quote(str(item.get('uuid')), safe='')}", body)

    def ci_delete(self, repo: RepoRef, key: str, scope: str, masked: bool = False) -> None:
        path, item = self._find(repo.repo, key, scope)
        self._call("DELETE", f"{path}/{quote(str(item.get('uuid')), safe='')}")
