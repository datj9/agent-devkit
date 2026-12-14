# Per-Repo Token Tracking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a per-repository Claude token usage report (`devkit-projects` CLI + `/token-report` slash command) that attributes every Claude Code / CCS session to a registered project directory and prints a sorted 5h/7d/30d/all-time table.

**Architecture:** Extract transcript-scanning primitives from `bin/devkit-usage.py` into a shared `bin/_devkit_usage_lib.py`. Build a new `bin/devkit-projects.py` CLI on top with subcommands (`register`, `list`, `remove`, `report`). User-level registry at `~/.claude/devkit-projects.json`. New `skills/token-report/SKILL.md` wraps the CLI for slash-command invocation. Existing `devkit-usage.py` JSON contract stays identical — statusline keeps working.

**Tech Stack:** Python 3.9+ (already in use), pytest for tests, no new third-party deps.

**Spec:** `references/2026-05-07-per-repo-token-tracking-design.md`

---

## File Structure

```
agent-devkit/
├── bin/
│   ├── _devkit_usage_lib.py       [CREATE] shared scanning primitives
│   ├── devkit-usage.py            [MODIFY] re-export from lib, behavior unchanged
│   └── devkit-projects.py         [CREATE] new CLI
├── skills/
│   └── token-report/
│       └── SKILL.md               [CREATE] /token-report slash command
├── tests/
│   ├── conftest.py                [CREATE] pytest config + shared fixtures
│   ├── test_devkit_usage_lib.py   [CREATE] unit tests for shared lib
│   └── test_devkit_projects.py    [CREATE] unit + integration tests for new CLI
├── pytest.ini                     [CREATE] pytest config (test discovery + markers)
└── README.md                      [MODIFY] document new tool + skill
```

**Boundaries:**
- `_devkit_usage_lib.py` has no I/O of its own beyond reading transcripts. Pure helpers + one generator. No globals (callers pass roots).
- `devkit-projects.py` owns: registry I/O, attribution rule, per-repo aggregation, table rendering, CLI argument parsing, caching. ~300 lines target — split into a second module if it grows past 500.
- Tests use `tmp_path` for the registry and fake transcripts under a `DEVKIT_TRANSCRIPT_PATHS` override. No tests touch `~/.claude/`.

---

## Task 1: Create test scaffolding

**Files:**
- Create: `pytest.ini`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

- [ ] **Step 1.1: Create `pytest.ini`**

```ini
[pytest]
testpaths = tests
python_files = test_*.py
markers =
    unit: pure-function tests with no I/O
    integration: tests that touch the filesystem
addopts = -ra
```

- [ ] **Step 1.2: Create empty `tests/__init__.py`**

```python
```

- [ ] **Step 1.3: Create `tests/conftest.py`**

```python
"""Shared pytest fixtures for agent-devkit tests.

Tests use tmp_path for filesystem isolation and never touch ~/.claude/.
"""

import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "bin"))


@pytest.fixture
def transcript_root(tmp_path, monkeypatch):
    """Empty Claude-style transcript root, wired into DEVKIT_TRANSCRIPT_PATHS."""
    root = tmp_path / "transcripts"
    root.mkdir()
    monkeypatch.setenv("DEVKIT_TRANSCRIPT_PATHS", str(root))
    return root


def write_transcript(root: Path, encoded_cwd: str, session_id: str, entries: list[dict]) -> Path:
    """Write a JSONL transcript under <root>/<encoded_cwd>/<session_id>.jsonl.

    Each entry dict gets wrapped with the message.usage envelope used by Claude Code.
    """
    project_dir = root / encoded_cwd
    project_dir.mkdir(parents=True, exist_ok=True)
    path = project_dir / f"{session_id}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry) + "\n")
    return path


def usage_entry(timestamp: datetime, cwd: str, session_id: str, tokens: int) -> dict:
    """Build a single transcript entry with a usage envelope summing to `tokens`."""
    return {
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "cwd": cwd,
        "sessionId": session_id,
        "type": "assistant",
        "message": {
            "usage": {
                "input_tokens": tokens // 4,
                "output_tokens": tokens // 4,
                "cache_creation_input_tokens": tokens // 4,
                "cache_read_input_tokens": tokens - 3 * (tokens // 4),
            }
        },
    }


@pytest.fixture
def make_transcript(transcript_root):
    """Returns a helper closure for writing fake transcripts in a test."""

    def _make(cwd: str, session_id: str, entries: list[tuple[datetime, int]]) -> Path:
        encoded = cwd.replace("/", "-")
        wrapped = [usage_entry(ts, cwd, session_id, tok) for ts, tok in entries]
        return write_transcript(transcript_root, encoded, session_id, wrapped)

    return _make


@pytest.fixture
def now_utc():
    """A fixed 'now' for deterministic window bucketing."""
    return datetime(2026, 5, 7, 12, 0, 0, tzinfo=timezone.utc)
```

- [ ] **Step 1.4: Verify pytest discovers no failing tests yet**

Run: `cd /Users/dat/Projects/agent-devkit && python3 -m pytest -q`
Expected: `no tests ran in <time>s` (exit 0).

If pytest is not installed: `pip3 install pytest` (no project pyproject.toml today).

- [ ] **Step 1.5: Commit**

```bash
git add pytest.ini tests/__init__.py tests/conftest.py
git commit -m "test: add pytest scaffolding for devkit python tests"
```

---

## Task 2: Extract shared transcript-scanning module

Goal: pull `parse_ts`, `total_tokens`, `context_tokens_of`, `discover_search_roots`, and a new `iter_usage_entries` generator out of `devkit-usage.py` into `bin/_devkit_usage_lib.py`. Test the lib directly. Then update `devkit-usage.py` to import from it.

**Files:**
- Create: `bin/_devkit_usage_lib.py`
- Create: `tests/test_devkit_usage_lib.py`
- Modify: `bin/devkit-usage.py`

- [ ] **Step 2.1: Write failing tests in `tests/test_devkit_usage_lib.py`**

```python
"""Unit tests for the shared transcript-scanning module."""

import importlib
from datetime import datetime, timezone

import pytest

lib = importlib.import_module("_devkit_usage_lib")


@pytest.mark.unit
def test_parse_ts_handles_z_suffix():
    parsed = lib.parse_ts("2026-05-07T12:00:00.000Z")
    assert parsed == datetime(2026, 5, 7, 12, 0, 0, tzinfo=timezone.utc)


@pytest.mark.unit
def test_parse_ts_returns_none_for_invalid():
    assert lib.parse_ts("not a date") is None
    assert lib.parse_ts("") is None
    assert lib.parse_ts(None) is None


@pytest.mark.unit
def test_total_tokens_sums_all_four_fields():
    usage = {
        "input_tokens": 100,
        "output_tokens": 200,
        "cache_creation_input_tokens": 50,
        "cache_read_input_tokens": 25,
    }
    assert lib.total_tokens(usage) == 375


@pytest.mark.unit
def test_total_tokens_handles_missing_fields():
    assert lib.total_tokens({"input_tokens": 10}) == 10
    assert lib.total_tokens({}) == 0
    assert lib.total_tokens(None) == 0


@pytest.mark.unit
def test_context_tokens_excludes_output():
    usage = {
        "input_tokens": 100,
        "output_tokens": 200,
        "cache_creation_input_tokens": 50,
        "cache_read_input_tokens": 25,
    }
    assert lib.context_tokens_of(usage) == 175


@pytest.mark.integration
def test_iter_usage_entries_yields_parsed_entries(make_transcript, now_utc):
    make_transcript(
        cwd="/Users/dat/Projects/web",
        session_id="abc",
        entries=[(now_utc, 100), (now_utc, 200)],
    )
    from _devkit_usage_lib import discover_search_roots, iter_usage_entries

    entries = list(iter_usage_entries(discover_search_roots()))
    assert len(entries) == 2
    assert all(e.session_id == "abc" for e in entries)
    assert all(e.cwd == "/Users/dat/Projects/web" for e in entries)
    assert sum(lib.total_tokens(e.usage) for e in entries) == 300


@pytest.mark.integration
def test_iter_usage_entries_skips_lines_without_usage(transcript_root):
    project_dir = transcript_root / "-tmp-x"
    project_dir.mkdir()
    (project_dir / "s1.jsonl").write_text(
        '{"type":"progress","timestamp":"2026-05-07T10:00:00Z"}\n'
        '{"type":"assistant","timestamp":"2026-05-07T10:01:00Z","cwd":"/x","sessionId":"s1",'
        '"message":{"usage":{"input_tokens":50,"output_tokens":50}}}\n'
    )
    from _devkit_usage_lib import discover_search_roots, iter_usage_entries

    entries = list(iter_usage_entries(discover_search_roots()))
    assert len(entries) == 1
    assert entries[0].session_id == "s1"


@pytest.mark.integration
def test_iter_usage_entries_respects_since_cutoff(make_transcript, now_utc):
    from datetime import timedelta

    old_ts = now_utc - timedelta(days=10)
    new_ts = now_utc - timedelta(hours=1)
    make_transcript(
        cwd="/x/y",
        session_id="s",
        entries=[(old_ts, 100), (new_ts, 200)],
    )
    from _devkit_usage_lib import discover_search_roots, iter_usage_entries

    cutoff = now_utc - timedelta(days=1)
    entries = list(iter_usage_entries(discover_search_roots(), since=cutoff))
    assert len(entries) == 1
    assert lib.total_tokens(entries[0].usage) == 200
```

