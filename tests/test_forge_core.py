"""Forge-neutral parts of the adapter: URL parsing, backend selection, anchors,
issue routing by tracker, and the write-once comment operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

import devkit_config
import forge
from forge import ops
from forge.base import Anchor, Comment, FileDiff, ForgeError, PRMeta, PRRef, RepoRef, Thread, build_anchor_map, split_unified_diff
from forge.issues import create_issue


@pytest.mark.unit
@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/acme/app/pull/12", PRRef("github", "github.com", "acme/app", 12)),
        ("https://gitlab.example.com/g/sub/p/-/merge_requests/5", PRRef("gitlab", "gitlab.example.com", "g/sub/p", 5)),
        ("https://bitbucket.org/team/svc/pull-requests/3/overview", PRRef("bitbucket", "bitbucket.org", "team/svc", 3)),
        ("https://ghe.example.com/acme/app/pull/1/files", PRRef("github", "ghe.example.com", "acme/app", 1)),
    ],
)
def test_parse_pr_url(url: str, expected: PRRef) -> None:
    assert forge.parse_pr_url(url) == expected


@pytest.mark.unit
def test_parse_pr_url_rejects_non_pr_urls() -> None:
    with pytest.raises(ForgeError, match="pull request"):
        forge.parse_pr_url("https://gitlab.example.com/g/p/-/issues/7")


@pytest.mark.unit
def test_get_forge_returns_matching_backend() -> None:
    assert forge.get_forge("github", "github.com").name == "github"
    assert forge.get_forge("gitlab", "gitlab.com").name == "gitlab"
    assert forge.get_forge("bitbucket", "bitbucket.org").name == "bitbucket"
    with pytest.raises(ForgeError):
        forge.get_forge("svn", "x")


@pytest.mark.unit
def test_build_anchor_map_marks_added_and_context_lines() -> None:
    diff = "@@ -10,4 +10,5 @@\n ctx_a\n-removed\n+add1\n+add2\n ctx_b\n"
    anchors = build_anchor_map([FileDiff("a.ts", diff)])
    assert anchors[("a.ts", 10)] == Anchor(10, 10)
    assert anchors[("a.ts", 11)] == Anchor(11, None)
    assert anchors[("a.ts", 13)] == Anchor(13, 12)


@pytest.mark.unit
def test_split_unified_diff_skips_deleted_files() -> None:
    raw = "diff --git a/x b/x\ndeleted file mode 100644\n--- a/x\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n"
    assert split_unified_diff(raw) == []


@pytest.mark.unit
def test_issue_routing_follows_tracker(tmp_path: Path) -> None:
    created: list[tuple] = []

    class Stub:
        name = "github"

        def create_issue(self, repo, title, body, labels):
            created.append((repo.repo, title))
            return "https://github.com/acme/app/issues/1"

    repo = RepoRef("github", "github.com", "acme/app")
    default = devkit_config.with_defaults({})
    assert create_issue(default, Stub(), repo, "Bug", "body", [], root=tmp_path).startswith("https://")
    assert created == [("acme/app", "Bug")]

    local = create_issue(devkit_config.with_defaults({"tracker": "none"}), Stub(), repo, "Bug: x/y", "body", [], root=tmp_path)
    assert Path(local).is_file() and Path(local).parent == tmp_path / ".devkit" / "issues"
    assert "body" in Path(local).read_text()

    with pytest.raises(ForgeError, match="jira"):
        create_issue(devkit_config.with_defaults({"tracker": "jira"}), Stub(), repo, "T", "B", [], root=tmp_path)


# --- write-once operations against an in-memory forge -------------------------


@dataclass
class MemoryForge:
    name: str = "memory"
    threads: list[Thread] = field(default_factory=list)
    diff: str = "@@ -40,3 +40,4 @@\n ctx_a\n ctx_b\n+added\n ctx_c\n"
    anchored: bool = True
    post_raises_after_landing: bool = False
    read_fails: bool = False
    read_fails_after_flag: bool = False
    calls: list[str] = field(default_factory=list)
    _next: int = 100

    def _read(self):
        if self.read_fails:
            raise ForgeError("401 Unauthenticated")

    def pr_meta(self, ref):
        return PRMeta("T", "s", "t", "b", "b", "h", "u")

    def pr_diffs(self, ref):
        self._read()
        return [FileDiff("a.py", self.diff)]

    def list_threads(self, ref):
        self._read()
        self.calls.append("list")
        return list(self.threads)

    def get_thread(self, ref, thread_id):
        self._read()
        self.calls.append("get")
        return next(t for t in self.threads if t.id == thread_id)

    def post_inline(self, ref, meta, path, anchor, body):
        self.calls.append("post_inline")
        self._next += 1
        comment = Comment(str(self._next), body, self.anchored)
        self.threads.append(Thread(str(self._next), (comment,), True, False))
        if self.post_raises_after_landing:
            raise ForgeError("502 Bad Gateway")
        return comment

    def reply(self, ref, thread_id, body):
        self.calls.append("reply")
        index = next(i for i, t in enumerate(self.threads) if t.id == thread_id)
        thread = self.threads[index]
        self.threads[index] = Thread(thread.id, (*thread.comments, Comment("r", body, False)), True, False)
        if self.post_raises_after_landing:
            raise ForgeError("502 Bad Gateway")

    def set_resolved(self, ref, thread_id, resolved):
        self.calls.append(f"flag:{resolved}")
        index = next(i for i, t in enumerate(self.threads) if t.id == thread_id)
        thread = self.threads[index]
        self.threads[index] = Thread(thread.id, thread.comments, True, resolved)
        if self.read_fails_after_flag:
            self.read_fails = True

    def delete_comment(self, ref, comment_id):
        self.calls.append(f"delete:{comment_id}")
        self.threads = [t for t in self.threads if t.comments[0].id != comment_id]


REF = PRRef("memory", "h", "r", 1)


def no_sleep(_seconds: float) -> None:
    return None


@pytest.mark.unit
def test_inline_skips_when_identical_anchored_comment_exists(capsys) -> None:
    mem = MemoryForge(threads=[Thread("1", (Comment("1", "dup", True),), True, False)])
    assert ops.post_inline_once(mem, REF, "a.py", 42, "dup", sleep=no_sleep) == 0
    assert "post_inline" not in mem.calls
    assert capsys.readouterr().out.startswith("SKIP")


@pytest.mark.unit
def test_inline_refuses_line_outside_diff_without_posting(capsys) -> None:
    mem = MemoryForge()
    assert ops.post_inline_once(mem, REF, "a.py", 99, "x", sleep=no_sleep) == 2
    assert "post_inline" not in mem.calls
    assert "not a postable line" in capsys.readouterr().err


@pytest.mark.unit
def test_inline_posts_once_when_write_lands_but_reports_failure() -> None:
    mem = MemoryForge(post_raises_after_landing=True)
    assert ops.post_inline_once(mem, REF, "a.py", 42, "x", sleep=no_sleep) == 0
    assert mem.calls.count("post_inline") == 1


@pytest.mark.unit
def test_inline_removes_its_own_unanchored_comment() -> None:
    mem = MemoryForge(anchored=False)
    assert ops.post_inline_once(mem, REF, "a.py", 42, "x", sleep=no_sleep) == 1
    assert any(call.startswith("delete:") for call in mem.calls)


@pytest.mark.unit
def test_inline_replaces_stale_unanchored_note_only_after_success() -> None:
    mem = MemoryForge(threads=[Thread("7", (Comment("7", "x", False),), False, False)])
    assert ops.post_inline_once(mem, REF, "a.py", 42, "x", sleep=no_sleep) == 0
    assert mem.calls.index("post_inline") < mem.calls.index("delete:7")


@pytest.mark.unit
def test_inline_fails_closed_when_reads_fail() -> None:
    mem = MemoryForge(read_fails=True)
    assert ops.post_inline_once(mem, REF, "a.py", 42, "x", sleep=no_sleep) == 2
    assert "post_inline" not in mem.calls


@pytest.mark.unit
def test_reply_is_write_once_and_resolve_reads_before_writing(capsys) -> None:
    # The in-memory forge reopens a thread on reply, like GitLab does.
    mem = MemoryForge(threads=[Thread("t", (Comment("1", "finding", True),), True, True)])
    assert ops.reply_once(mem, REF, "t", "fixed", "resolve", sleep=no_sleep) == 0
    assert mem.calls.count("reply") == 1 and mem.calls.count("flag:True") == 1
    assert ops.reply_once(mem, REF, "t", "fixed", "resolve", sleep=no_sleep) == 0
    assert mem.calls.count("reply") == 1 and mem.calls.count("flag:True") == 1
    assert "already resolved" in capsys.readouterr().out


@pytest.mark.unit
def test_reopen_flips_a_resolved_thread_once() -> None:
    mem = MemoryForge(threads=[Thread("t", (Comment("1", "f", True), Comment("2", "done", False)), True, True)])
    assert ops.reply_once(mem, REF, "t", "done", "reopen", sleep=no_sleep) == 0
    assert "reply" not in mem.calls and mem.calls.count("flag:False") == 1
    assert ops.reply_once(mem, REF, "t", "done", "reopen", sleep=no_sleep) == 0
    assert mem.calls.count("flag:False") == 1


@pytest.mark.unit
def test_reply_keep_never_touches_flag_and_bad_mode_is_rejected() -> None:
    mem = MemoryForge(threads=[Thread("t", (Comment("1", "f", True),), True, False)])
    assert ops.reply_once(mem, REF, "t", "note", "keep", sleep=no_sleep) == 0
    assert not any(c.startswith("flag") for c in mem.calls)
    assert ops.reply_once(mem, REF, "t", "note", "bogus", sleep=no_sleep) == 2


@pytest.mark.unit
def test_resolve_writes_flag_at_most_once_when_verify_reads_fail() -> None:
    mem = MemoryForge(threads=[Thread("t", (Comment("1", "f", True),), True, False)], read_fails_after_flag=True)
    assert ops.reply_once(mem, REF, "t", "done", "resolve", sleep=no_sleep) == 1
    assert mem.calls.count("flag:True") == 1
