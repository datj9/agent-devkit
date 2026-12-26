"""Issue creation routed by the configured `tracker`.

forge trackers (github-issues | gitlab-issues | bitbucket-issues) go through
the forge adapter; `none` writes a local markdown file under .devkit/issues/;
jira | linear | notion are not reachable from here - the calling skill files
them through that tool's own MCP server or CLI.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import devkit_config

from .base import Forge, ForgeError, RepoRef


def _slug(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:60] or "issue"


def write_local_issue(root: Path, title: str, body: str, labels: list[str]) -> str:
    directory = root / ".devkit" / "issues"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = directory / f"{stamp}-{_slug(title)}.md"
    label_line = f"\nLabels: {', '.join(labels)}\n" if labels else "\n"
    path.write_text(f"# {title}\n{label_line}\n{body.rstrip()}\n")
    return str(path)


def create_issue(
    config: dict[str, Any],
    forge: Forge,
    repo: RepoRef,
    title: str,
    body: str,
    labels: list[str],
    root: Path | None = None,
) -> str:
    """Create the issue where `tracker` says. Returns a URL or a file path."""
    tracker = devkit_config.effective_tracker(config, forge.name)
    if tracker == "none":
        return write_local_issue(root or devkit_config.find_repo_root(Path.cwd()), title, body, labels)
    if tracker.endswith("-issues"):
        wanted = tracker[: -len("-issues")]
        if wanted != forge.name:
            raise ForgeError(f"tracker {tracker} does not match this repo's forge ({forge.name}); fix .devkit/config.json")
        return forge.create_issue(repo, title, body, labels)
    raise ForgeError(
        f"tracker is {tracker}: file the issue with the {tracker} MCP server or CLI "
        "(the forge adapter only creates forge-native issues)"
    )