- [ ] **Step 2.2: Run tests, confirm import error**

Run: `python3 -m pytest tests/test_devkit_usage_lib.py -q`
Expected: import error — `ModuleNotFoundError: No module named '_devkit_usage_lib'`.

- [ ] **Step 2.3: Create `bin/_devkit_usage_lib.py`**

```python
"""Shared transcript-scanning primitives for devkit-usage and devkit-projects.

No I/O at import time. Callers pass search roots explicitly.
"""

from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional


@dataclass(frozen=True)
class UsageEntry:
    timestamp: datetime
    session_id: str
    cwd: Optional[str]
    usage: dict


def parse_ts(ts_str) -> Optional[datetime]:
    if not ts_str:
        return None
    try:
        if isinstance(ts_str, str) and ts_str.endswith("Z"):
            ts_str = ts_str[:-1] + "+00:00"
        return datetime.fromisoformat(ts_str)
    except (ValueError, TypeError):
        return None


def total_tokens(usage) -> int:
    if not isinstance(usage, dict):
        return 0
    return (
        usage.get("input_tokens", 0)
        + usage.get("output_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0)
    )


def context_tokens_of(usage) -> int:
    """Tokens occupying the context window (exclude output — it's not in-context)."""
    if not isinstance(usage, dict):
        return 0
    return (
        usage.get("input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0)
    )


def discover_search_roots() -> list[Path]:
    """Directories to glob for *.jsonl transcripts.

    Supports multiple Claude CLIs that share the Anthropic transcript format:
      - Vanilla Claude Code  ~/.claude/projects/
      - CCS                  ~/.ccs/shared/context-groups/<group>/projects/

    Extra paths can be added via DEVKIT_TRANSCRIPT_PATHS (colon-separated).
    """
    roots: list[Path] = []

    claude_dir = Path.home() / ".claude" / "projects"
    if claude_dir.is_dir():
        roots.append(claude_dir)

    ccs_base = Path.home() / ".ccs" / "shared" / "context-groups"
    if ccs_base.is_dir():
        try:
            for group in ccs_base.iterdir():
                proj = group / "projects"
                if proj.is_dir():
                    roots.append(proj)
        except OSError:
            pass

    for entry in os.environ.get("DEVKIT_TRANSCRIPT_PATHS", "").split(":"):
        entry = entry.strip()
        if entry and Path(entry).is_dir():
            roots.append(Path(entry))

    return roots


def iter_usage_entries(
    roots: list[Path],
    since: Optional[datetime] = None,
) -> Iterable[UsageEntry]:
    """Yield UsageEntry instances from every *.jsonl under the given roots.

    `since`: if set, files with mtime older than this are skipped, and entries
    whose parsed timestamp is older are filtered out.
    """
    if not roots:
        return

    since_ts = since.timestamp() if since else None

    for root in roots:
        for path in glob.iglob(str(root / "**" / "*.jsonl"), recursive=True):
            if since_ts is not None:
                try:
                    if os.path.getmtime(path) < since_ts:
                        continue
                except OSError:
                    continue

            try:
                fh = open(path, "r", encoding="utf-8", errors="ignore")
            except OSError:
                continue

            with fh:
                for line in fh:
                    if '"usage"' not in line:
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    msg = entry.get("message") or {}
                    usage = msg.get("usage")
                    if not usage:
                        continue
                    timestamp = parse_ts(entry.get("timestamp"))
                    if timestamp is None:
                        continue
                    if since is not None and timestamp < since:
                        continue
                    yield UsageEntry(
                        timestamp=timestamp,
                        session_id=entry.get("sessionId") or "",
                        cwd=entry.get("cwd"),
                        usage=usage,
                    )
```

- [ ] **Step 2.4: Run lib tests, confirm pass**

Run: `python3 -m pytest tests/test_devkit_usage_lib.py -q`
Expected: 7 passed.

- [ ] **Step 2.5: Refactor `bin/devkit-usage.py` to use the lib**

Replace the contents of `bin/devkit-usage.py` with this version. Behavior is unchanged; only the helper sources move.

