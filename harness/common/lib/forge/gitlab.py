"""GitLab backend: `glab api` against REST /api/v4 (gitlab.com or self-managed)."""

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
CI_ATTRIBUTES = ("variable_type", "protected", "raw", "description")


class GitLabForge(Forge):
    name = "gitlab"

    def __init__(self, host: str = "gitlab.com", cli: CliRunner | None = None) -> None:
        self.host = host or "gitlab.com"
        self._cli = cli or run_cli

    # --- transport ---------------------------------------------------------

    def _api(self, method: str, endpoint: str, body: Any = None, paginate: bool = False) -> Any:
        base = ["glab", "api", "--hostname", self.host]
        return call_json_api(self._cli, base, method, endpoint, body=body, paginate=paginate)

    def _pages(self, endpoint: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        separator = "&" if "?" in endpoint else "?"
        for page in range(1, MAX_PAGES + 1):
            batch = self._api("GET", f"{endpoint}{separator}per_page={PER_PAGE}&page={page}")
            if not isinstance(batch, list) or not batch:
                break
            results.extend(item for item in batch if isinstance(item, dict))
            if len(batch) < PER_PAGE:
                break
        return results

    @staticmethod
    def _project(repo: str) -> str:
        return f"projects/{quote(repo, safe='')}"

    def _mr(self, ref: PRRef) -> str:
        return f"{self._project(ref.repo)}/merge_requests/{ref.number}"

    # --- pull (merge) requests --------------------------------------------

    def pr_meta(self, ref: PRRef) -> PRMeta:
        mr = self._api("GET", self._mr(ref))
        if not isinstance(mr, dict) or not isinstance(mr.get("diff_refs"), dict):
            raise ForgeError("could not read the MR diff_refs - check the URL and `glab auth status`")
        refs = {key: str(value) for key, value in mr["diff_refs"].items()}
        return PRMeta(
            title=str(mr.get("title", "")),
            source_branch=str(mr.get("source_branch", "")),
            target_branch=str(mr.get("target_branch", "")),
            base_sha=refs.get("base_sha", ""),
            start_sha=refs.get("start_sha") or refs.get("base_sha", ""),
            head_sha=refs.get("head_sha", ""),
            url=str(mr.get("web_url", "")),
        )

    def pr_diffs(self, ref: PRRef) -> list[FileDiff]:
        return [
            FileDiff(item["new_path"], item["diff"])
            for item in self._pages(f"{self._mr(ref)}/diffs")
            if isinstance(item.get("new_path"), str) and isinstance(item.get("diff"), str)
        ]

    @staticmethod
    def _thread(discussion: dict[str, Any]) -> Thread:
        notes = [n for n in discussion.get("notes") or [] if isinstance(n, dict)]
        resolvable = [n for n in notes if n.get("resolvable")]
        return Thread(
            id=str(discussion.get("id", "")),
            comments=tuple(
                Comment(
                    str(n.get("id", "")),
                    str(n.get("body", "")),
                    bool(n.get("position")),
                    (n.get("position") or {}).get("new_path"),
                    (n.get("position") or {}).get("new_line"),
                )
                for n in notes
            ),
            resolvable=bool(resolvable),
            resolved=bool(resolvable) and all(n.get("resolved") for n in resolvable),
        )

    def list_threads(self, ref: PRRef) -> list[Thread]:
        return [self._thread(d) for d in self._pages(f"{self._mr(ref)}/discussions")]

    def get_thread(self, ref: PRRef, thread_id: str) -> Thread:
        discussion = self._api("GET", f"{self._mr(ref)}/discussions/{thread_id}")
        if not isinstance(discussion, dict):
            raise ForgeError(f"unexpected discussion response for {thread_id}")
        return self._thread(discussion)

    def post_comment(self, ref: PRRef, body: str) -> None:
        self._api("POST", f"{self._mr(ref)}/notes", {"body": body})

    def post_inline(self, ref: PRRef, meta: PRMeta, path: str, anchor: Anchor, body: str) -> Comment:
        # GitLab honours `position` only as a nested JSON object, and a context
        # line needs old_line too or the anchor is silently dropped. start_sha is
        # its own ref and diverges from base_sha once the target branch moves.
        position: dict[str, Any] = {
            "position_type": "text",
            "base_sha": meta.base_sha,
            "start_sha": meta.start_sha or meta.base_sha,
            "head_sha": meta.head_sha,
            "new_path": path,
            "old_path": path,
            "new_line": anchor.new_line,
        }
        if anchor.old_line is not None:
            position["old_line"] = anchor.old_line
        response = self._api("POST", f"{self._mr(ref)}/discussions", {"body": body, "position": position})
        notes = response.get("notes") if isinstance(response, dict) else None
        if not isinstance(notes, list) or not notes or not isinstance(notes[0], dict):
            raise ForgeError(f"unexpected response from GitLab: {str(response)[:200]}")
        return Comment(str(notes[0].get("id", "")), body, bool(notes[0].get("position")))

    def reply(self, ref: PRRef, thread_id: str, body: str) -> None:
        self._api("POST", f"{self._mr(ref)}/discussions/{thread_id}/notes", {"body": body})

    def set_resolved(self, ref: PRRef, thread_id: str, resolved: bool) -> None:
        flag = "true" if resolved else "false"
        self._api("PUT", f"{self._mr(ref)}/discussions/{thread_id}?resolved={flag}")

    def delete_comment(self, ref: PRRef, comment_id: str) -> None:
        self._api("DELETE", f"{self._mr(ref)}/notes/{comment_id}")

    # --- issues -----------------------------------------------------------

    def create_issue(self, repo: RepoRef, title: str, body: str, labels: list[str]) -> str:
        payload: dict[str, Any] = {"title": title, "description": body}
        if labels:
            payload["labels"] = ",".join(labels)
        issue = self._api("POST", f"{self._project(repo.repo)}/issues", payload)
        if not isinstance(issue, dict) or not issue.get("web_url"):
            raise ForgeError(f"issue creation returned no URL: {str(issue)[:200]}")
        return str(issue["web_url"])

    # --- CI/CD variables (scope = environment_scope, "*" = all) ----------

    def _variables_url(self, repo: str, key: str | None = None, scope: str | None = None) -> str:
        url = f"{self._project(repo)}/variables"
        if key:
            url += f"/{quote(key, safe='')}"
        if scope is not None:
            url += f"?filter%5Benvironment_scope%5D={quote(scope, safe='')}"
        return url

    def ci_variables(self, repo: RepoRef, key: str) -> dict[str, dict[str, Any]]:
        variables = self._api("GET", self._variables_url(repo.repo) + f"?per_page={PER_PAGE}", paginate=True) or []
        found: dict[str, dict[str, Any]] = {}
        for item in variables:
            if not isinstance(item, dict) or item.get("key") != key:
                continue
            scope = str(item.get("environment_scope", "*"))
            extra = {attr: item[attr] for attr in CI_ATTRIBUTES if attr in item}
            found[scope] = ci_record(key, item.get("value"), scope, bool(item.get("masked")), **extra)
        return found

    def ci_create(self, repo: RepoRef, key: str, value: str, scope: str, attributes: dict[str, Any]) -> None:
        body = {"key": key, "value": value, "environment_scope": scope, **attributes}
        self._api("POST", self._variables_url(repo.repo), body)

    def ci_update(self, repo: RepoRef, key: str, scope: str, value: str, masked: bool = False) -> None:
        self._api("PUT", self._variables_url(repo.repo, key, scope), {"value": value})

    def ci_delete(self, repo: RepoRef, key: str, scope: str, masked: bool = False) -> None:
        self._api("DELETE", self._variables_url(repo.repo, key, scope))
