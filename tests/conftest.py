"""Shared pytest fixtures for agent-devkit tests.

Tests use tmp_path for filesystem isolation and never touch ~/.claude/.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "harness" / "common" / "bin"))
sys.path.insert(0, str(REPO_ROOT / "harness" / "common" / "lib"))


@pytest.fixture(autouse=True)
def _isolated_devkit_global_config(tmp_path_factory, monkeypatch):
    """Keep the developer's real ~/.config/agent-devkit/config.json out of tests.

    Hooks and scripts run as subprocesses inherit os.environ, so this also
    covers them.
    """
    missing = tmp_path_factory.mktemp("devkit-global") / "config.json"
    monkeypatch.setenv("DEVKIT_GLOBAL_CONFIG", str(missing))


@pytest.fixture
def transcript_root(tmp_path, monkeypatch):
    """Empty Claude-style transcript root, wired into DEVKIT_TRANSCRIPT_PATHS.

    Also redirects $HOME to tmp_path so auto-discovery of ~/.claude/projects
    and ~/.ccs/... does not pick up the developer's real transcripts.
    """
    monkeypatch.setenv("HOME", str(tmp_path))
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
