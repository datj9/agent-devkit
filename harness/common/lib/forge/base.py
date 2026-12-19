"""Forge-neutral types, the backend interface, and diff helpers.

Every backend (GitHub, GitLab, Bitbucket Cloud) implements `Forge`. Callers
never branch on the forge name; they call these methods and get these types.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class ForgeError(RuntimeError):
    """A forge call failed or returned something unusable. Message is user-facing."""


class ForgeResponseError(ForgeError):
    """The call reported success but its output could not be read.

    The write may have landed, so callers must re-read instead of retrying.
    """


@dataclass(frozen=True)
class RepoRef:
    forge: str
    host: str
    repo: str  # owner/name, group/sub/project, or workspace/slug


@dataclass(frozen=True)
class PRRef:
    forge: str
    host: str
    repo: str
    number: int

    @property
    def repo_ref(self) -> RepoRef:
        return RepoRef(self.forge, self.host, self.repo)


@dataclass(frozen=True)
class PRMeta:
    title: str
    source_branch: str
    target_branch: str
    base_sha: str
    start_sha: str
    head_sha: str
    url: str


@dataclass(frozen=True)
class FileDiff:
    path: str
    diff: str


@dataclass(frozen=True)
class Anchor:
    new_line: int
    old_line: int | None  # set for unchanged context lines, None for added lines


@dataclass(frozen=True)
class Comment:
    id: str
    body: str
    anchored: bool
    path: str | None = None  # file the comment is anchored to, when anchored
    line: int | None = None  # new-side line, when anchored


@dataclass(frozen=True)
class Thread:
    id: str
    comments: tuple[Comment, ...]
    resolvable: bool
    resolved: bool

    @property
    def bodies(self) -> list[str]:
        return [comment.body for comment in self.comments]


class Forge(ABC):
    """Operations every backend supports. CI `scope` "*" means repo-wide."""

    name: str = ""

    @abstractmethod
    def pr_meta(self, ref: PRRef) -> PRMeta: ...

    @abstractmethod
    def pr_diffs(self, ref: PRRef) -> list[FileDiff]: ...

    @abstractmethod
    def list_threads(self, ref: PRRef) -> list[Thread]: ...

    @abstractmethod
    def get_thread(self, ref: PRRef, thread_id: str) -> Thread: ...

    @abstractmethod
    def post_comment(self, ref: PRRef, body: str) -> None: ...

    @abstractmethod
    def post_inline(self, ref: PRRef, meta: PRMeta, path: str, anchor: Anchor, body: str) -> Comment: ...

    @abstractmethod
    def reply(self, ref: PRRef, thread_id: str, body: str) -> None: ...

    @abstractmethod
    def set_resolved(self, ref: PRRef, thread_id: str, resolved: bool) -> None: ...

    @abstractmethod
    def delete_comment(self, ref: PRRef, comment_id: str) -> None: ...

    @abstractmethod
    def create_issue(self, repo: RepoRef, title: str, body: str, labels: list[str]) -> str: ...

    @abstractmethod
    def ci_variables(self, repo: RepoRef, key: str) -> dict[str, dict[str, Any]]: ...

    @abstractmethod
    def ci_create(self, repo: RepoRef, key: str, value: str, scope: str, attributes: dict[str, Any]) -> None: ...

    @abstractmethod
    def ci_update(self, repo: RepoRef, key: str, scope: str, value: str, masked: bool = False) -> None: ...

    @abstractmethod
    def ci_delete(self, repo: RepoRef, key: str, scope: str, masked: bool = False) -> None: ...


def ci_record(key: str, value: str | None, scope: str, masked: bool, **extra: Any) -> dict[str, Any]:
    """The normalized CI variable shape every backend returns."""
    return {"key": key, "value": value, "environment_scope": scope, "masked": masked, **extra}


# --- JSON helpers -------------------------------------------------------------


def parse_json_pages(text: str) -> Any:
    """`--paginate` concatenates one JSON document per page; merge list pages."""
    decoder = json.JSONDecoder()
    pages, position = [], 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        page, position = decoder.raw_decode(text, position)
        pages.append(page)
    if not pages:
        return None
    if len(pages) == 1:
        return pages[0]
    if all(isinstance(page, list) for page in pages):
        return [item for page in pages for item in page]
    return pages


# --- diff helpers -------------------------------------------------------------

_HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def _walk_hunks(diff_text: str):
    """Yield (new_line, old_line_or_None) for every line a comment can anchor to."""
    old_line = new_line = 0
    in_hunk = False
    for raw_line in diff_text.splitlines():
        header = _HUNK.match(raw_line)
        if header:
            old_line, new_line = int(header.group(1)), int(header.group(2))
            in_hunk = True
            continue
        if not in_hunk or raw_line.startswith("\\"):
            continue
        if raw_line.startswith("-"):
            old_line += 1
        elif raw_line.startswith("+"):
            yield new_line, None
            new_line += 1
        else:
            yield new_line, old_line
            old_line += 1
            new_line += 1


def build_anchor_map(diffs: list[FileDiff]) -> dict[tuple[str, int], Anchor]:
    """Map (path, new_line) -> Anchor for every postable line of the diff."""
    anchors: dict[tuple[str, int], Anchor] = {}
    for file_diff in diffs:
        for new_line, old_line in _walk_hunks(file_diff.diff):
            anchors[(file_diff.path, new_line)] = Anchor(new_line=new_line, old_line=old_line)
    return anchors


def split_unified_diff(raw: str) -> list[FileDiff]:
    """Split a `git diff` style text into per-file hunks keyed by the new path."""
    files: list[FileDiff] = []
    path: str | None = None
    hunks: list[str] = []

    def flush() -> None:
        if path and hunks:
            files.append(FileDiff(path, "\n".join(hunks) + "\n"))

    for line in raw.splitlines():
        if line.startswith("diff --git "):
            flush()
            path, hunks = None, []
        elif line.startswith("+++ ") and not hunks:
            target = line[4:].strip()
            path = None if target == "/dev/null" else re.sub(r"^b/", "", target)
        elif line.startswith("@@") or hunks:
            hunks.append(line)
    flush()
    return files