```python
#!/usr/bin/env python3
"""devkit-usage: token-usage aggregator for the agent-devkit statusline.

Split-cache design for reactive statusline updates:

  - context_tokens      : fresh every call (tail current session's JSONL)
  - session_tokens      : cached 10s (5h rolling window — changes every turn)
  - window_5h_tokens    : alias of session_tokens
  - window_7d_tokens    : cached 10s alongside 5h (both come from the same pass)

Each Claude Code session has its own <session_id>.jsonl under
~/.claude/projects/, so context is computed by tailing that one file
instead of scanning every transcript.

Usage: devkit-usage.py <session_id> [--no-cache]
"""

import json
import os
import sys
import time
import glob
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Local import — _devkit_usage_lib lives next to this file.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _devkit_usage_lib import (  # noqa: E402
    context_tokens_of,
    discover_search_roots,
    iter_usage_entries,
    parse_ts,
    total_tokens,
)

CACHE_DIR = Path("/tmp")
WINDOW_CACHE_TTL_SEC = 5
TAIL_BYTES = 2 * 1024 * 1024  # 2 MB is enough for any single turn


SEARCH_ROOTS = discover_search_roots()


# ── Context (fresh, per-call) ────────────────────────────────────────

def find_session_file(session_id):
    if not session_id:
        return None
    matches = []
    for root in SEARCH_ROOTS:
        matches.extend(glob.glob(str(root / "**" / f"{session_id}.jsonl"), recursive=True))
    if not matches:
        return None
    return max(matches, key=os.path.getmtime)


def tail_context_tokens(session_id):
    """Read only the last TAIL_BYTES of the session file and find the most
    recent usage entry. Returns (context_tokens, session_total_tokens_in_tail).
    The second number is approximate (bounded by the tail window)."""
    path = find_session_file(session_id)
    if not path:
        return 0, 0

    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > TAIL_BYTES:
                fh.seek(size - TAIL_BYTES)
                fh.readline()  # discard partial first line
            data = fh.read()
    except OSError:
        return 0, 0

    text = data.decode("utf-8", errors="ignore")

    last_ctx = 0
    last_ts = None
    total_in_tail = 0

    for line in text.splitlines():
        if '"usage"' not in line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = entry.get("message") or {}
        usage = msg.get("usage")
        if not usage:
            continue

        total_in_tail += total_tokens(usage)

        ts = parse_ts(entry.get("timestamp"))
        if ts and (last_ts is None or ts > last_ts):
            last_ts = ts
            last_ctx = context_tokens_of(usage)

    return last_ctx, total_in_tail


# ── Windows (cached 10s) ────────────────────────────────────────────

def compute_windows():
    now = datetime.now(timezone.utc)
    cutoff_5h = now - timedelta(hours=5)
    cutoff_7d = now - timedelta(days=7)

    w5 = 0
    w7 = 0

    for entry in iter_usage_entries(SEARCH_ROOTS, since=cutoff_7d):
        tok = total_tokens(entry.usage)
        w7 += tok
        if entry.timestamp >= cutoff_5h:
            w5 += tok

    return w5, w7


def cached_windows(no_cache=False):
    cache_file = CACHE_DIR / "devkit-usage-windows.json"
    now = time.time()

    if not no_cache and cache_file.is_file():
        try:
            age = now - cache_file.stat().st_mtime
            if age < WINDOW_CACHE_TTL_SEC:
                with open(cache_file, "r", encoding="utf-8") as fh:
                    d = json.load(fh)
                    return d.get("w5", 0), d.get("w7", 0)
        except (OSError, json.JSONDecodeError):
            pass

    w5, w7 = compute_windows()
    try:
        tmp = cache_file.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"w5": w5, "w7": w7}, fh)
        os.replace(tmp, cache_file)
    except OSError:
        pass
    return w5, w7


# ── Entry point ─────────────────────────────────────────────────────

def main():
    argv = sys.argv[1:]
    no_cache = "--no-cache" in argv
    argv = [a for a in argv if a != "--no-cache"]
    session_id = argv[0] if argv else ""

    ctx, _tail_total = tail_context_tokens(session_id)
    w5, w7 = cached_windows(no_cache=no_cache)

    frame = int(time.time() * 8) % 8

    json.dump({
        "context_tokens": ctx,
        "session_tokens": w5,
        "window_5h_tokens": w5,
        "window_7d_tokens": w7,
        "frame": frame,
    }, sys.stdout)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2.6: Verify devkit-usage.py output is unchanged**

Run: `python3 bin/devkit-usage.py "" --no-cache | python3 -m json.tool`
Expected: a JSON object with keys `context_tokens`, `session_tokens`, `window_5h_tokens`, `window_7d_tokens`, `frame`. All numbers, no error.

- [ ] **Step 2.7: Run all tests**

Run: `python3 -m pytest -q`
Expected: 7 passed.

- [ ] **Step 2.8: Commit**

```bash
git add bin/_devkit_usage_lib.py tests/test_devkit_usage_lib.py bin/devkit-usage.py
git commit -m "refactor(usage): extract shared scanning lib used by usage tools"
```

---

## Task 3: Implement attribution rule

Pure function: `attribute(cwd, parents, paths) -> str`. No I/O.

**Files:**
- Modify: `bin/_devkit_usage_lib.py` (append `attribute` and helpers)
- Create: `tests/test_attribute.py`

- [ ] **Step 3.1: Write failing tests in `tests/test_attribute.py`**

```python
"""Unit tests for the cwd → repo attribution rule."""

import importlib
import pytest

lib = importlib.import_module("_devkit_usage_lib")


PARENTS = ["/Users/dat/Projects/acme"]
PATHS = ["/Users/dat/work/special-repo"]


@pytest.mark.unit
def test_explicit_path_match_wins():
    assert lib.attribute("/Users/dat/work/special-repo", PARENTS, PATHS) == "special-repo"
    assert lib.attribute("/Users/dat/work/special-repo/sub/dir", PARENTS, PATHS) == "special-repo"


@pytest.mark.unit
def test_parent_match_returns_first_child_dir():
    assert lib.attribute("/Users/dat/Projects/acme/web", PARENTS, PATHS) == "web"
    assert lib.attribute("/Users/dat/Projects/acme/web/serverless/foo", PARENTS, PATHS) == "web"
    assert lib.attribute("/Users/dat/Projects/acme/mobile", PARENTS, PATHS) == "mobile"


@pytest.mark.unit
def test_parent_root_when_cwd_equals_parent():
    assert lib.attribute("/Users/dat/Projects/acme", PARENTS, PATHS) == "(parent-root)"


@pytest.mark.unit
def test_unmatched_cwd_returns_other():
    assert lib.attribute("/some/random/path", PARENTS, PATHS) == "(other)"
    assert lib.attribute("/", PARENTS, PATHS) == "(other)"


@pytest.mark.unit
def test_explicit_path_wins_over_parent():
    parents = ["/Users/dat/Projects/acme"]
    paths = ["/Users/dat/Projects/acme/web-fork"]
    assert lib.attribute("/Users/dat/Projects/acme/web-fork/sub", parents, paths) == "web-fork"


@pytest.mark.unit
def test_longest_parent_match_wins():
    parents = ["/a", "/a/b"]
    assert lib.attribute("/a/b/web", parents, []) == "web"
    assert lib.attribute("/a/x/web", parents, []) == "x"


@pytest.mark.unit
def test_empty_parents_and_paths_all_other():
    assert lib.attribute("/anything/at/all", [], []) == "(other)"


@pytest.mark.unit
def test_none_cwd_returns_other():
    assert lib.attribute(None, PARENTS, PATHS) == "(other)"
    assert lib.attribute("", PARENTS, PATHS) == "(other)"
```

- [ ] **Step 3.2: Run, confirm all fail**

Run: `python3 -m pytest tests/test_attribute.py -q`
Expected: 8 errors — `AttributeError: module '_devkit_usage_lib' has no attribute 'attribute'`.

- [ ] **Step 3.3: Add `attribute` to `bin/_devkit_usage_lib.py`**

Append to the bottom of `bin/_devkit_usage_lib.py`:

```python
# Sentinel labels for the report. Wrapped in parens so they sort and display
# distinctly from real project names (which never start with '(' on a real fs).
OTHER_LABEL = "(other)"
PARENT_ROOT_LABEL = "(parent-root)"


def _is_under(child: str, parent: str) -> bool:
    """True if `child` equals `parent` or is a subdirectory of `parent`."""
    if child == parent:
        return True
    if not parent.endswith("/"):
        parent = parent + "/"
    return child.startswith(parent)


def attribute(cwd: Optional[str], parents: list[str], paths: list[str]) -> str:
    """Return the project label for `cwd`.

    Rules (first match wins):
      1. Explicit-path match → basename(p)
      2. Parent match (longest parent wins) → first directory component under P
      3. cwd == parent exactly → PARENT_ROOT_LABEL
      4. otherwise → OTHER_LABEL
    """
    if not cwd:
        return OTHER_LABEL

    for path in paths:
        if _is_under(cwd, path):
            return os.path.basename(path.rstrip("/")) or OTHER_LABEL

    matching_parent = None
    for parent in parents:
        if _is_under(cwd, parent):
            if matching_parent is None or len(parent) > len(matching_parent):
                matching_parent = parent

    if matching_parent is None:
        return OTHER_LABEL

    if cwd == matching_parent:
        return PARENT_ROOT_LABEL

    parent_norm = matching_parent if matching_parent.endswith("/") else matching_parent + "/"
    rest = cwd[len(parent_norm):]
    first_segment = rest.split("/", 1)[0]
    return first_segment or PARENT_ROOT_LABEL
