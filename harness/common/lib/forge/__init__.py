"""Forge adapter: one interface over GitHub, GitLab and Bitbucket Cloud.

    from forge import parse_pr_url, get_forge, forge_for_repo
    ref = parse_pr_url("https://github.com/acme/app/pull/12")
    backend = get_forge(ref.forge, ref.host)
    backend.post_comment(ref, "summary")

Backends: forge.github (gh), forge.gitlab (glab), forge.bitbucket (REST 2.0).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .base import Forge, ForgeError, PRRef, RepoRef

_PR_PATTERNS = (
    ("gitlab", re.compile(r"^https?://([^/]+)/(.+?)/-/merge_requests/(\d+)")),
    ("github", re.compile(r"^https?://([^/]+)/([^/]+/[^/]+)/pull/(\d+)")),
    ("bitbucket", re.compile(r"^https?://([^/]+)/([^/]+/[^/]+)/pull-requests/(\d+)")),
)


def parse_pr_url(url: str) -> PRRef:
    """Return the PRRef for a GitHub PR, GitLab MR or Bitbucket PR URL."""
    for forge_name, pattern in _PR_PATTERNS:
        match = pattern.match(url.strip())
        if match:
            return PRRef(forge_name, match.group(1).lower(), match.group(2), int(match.group(3)))
    raise ForgeError(
        f"not a pull request URL: {url!r} - expected https://<host>/<owner>/<repo>/pull/<n> (GitHub), "
        "https://<host>/<group>/<project>/-/merge_requests/<n> (GitLab) or "
        "https://bitbucket.org/<workspace>/<repo>/pull-requests/<n> (Bitbucket)"
    )


def get_forge(name: str | None, host: str = "", **transport: Any) -> Forge:
    """Build the backend for `name`. `transport` passes cli= or http= (tests)."""
    if name == "github":
        from .github import GitHubForge

        return GitHubForge(host=host or "github.com", **transport)
    if name == "gitlab":
        from .gitlab import GitLabForge

        return GitLabForge(host=host or "gitlab.com", **transport)
    if name == "bitbucket":
        from .bitbucket import BitbucketForge

        return BitbucketForge(host=host or "bitbucket.org", **transport)
    raise ForgeError(f"unknown forge {name!r}; expected github, gitlab or bitbucket")


def forge_for_repo(cwd: Path | str | None = None) -> tuple[Forge, RepoRef, dict[str, Any]]:
    """Backend + RepoRef for the repo at `cwd`, from config or the origin remote."""
    import devkit_config

    config = devkit_config.load_config(cwd=cwd)
    try:
        remote = devkit_config.resolve_remote(config, cwd=cwd)
    except devkit_config.ConfigError as exc:
        raise ForgeError(str(exc)) from exc
    host = config["forge_host"] or remote.host
    return get_forge(remote.forge, host), RepoRef(str(remote.forge), host, remote.repo), config


__all__ = ["Forge", "ForgeError", "PRRef", "RepoRef", "forge_for_repo", "get_forge", "parse_pr_url"]
