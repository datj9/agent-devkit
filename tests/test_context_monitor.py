import json
import subprocess
import uuid
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK = REPO_ROOT / "harness" / "common" / "hooks" / "context-monitor.sh"


def _run_hook(tmp_path: Path, cache: dict | None, session_id: str) -> str:
    cache_file = tmp_path / "last-input.json"
    if cache is not None:
        cache_file.write_text(json.dumps(cache))
    result = subprocess.run(
        ["bash", str(HOOK)],
        input=json.dumps({"session_id": session_id, "hook_event_name": "PostToolUse"}),
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin", "DEVKIT_STATUSLINE_LAST_INPUT": str(cache_file)},
    )
    return result.stdout


@pytest.mark.unit
def test_context_monitor_ignores_another_sessions_statusline_cache(tmp_path: Path) -> None:
    other_session = {"session_id": "other-session", "context_window": {"used_percentage": 96}}
    assert _run_hook(tmp_path, other_session, f"fresh-{uuid.uuid4()}") == ""


@pytest.mark.unit
def test_context_monitor_reads_this_sessions_statusline_cache(tmp_path: Path) -> None:
    session_id = f"same-{uuid.uuid4()}"
    this_session = {"session_id": session_id, "context_window": {"used_percentage": 96}}
    assert "CRITICAL: Context window at 96%" in _run_hook(tmp_path, this_session, session_id)


@pytest.mark.unit
def test_context_monitor_hook_copies_stay_identical() -> None:
    hooks = REPO_ROOT / "harness" / "common" / "hooks"
    assert (hooks / "context-monitor").read_text() == (hooks / "context-monitor.sh").read_text()