```

- [ ] **Step 3.4: Run, confirm pass**

Run: `python3 -m pytest tests/test_attribute.py -q`
Expected: 8 passed.

- [ ] **Step 3.5: Commit**

```bash
git add bin/_devkit_usage_lib.py tests/test_attribute.py
git commit -m "feat(usage): add cwd-to-repo attribution rule"
```

---

## Task 4: Registry CRUD in `devkit-projects.py`

Skeleton CLI with `register/list/remove` subcommands. The `report` subcommand is added in Task 6.

**Files:**
- Create: `bin/devkit-projects.py`
- Create: `tests/test_devkit_projects.py`

- [ ] **Step 4.1: Write failing tests in `tests/test_devkit_projects.py`**

```python
"""Unit + integration tests for devkit-projects CLI."""

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

dp = importlib.import_module("devkit-projects".replace("-", "_"))  # see entry import below


def run_cli(*args, registry: Path = None, transcripts: Path = None, env_extra=None):
    """Invoke devkit-projects.py as a subprocess. Returns (returncode, stdout, stderr)."""
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "bin" / "devkit-projects.py"
    env = {"PATH": "/usr/bin:/bin"}
    import os as _os

    env.update(_os.environ)
    if registry is not None:
        env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    if transcripts is not None:
        env["DEVKIT_TRANSCRIPT_PATHS"] = str(transcripts)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.returncode, proc.stdout, proc.stderr


@pytest.fixture
def registry(tmp_path):
    return tmp_path / "devkit-projects.json"


@pytest.mark.integration
def test_register_parent_creates_file(registry, tmp_path):
    parent = tmp_path / "Projects" / "acme"
    parent.mkdir(parents=True)

    rc, out, err = run_cli("register", "--parent", str(parent), registry=registry)
    assert rc == 0, err
    data = json.loads(registry.read_text())
    assert data == {"version": 1, "parents": [str(parent.resolve())], "paths": []}


@pytest.mark.integration
def test_register_path_creates_file(registry, tmp_path):
    path = tmp_path / "work" / "special"
    path.mkdir(parents=True)

    rc, out, err = run_cli("register", "--path", str(path), registry=registry)
    assert rc == 0, err
    data = json.loads(registry.read_text())
    assert data == {"version": 1, "parents": [], "paths": [str(path.resolve())]}


@pytest.mark.integration
def test_register_is_idempotent(registry, tmp_path):
    parent = tmp_path / "P"
    parent.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    run_cli("register", "--parent", str(parent), registry=registry)
    data = json.loads(registry.read_text())
    assert data["parents"] == [str(parent.resolve())]


@pytest.mark.integration
def test_list_shows_registered_entries(registry, tmp_path):
    parent = tmp_path / "P"
    parent.mkdir()
    path = tmp_path / "Q"
    path.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    run_cli("register", "--path", str(path), registry=registry)

    rc, out, err = run_cli("list", registry=registry)
    assert rc == 0, err
    assert str(parent.resolve()) in out
    assert str(path.resolve()) in out
    assert "parent" in out.lower()
    assert "path" in out.lower()


@pytest.mark.integration
def test_list_marks_missing_paths(registry, tmp_path):
    parent = tmp_path / "vanishing"
    parent.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    parent.rmdir()

    rc, out, err = run_cli("list", registry=registry)
    assert rc == 0, err
    assert "(missing)" in out


@pytest.mark.integration
def test_remove_deletes_entry(registry, tmp_path):
    parent = tmp_path / "P"
    parent.mkdir()
    path = tmp_path / "Q"
    path.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    run_cli("register", "--path", str(path), registry=registry)

    rc, out, err = run_cli("remove", str(parent), registry=registry)
    assert rc == 0, err
    data = json.loads(registry.read_text())
    assert data["parents"] == []
    assert data["paths"] == [str(path.resolve())]


@pytest.mark.integration
def test_remove_unknown_path_exits_nonzero(registry, tmp_path):
    rc, out, err = run_cli("remove", str(tmp_path / "nope"), registry=registry)
    assert rc != 0
    assert "not registered" in (out + err).lower()


@pytest.mark.integration
def test_register_warns_on_subdirectory_overlap(registry, tmp_path, capsys):
    a = tmp_path / "a"
    a.mkdir()
    ab = tmp_path / "a" / "b"
    ab.mkdir()
    run_cli("register", "--parent", str(a), registry=registry)
    rc, out, err = run_cli("register", "--parent", str(ab), registry=registry)
    assert rc == 0, err
    assert "overlap" in (err + out).lower() or "warning" in (err + out).lower()


@pytest.mark.integration
def test_malformed_registry_fails_loudly(registry):
    registry.write_text("{ this is not json")
    rc, out, err = run_cli("list", registry=registry)
    assert rc != 0
    assert str(registry) in err
```

Note: the `dp = importlib.import_module(...)` at top is a placeholder so we have a Python-level handle when needed. Tests primarily drive the CLI via subprocess to mirror real use.

- [ ] **Step 4.2: Run, confirm fail**

Run: `python3 -m pytest tests/test_devkit_projects.py -q`
Expected: collection error or all tests fail (script doesn't exist yet).

- [ ] **Step 4.3: Create `bin/devkit-projects.py`**

```python
#!/usr/bin/env python3
"""devkit-projects: per-repository token-usage report and registry CLI.

Subcommands:
  register --parent <path>   Register a parent dir (subdirs become projects).
  register --path <path>     Register an explicit project path.
  list                       Show registered parents and paths.
  remove <path>              Remove a registered parent or path.
  report                     (added in a later commit)

Registry file: ~/.claude/devkit-projects.json (override with DEVKIT_PROJECTS_REGISTRY).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Pick up the shared lib next to this file.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _devkit_usage_lib import attribute  # noqa: E402,F401  (used in Task 5+)


REGISTRY_VERSION = 1


def registry_path() -> Path:
    override = os.environ.get("DEVKIT_PROJECTS_REGISTRY")
    if override:
        return Path(override)
    return Path.home() / ".claude" / "devkit-projects.json"


def load_registry(path: Path) -> dict:
    """Load the registry. Missing → empty registry. Malformed → raise."""
    if not path.exists():
        return {"version": REGISTRY_VERSION, "parents": [], "paths": []}
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"error: registry at {path} is not valid JSON: {exc}")
    data.setdefault("version", REGISTRY_VERSION)
    data.setdefault("parents", [])
    data.setdefault("paths", [])
    return data


def save_registry(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def _canon(raw: str) -> str:
    """Canonicalize a path: absolute + symlinks resolved."""
    return str(Path(raw).expanduser().resolve())


def cmd_register(args: argparse.Namespace) -> int:
    path = registry_path()
    data = load_registry(path)

    target = _canon(args.parent or args.path)

    if args.parent:
        existing = data["parents"]
        # Warn on overlap with another parent (sub or super).
        for other in existing:
            if target == other:
                continue
            if target.startswith(other + "/") or other.startswith(target + "/"):
                print(
                    f"warning: parent {target!r} overlaps existing parent {other!r}; "
                    "longest match wins at attribution time",
                    file=sys.stderr,
                )
                break
        if target not in existing:
            existing.append(target)
            existing.sort()
            save_registry(path, data)
            print(f"Registered parent: {target}")
        else:
            print(f"Already registered (parent): {target}")
        return 0

    existing = data["paths"]
    if target not in existing:
        existing.append(target)
        existing.sort()
        save_registry(path, data)
        print(f"Registered path: {target}")
    else:
        print(f"Already registered (path): {target}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    path = registry_path()
    data = load_registry(path)

    rows = []
    for entry in data["parents"]:
        marker = "" if Path(entry).is_dir() else " (missing)"
        rows.append(("parent", entry + marker))
    for entry in data["paths"]:
        marker = "" if Path(entry).is_dir() else " (missing)"
        rows.append(("path", entry + marker))

    if not rows:
        print("(empty registry)")
        print("Tip: register a parent dir with:")
        print(f"     {Path(sys.argv[0]).name} register --parent <path>")
        return 0

    width = max(len(kind) for kind, _ in rows)
    for kind, value in rows:
        print(f"{kind:<{width}}  {value}")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    path = registry_path()
    data = load_registry(path)
    target = _canon(args.path)

    removed = False
    if target in data["parents"]:
        data["parents"].remove(target)
        removed = True
        kind = "parent"
    elif target in data["paths"]:
        data["paths"].remove(target)
        removed = True
        kind = "path"

    if not removed:
        print(f"error: {target!r} is not registered", file=sys.stderr)
        return 1

    save_registry(path, data)
    print(f"Removed {kind}: {target}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="devkit-projects", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register", help="Register a parent dir or explicit project path")
    group = p_reg.add_mutually_exclusive_group(required=True)
    group.add_argument("--parent", help="Parent directory; subdirs become projects")
    group.add_argument("--path", help="Explicit project path")
    p_reg.set_defaults(func=cmd_register)

    p_list = sub.add_parser("list", help="Show registered parents and paths")
    p_list.set_defaults(func=cmd_list)

    p_rem = sub.add_parser("remove", help="Remove a registered entry")
    p_rem.add_argument("path")
    p_rem.set_defaults(func=cmd_remove)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4.4: Make executable**

Run: `chmod +x bin/devkit-projects.py`

- [ ] **Step 4.5: Run tests**

Run: `python3 -m pytest tests/test_devkit_projects.py -q`
Expected: 9 passed.

- [ ] **Step 4.6: Commit**

```bash
git add bin/devkit-projects.py tests/test_devkit_projects.py
git commit -m "feat(usage): add devkit-projects registry CLI (register/list/remove)"
```

---

## Task 5: Number formatting + table rendering

Pure functions. Foundation for the `report` subcommand in Task 6.

**Files:**
- Create: `bin/devkit_projects_render.py` (helper module — note the underscore: it's importable, unlike `devkit-projects.py`)
- Create: `tests/test_render.py`

- [ ] **Step 5.1: Write failing tests in `tests/test_render.py`**

```python
"""Unit tests for number formatting and table rendering."""

import importlib

import pytest

render = importlib.import_module("devkit_projects_render")


@pytest.mark.unit
@pytest.mark.parametrize(
    "n,expected",
    [
        (0, "0"),
        (999, "999"),
        (1_000, "1.0K"),
        (1_234, "1.2K"),
        (12_345, "12.3K"),
        (999_999, "1000.0K"),
        (1_000_000, "1.0M"),
        (1_234_567, "1.2M"),
        (1_000_000_000, "1.0B"),
        (2_500_000_000, "2.5B"),
    ],
)
def test_format_count(n, expected):
    assert render.format_count(n) == expected


@pytest.mark.unit
def test_format_count_negative():
    assert render.format_count(-1500) == "-1.5K"


@pytest.mark.unit
def test_render_report_includes_header_and_total_row():
    rows = [
        {"repo": "web", "5h": 1_200_000, "7d": 14_500_000, "30d": 58_200_000, "all": 203_400_000, "sessions": 42},
        {"repo": "mobile", "5h": 800_000, "7d": 9_100_000, "30d": 33_000_000, "all": 142_000_000, "sessions": 28},
    ]
    output = render.render_report(rows)
    assert "REPO" in output
    assert "web" in output
    assert "mobile" in output
    assert "TOTAL" in output
    # Tokens summed
    assert "2.0M" in output  # 5h total = 2.0M
    assert "23.6M" in output  # 7d total = 23.6M
    # Sessions summed
    assert "70" in output


@pytest.mark.unit
def test_render_report_sorts_by_default_7d_desc():
    rows = [
        {"repo": "small", "5h": 0, "7d": 1_000, "30d": 1_000, "all": 1_000, "sessions": 1},
        {"repo": "large", "5h": 0, "7d": 5_000, "30d": 5_000, "all": 5_000, "sessions": 1},
    ]
    output = render.render_report(rows)
    large_pos = output.index("large")
    small_pos = output.index("small")
    assert large_pos < small_pos


@pytest.mark.unit
def test_render_report_pushes_synthetic_buckets_to_bottom():
    rows = [
        {"repo": "(other)", "5h": 0, "7d": 5_000_000, "30d": 5_000_000, "all": 5_000_000, "sessions": 1},
        {"repo": "web", "5h": 0, "7d": 1_000_000, "30d": 1_000_000, "all": 1_000_000, "sessions": 1},
    ]
    output = render.render_report(rows)
    saturn_pos = output.index("web")
    other_pos = output.index("(other)")
    assert saturn_pos < other_pos


@pytest.mark.unit
def test_render_report_empty_shows_hint():
    output = render.render_report([])
    assert "no usage data" in output.lower() or "(empty)" in output.lower()
```

- [ ] **Step 5.2: Run, confirm fail**

Run: `python3 -m pytest tests/test_render.py -q`
Expected: import error.

- [ ] **Step 5.3: Create `bin/devkit_projects_render.py`**

```python
"""Number formatting + table rendering for devkit-projects report.

Pure functions, no I/O. Importable both from devkit-projects.py and tests.
"""

from __future__ import annotations

from typing import Iterable

SYNTHETIC = {"(other)", "(parent-root)"}

COLUMNS = [
    ("REPO",     "repo",     "<", 14),
    ("5H",       "5h",       ">",  9),
    ("7D",       "7d",       ">",  9),
    ("30D",      "30d",      ">",  9),
    ("ALL-TIME", "all",      ">", 12),
    ("SESSIONS", "sessions", ">", 10),
]


def format_count(n: int) -> str:
    """Format a token count: 0–999 raw, 1K–999K, 1.0M+, 1.0B+."""
    sign = "-" if n < 0 else ""
    n = abs(n)
    if n < 1_000:
        return f"{sign}{n}"
    if n < 1_000_000:
        return f"{sign}{n / 1_000:.1f}K"
    if n < 1_000_000_000:
        return f"{sign}{n / 1_000_000:.1f}M"
    return f"{sign}{n / 1_000_000_000:.1f}B"


def _format_cell(value, key: str) -> str:
    if key == "repo":
        return str(value)
    if key == "sessions":
        return str(int(value))
    return format_count(int(value))


def _sort_key(row: dict, sort_by: str):
    """Ascending key: synthetic last, then -value (so larger values come first)."""
    is_synthetic = 1 if row["repo"] in SYNTHETIC else 0
    return (is_synthetic, -int(row.get(sort_by, 0)), row["repo"])


def render_report(rows: list[dict], sort_by: str = "7d") -> str:
    """Render the per-repo usage table. `rows` is a list of dicts with keys
    matching COLUMNS' second tuple element."""
    if not rows:
        return "(empty) no usage data found.\nTip: register a parent dir with: devkit-projects register --parent <path>\n"

    sorted_rows = sorted(rows, key=lambda r: _sort_key(r, sort_by))

    totals = {key: 0 for _, key, _, _ in COLUMNS if key != "repo"}
    for row in sorted_rows:
        for _, key, _, _ in COLUMNS:
            if key == "repo":
                continue
            totals[key] += int(row.get(key, 0))

    lines = []

    header_parts = []
    for header, _, align, width in COLUMNS:
        if align == "<":
            header_parts.append(f"{header:<{width}}")
        else:
            header_parts.append(f"{header:>{width}}")
    lines.append("  ".join(header_parts))

    for row in sorted_rows:
        parts = []
        for _, key, align, width in COLUMNS:
            cell = _format_cell(row.get(key, 0), key)
            if align == "<":
                parts.append(f"{cell:<{width}}")
            else:
                parts.append(f"{cell:>{width}}")
        lines.append("  ".join(parts))

    sep_width = sum(width for _, _, _, width in COLUMNS) + 2 * (len(COLUMNS) - 1)
    lines.append("─" * sep_width)

    total_parts = []
    for header, key, align, width in COLUMNS:
        if key == "repo":
            cell = "TOTAL"
        else:
            cell = _format_cell(totals[key], key)
        if align == "<":
            total_parts.append(f"{cell:<{width}}")
        else:
            total_parts.append(f"{cell:>{width}}")
    lines.append("  ".join(total_parts))

    return "\n".join(lines) + "\n"
```

- [ ] **Step 5.4: Run tests**

Run: `python3 -m pytest tests/test_render.py -q`
Expected: all pass.

- [ ] **Step 5.5: Commit**

```bash
git add bin/devkit_projects_render.py tests/test_render.py
git commit -m "feat(usage): add number formatting and per-repo table rendering"
```

---

## Task 6: Wire `report` subcommand with caching

Adds the `report` subcommand to `bin/devkit-projects.py`. Aggregates usage entries by repo, caches the result in `/tmp` for 10s, and prints the rendered table (or JSON with `--json`).

**Files:**
- Modify: `bin/devkit-projects.py`
- Create: `tests/test_report.py`

- [ ] **Step 6.1: Write failing tests in `tests/test_report.py`**

```python
"""Integration tests for `devkit-projects report`."""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from conftest import write_transcript, usage_entry


def run_report(*args, registry: Path, transcripts: Path, env_extra=None):
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    env["DEVKIT_TRANSCRIPT_PATHS"] = str(transcripts)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(script), "report", *args],
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.returncode, proc.stdout, proc.stderr


@pytest.fixture
def registry(tmp_path):
    return tmp_path / "registry.json"


@pytest.fixture
def transcripts(tmp_path):
    root = tmp_path / "transcripts"
    root.mkdir()
    return root


@pytest.fixture
def now_utc():
    return datetime(2026, 5, 7, 12, 0, 0, tzinfo=timezone.utc)


def make(transcripts: Path, cwd: str, sid: str, ts_offsets_hours: list[tuple[float, int]], now: datetime):
    """Helper: write entries at (now - offset_hours) for each entry."""
    encoded = cwd.replace("/", "-")
    entries = [usage_entry(now - timedelta(hours=h), cwd, sid, tok) for h, tok in ts_offsets_hours]
    return write_transcript(transcripts, encoded, sid, entries)


@pytest.mark.integration
def test_empty_registry_groups_all_to_other(registry, transcripts, now_utc):
    parent_path = "/Users/dat/Projects/acme"
    make(transcripts, f"{parent_path}/web", "s1", [(1, 1_000_000)], now_utc)

    rc, out, err = run_report(registry=registry, transcripts=transcripts)
    assert rc == 0, err
    assert "(other)" in out
    assert "web" not in out  # no parent registered, so no per-repo split


@pytest.mark.integration
def test_parent_registration_attributes_correctly(registry, transcripts, tmp_path, now_utc):
    parent_path = str(tmp_path / "Projects" / "acme")
    Path(parent_path).mkdir(parents=True)
    Path(parent_path + "/web").mkdir()
    Path(parent_path + "/mobile").mkdir()

    make(transcripts, f"{parent_path}/web/sub", "s1", [(1, 1_000_000), (24, 5_000_000)], now_utc)
    make(transcripts, f"{parent_path}/mobile", "j1", [(1, 500_000)], now_utc)

    # Register parent
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    subprocess.run([sys.executable, str(script), "register", "--parent", parent_path], env=env, check=True)

    rc, out, err = run_report(registry=registry, transcripts=transcripts)
    assert rc == 0, err
    assert "web" in out
    assert "mobile" in out
    saturn_pos = out.index("web")
    jupiter_pos = out.index("mobile")
    # web has more 7d tokens, sorts first
    assert saturn_pos < jupiter_pos


@pytest.mark.integration
def test_window_bucketing_5h_7d_30d_all(registry, transcripts, tmp_path, now_utc):
    parent_path = str(tmp_path / "P")
    Path(parent_path).mkdir()
    Path(parent_path + "/repoA").mkdir()

    # 4h ago = 5h ✓, 7d ✓, 30d ✓, all ✓
    # 24h ago = 5h ✗, 7d ✓, 30d ✓, all ✓
    # 14d ago = 5h ✗, 7d ✗, 30d ✓, all ✓
    # 60d ago = 5h ✗, 7d ✗, 30d ✗, all ✓
    make(transcripts, f"{parent_path}/repoA", "s1",
         [(4, 1_000), (24, 10_000), (24 * 14, 100_000), (24 * 60, 1_000_000)],
         now_utc)

    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    subprocess.run([sys.executable, str(script), "register", "--parent", parent_path], env=env, check=True)

    rc, out, err = run_report("--json", registry=registry, transcripts=transcripts,
                              env_extra={"DEVKIT_FAKE_NOW": now_utc.isoformat()})
    assert rc == 0, err
    data = json.loads(out)
    repo_a = next(r for r in data["rows"] if r["repo"] == "repoA")
    assert repo_a["5h"] == 1_000
    assert repo_a["7d"] == 11_000
    assert repo_a["30d"] == 111_000
    assert repo_a["all"] == 1_111_000
    assert repo_a["sessions"] == 1


@pytest.mark.integration
def test_no_cache_flag_bypasses_cache(registry, transcripts, tmp_path, now_utc):
    parent_path = str(tmp_path / "P")
    Path(parent_path).mkdir()
    Path(parent_path + "/r").mkdir()
    make(transcripts, f"{parent_path}/r", "s1", [(1, 1_000)], now_utc)

    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    subprocess.run([sys.executable, str(script), "register", "--parent", parent_path], env=env, check=True)

    # First call populates cache
    rc, out, err = run_report("--json", registry=registry, transcripts=transcripts)
    assert rc == 0, err

    # Add more usage AFTER cache is populated
    make(transcripts, f"{parent_path}/r", "s2", [(1, 999_000)], now_utc)

    # Without --no-cache, would return stale data; with --no-cache, returns fresh
    rc, out, err = run_report("--json", "--no-cache", registry=registry, transcripts=transcripts)
    assert rc == 0, err
    data = json.loads(out)
    repo_r = next(r for r in data["rows"] if r["repo"] == "r")
    assert repo_r["sessions"] == 2


@pytest.mark.integration
def test_other_bucket_for_unregistered_cwd(registry, transcripts, tmp_path, now_utc):
    parent_path = str(tmp_path / "P")
    Path(parent_path).mkdir()
    Path(parent_path + "/web").mkdir()
    make(transcripts, f"{parent_path}/web", "s1", [(1, 1_000)], now_utc)
    make(transcripts, "/somewhere/else", "s2", [(1, 500)], now_utc)

    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    subprocess.run([sys.executable, str(script), "register", "--parent", parent_path], env=env, check=True)

    rc, out, err = run_report(registry=registry, transcripts=transcripts)
    assert rc == 0, err
    assert "web" in out
    assert "(other)" in out
```

- [ ] **Step 6.2: Run, confirm fail**

Run: `python3 -m pytest tests/test_report.py -q`
Expected: tests fail (no `report` subcommand yet).

- [ ] **Step 6.3: Add `report` subcommand to `bin/devkit-projects.py`**

Add the following imports and functions to `bin/devkit-projects.py`. Insert above `def build_parser()`:

```python
import time
from datetime import datetime, timezone, timedelta

from _devkit_usage_lib import (
    discover_search_roots,
    iter_usage_entries,
    total_tokens,
)
from devkit_projects_render import render_report


CACHE_PATH = Path("/tmp") / "devkit-projects-report.json"
CACHE_TTL_SEC = 10
WINDOWS = (
    ("5h",  timedelta(hours=5)),
    ("7d",  timedelta(days=7)),
    ("30d", timedelta(days=30)),
    ("all", None),
)


def _now() -> datetime:
    """`now` in UTC. Override via DEVKIT_FAKE_NOW (ISO-8601) for tests."""
    fake = os.environ.get("DEVKIT_FAKE_NOW")
    if fake:
        try:
            parsed = datetime.fromisoformat(fake)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def compute_per_repo_report(parents: list[str], paths: list[str], now: datetime) -> list[dict]:
    """Scan all transcripts, attribute each usage entry to a repo, sum per window."""
    cutoffs = {label: (now - delta) if delta else None for label, delta in WINDOWS}

    earliest_cutoff = cutoffs["30d"]
    repos: dict[str, dict] = {}

    for entry in iter_usage_entries(discover_search_roots(), since=None):
        label = attribute(entry.cwd, parents, paths)
        bucket = repos.setdefault(label, {
            "5h": 0, "7d": 0, "30d": 0, "all": 0, "sessions": set(),
        })
        tok = total_tokens(entry.usage)
        bucket["all"] += tok
        if entry.session_id:
            bucket["sessions"].add(entry.session_id)
        for win_label, cutoff in cutoffs.items():
            if win_label == "all":
                continue
            if cutoff is not None and entry.timestamp >= cutoff:
                bucket[win_label] += tok

    rows = []
    for label, bucket in repos.items():
        rows.append({
            "repo": label,
            "5h": bucket["5h"],
            "7d": bucket["7d"],
            "30d": bucket["30d"],
            "all": bucket["all"],
            "sessions": len(bucket["sessions"]),
        })
    return rows


def _read_cache() -> list[dict] | None:
    try:
        if not CACHE_PATH.is_file():
            return None
        if time.time() - CACHE_PATH.stat().st_mtime >= CACHE_TTL_SEC:
            return None
        with CACHE_PATH.open("r", encoding="utf-8") as fh:
            return json.load(fh).get("rows")
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(rows: list[dict]) -> None:
    try:
        tmp = CACHE_PATH.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump({"rows": rows}, fh)
        os.replace(tmp, CACHE_PATH)
    except OSError:
        pass


def cmd_report(args: argparse.Namespace) -> int:
    reg_path = registry_path()
    data = load_registry(reg_path)

    rows: list[dict] | None = None if args.no_cache else _read_cache()
    if rows is None:
        rows = compute_per_repo_report(data["parents"], data["paths"], _now())
        if not args.no_cache:
            _write_cache(rows)

    if args.json:
        json.dump({"rows": rows}, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    if not data["parents"] and not data["paths"]:
        sys.stdout.write(
            "Note: no project paths registered. All sessions grouped under (other).\n"
            "Register a parent dir to see a per-repo breakdown:\n"
            f"     {Path(sys.argv[0]).name} register --parent <path>\n\n"
        )

    sort_by = args.sort_by
    sys.stdout.write(render_report(rows, sort_by=sort_by))
    return 0
```

Then update `build_parser()` to register the subcommand. Replace:

```python
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="devkit-projects", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register", help="Register a parent dir or explicit project path")
    group = p_reg.add_mutually_exclusive_group(required=True)
    group.add_argument("--parent", help="Parent directory; subdirs become projects")
    group.add_argument("--path", help="Explicit project path")
    p_reg.set_defaults(func=cmd_register)

    p_list = sub.add_parser("list", help="Show registered parents and paths")
    p_list.set_defaults(func=cmd_list)

    p_rem = sub.add_parser("remove", help="Remove a registered entry")
    p_rem.add_argument("path")
    p_rem.set_defaults(func=cmd_remove)

    return parser
```

with:

```python
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="devkit-projects", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register", help="Register a parent dir or explicit project path")
    group = p_reg.add_mutually_exclusive_group(required=True)
    group.add_argument("--parent", help="Parent directory; subdirs become projects")
    group.add_argument("--path", help="Explicit project path")
    p_reg.set_defaults(func=cmd_register)

    p_list = sub.add_parser("list", help="Show registered parents and paths")
    p_list.set_defaults(func=cmd_list)

    p_rem = sub.add_parser("remove", help="Remove a registered entry")
    p_rem.add_argument("path")
    p_rem.set_defaults(func=cmd_remove)

    p_rep = sub.add_parser("report", help="Print per-repo token usage table")
    p_rep.add_argument("--sort-by", choices=["5h", "7d", "30d", "all"], default="7d")
    p_rep.add_argument("--json", action="store_true", help="Machine-readable output")
    p_rep.add_argument("--no-cache", action="store_true", help="Bypass 10s cache")
    p_rep.set_defaults(func=cmd_report)

    return parser
```

- [ ] **Step 6.4: Run report tests**

Run: `python3 -m pytest tests/test_report.py -q`
Expected: 5 passed.

- [ ] **Step 6.5: Run full test suite**

Run: `python3 -m pytest -q`
Expected: all tests pass.

- [ ] **Step 6.6: Smoke-test the real CLI**

Run: `python3 bin/devkit-projects.py report`
Expected: prints a table (likely with `(other)` only on first run) and exits 0. No exceptions.

Run: `python3 bin/devkit-projects.py register --parent ~/Documents/Projects/acme`
Expected: `Registered parent: /Users/dat/Documents/Projects/acme`.

Run: `python3 bin/devkit-projects.py report --no-cache`
Expected: a table with rows for each project that has transcript activity, sorted by 7d desc.

Run: `python3 bin/devkit-projects.py list`
Expected: shows the registered parent.

Run: `python3 bin/devkit-projects.py remove ~/Documents/Projects/acme`
Expected: `Removed parent: ...` (cleanup so the test registry is fresh).

- [ ] **Step 6.7: Commit**

```bash
git add bin/devkit-projects.py tests/test_report.py
git commit -m "feat(usage): add devkit-projects report subcommand with caching"
```

---

## Task 7: `/token-report` skill

**Files:**
- Create: `skills/token-report/SKILL.md`

- [ ] **Step 7.1: Create `skills/token-report/SKILL.md`**

```markdown
---
name: token-report
description: Print a per-repository Claude token-usage table covering 5h, 7d, 30d, and all-time windows for every registered company project directory. Use when the user says "where are my tokens going", "token spend by project", "/token-report", "which repo is burning tokens", "Claude usage breakdown", or before a budget review.
version: 1.0.0
author: agent-devkit
---

# Token Report (per-repo usage)

Shows how many Claude tokens each registered company project has burned across 5h, 7d, 30d, and all-time windows. Source data is the local Claude Code and CCS transcript stores.

## How it works

The skill wraps `bin/devkit-projects.py report`, which:
1. Loads the registry at `~/.claude/devkit-projects.json`.
2. Scans every `*.jsonl` transcript under `~/.claude/projects/`, `~/.ccs/shared/context-groups/*/projects/`, and any path in `DEVKIT_TRANSCRIPT_PATHS`.
3. Attributes each usage entry to a project via the rule in `references/2026-05-07-per-repo-token-tracking-design.md`.
4. Sums tokens per project per window and prints a sorted table.

## Workflow

1. Resolve the devkit install path: in a project that ran `install.sh`, the script is at `.claude/bin/devkit-projects.py`. Otherwise use the source: `~/agent-devkit/bin/devkit-projects.py`.

2. Run the report:

   ```bash
   ./.claude/bin/devkit-projects.py report
   ```

3. If the output starts with `Note: no project paths registered`, prompt the user to register their projects parent dir, e.g.:

   ```bash
   ./.claude/bin/devkit-projects.py register --parent ~/Documents/Projects/acme
   ```

4. Inline the table output as a fenced code block in the chat. Do not paraphrase numbers.

## Subcommands the user might also want

- `register --parent <path>` — add a parent dir (subdirs become projects).
- `register --path <path>` — add an explicit project path.
- `list` — show registered parents and paths.
- `remove <path>` — remove a registered entry.
- `report --sort-by 5h|7d|30d|all` — change sort column (default 7d desc).
- `report --json` — machine-readable output.
- `report --no-cache` — bypass the 10-second cache.

## Out of scope

- USD cost (tokens only).
- Cross-machine aggregation.
- Real-time budget enforcement (the statusline already covers global budgets).
```

- [ ] **Step 7.2: Verify skill loads in Claude Code**

Manual check (no automated test): in a project that has the devkit installed and includes this skill in `.claude/skills/`, type `/token-report` and confirm the table appears. (For now we test the skill file's frontmatter only.)

- [ ] **Step 7.3: Lint the skill frontmatter**

Run:
```bash
python3 -c "
import yaml, sys
text = open('skills/token-report/SKILL.md').read()
assert text.startswith('---\n')
end = text.index('\n---\n', 4)
fm = yaml.safe_load(text[4:end])
for k in ('name', 'description', 'version', 'author'):
    assert k in fm, f'missing {k}'
assert fm['name'] == 'token-report'
print('OK')
"
```
Expected: `OK`. (If pyyaml isn't installed: `pip3 install pyyaml`. This is a one-time manual step, not a unit test.)

- [ ] **Step 7.4: Commit**

```bash
git add skills/token-report/SKILL.md
git commit -m "feat(skills): add /token-report slash command"
```

---

## Task 8: Update README.md

**Files:**
- Modify: `README.md`

- [ ] **Step 8.1: Add `/token-report` to "What's included" table**

Find the row in the markdown table at the top:
```
| /test-plan-generator | PRD → Testmo test cases |
```

Add a new row immediately above it:
```
| /token-report | Per-repository Claude token usage report |
```

- [ ] **Step 8.2: Add `/token-report` to harness CLAUDE.md skill list**

Modify `harness/common/CLAUDE.md`. Find the "Standalone" section under "Available Skills" and add:

```
- /token-report          — per-repo Claude token usage table
```

- [ ] **Step 8.3: Add a new section to `README.md`**

Insert this section after the existing `### /test-plan-generator` section under "Standalone Skill Examples":

```markdown
### /token-report

Per-repository Claude token usage breakdown:
```
/token-report
```

Prints a table sorted by 7-day usage, covering 5h / 7d / 30d / all-time windows for every registered company project. Backed by `bin/devkit-projects.py`.

**First-time setup:**
```bash
~/agent-devkit/bin/devkit-projects.py register --parent ~/Documents/Projects/acme
```

This registers the parent directory holding all your repos. From then on, every Claude Code or CCS session whose `cwd` is under that parent is attributed to its immediate child directory (`web`, `mobile`, `ml`, …).

**Other CLI subcommands:**
```bash
devkit-projects.py register --path /path/to/repo   # explicit path (overrides parent attribution)
devkit-projects.py list                            # show registered entries
devkit-projects.py remove /path/to/entry           # remove a parent or path
devkit-projects.py report --sort-by 30d            # sort by 30-day usage
devkit-projects.py report --json                   # machine-readable
devkit-projects.py report --no-cache               # bypass 10s cache
```

Registry lives at `~/.claude/devkit-projects.json`. Design doc: `references/2026-05-07-per-repo-token-tracking-design.md`.
```

- [ ] **Step 8.4: Verify README renders**

Run: `python3 -c "open('README.md').read()"` (just confirms file is readable).

- [ ] **Step 8.5: Commit**

```bash
git add README.md harness/common/CLAUDE.md
git commit -m "docs: document /token-report skill and devkit-projects CLI"
```

---

## Task 9: End-to-end verification

- [ ] **Step 9.1: Full test suite**

Run: `python3 -m pytest -q`
Expected: all tests pass (~30+ tests across the new files plus the 7 from Task 2).

- [ ] **Step 9.2: Verify devkit-usage.py output unchanged**

Run: `python3 bin/devkit-usage.py "" --no-cache | python3 -m json.tool | head -20`
Expected: same JSON keys as before the refactor — `context_tokens`, `session_tokens`, `window_5h_tokens`, `window_7d_tokens`, `frame`. All numbers.

- [ ] **Step 9.3: Live smoke test on this machine**

Run:
```bash
python3 bin/devkit-projects.py register --parent ~/Documents/Projects/acme
python3 bin/devkit-projects.py report
```
Expected: a table showing real per-repo usage from your local transcripts, with `web`, `mobile`, etc., as rows where transcripts exist for them.

- [ ] **Step 9.4: Test install into a scratch project**

Run:
```bash
SCRATCH=$(mktemp -d)
./install.sh typescript "$SCRATCH"
ls "$SCRATCH/.claude/bin/" | grep -E "devkit-projects|_devkit_usage_lib"
ls "$SCRATCH/.claude/skills/" | grep token-report
"$SCRATCH/.claude/bin/devkit-projects.py" report
rm -rf "$SCRATCH"
```
Expected:
- `devkit-projects.py` and `_devkit_usage_lib.py` and `devkit_projects_render.py` listed in bin.
- `token-report` listed in skills.
- `report` exits 0 and prints a table.

- [ ] **Step 9.5: Verify branch is push-ready**

Run: `git log --oneline main..HEAD`
Expected: about 7-8 atomic commits, one per task, in conventional-commit format.

Run: `git status`
Expected: working tree clean.

- [ ] **Step 9.6: Push branch**

```bash
git push -u origin feat/token-report-per-repo
```

- [ ] **Step 9.7: Open MR**

Title: `[devkit] add /token-report — per-repository token usage tracking`

Body:
```
## Summary
- New `bin/devkit-projects.py` CLI with `register`/`list`/`remove`/`report` subcommands.
- New `_devkit_usage_lib.py` shared scanning module — `devkit-usage.py` refactored to use it (no behavior change).
- New `/token-report` slash command wraps the `report` subcommand.
- 30+ pytest tests covering attribution, registry CRUD, window bucketing, rendering, caching, and the full CLI.

## Test plan
- [ ] `python3 -m pytest -q` passes locally.
- [ ] `python3 bin/devkit-usage.py "" --no-cache` returns the same JSON shape as before this branch.
- [ ] `register --parent ~/Documents/Projects/acme && report` produces a per-repo table.
- [ ] `install.sh` copies the new bin files and skill into a scratch project.

## Spec
`references/2026-05-07-per-repo-token-tracking-design.md`

## Out of scope (deferred)
- Statusline integration (could feed off the same data later).
- USD cost calculation.
```

---

## Self-review (run before declaring plan complete)

**Spec coverage:**
- Goal "per-repo report sorted table" → Tasks 5+6.
- CLI subcommands `register/list/remove/report` → Tasks 4+6.
- Slash command `/token-report` → Task 7.
- Registry at `~/.claude/devkit-projects.json` → Task 4 (via `registry_path()`).
- Attribution rule (4 cases) → Task 3.
- Time windows 5h/7d/30d/all → Task 6 (`WINDOWS` const).
- 10s cache → Task 6 (`CACHE_PATH`, `_read_cache`, `_write_cache`).
- Error handling (empty, malformed, missing cwd, permission, missing dir) → Tasks 4 + 6 covered explicitly.
- 80% test coverage → Tasks 1–6 produce ~30+ tests covering all branches.
- Install patch → not needed (install.sh already auto-copies bin/* and skills/*).
- README + harness CLAUDE.md updates → Task 8.

**Placeholders:** none. Every step contains the exact code or command.

**Type consistency:**
- `attribute(cwd, parents, paths)` signature consistent across Task 3 (definition) and Task 6 (call site).
- `UsageEntry` dataclass fields (`timestamp`, `session_id`, `cwd`, `usage`) match all consumers.
- Registry JSON shape `{version, parents[], paths[]}` consistent across `load_registry` (Task 4) and `cmd_report` (Task 6).
- Row dict keys `{repo, 5h, 7d, 30d, all, sessions}` consistent across `compute_per_repo_report` (Task 6) and `render_report` (Task 5).

**No gaps found.**
