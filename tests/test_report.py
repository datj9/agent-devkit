"""Integration tests for `devkit-projects report`."""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

# Ensure conftest is importable as a plain module (tests/ may be a package).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import write_transcript, usage_entry  # noqa: E402


def run_report(*args, registry: Path, transcripts: Path, env_extra=None):
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "harness" / "common" / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    env["DEVKIT_TRANSCRIPT_PATHS"] = str(transcripts)
    # Point HOME at a non-existent directory so discover_search_roots() only
    # picks up DEVKIT_TRANSCRIPT_PATHS, not the developer's real transcripts.
    env["HOME"] = str(transcripts.parent / "fakehome")
    # Use a per-test cache file so tests don't poison each other.
    env["DEVKIT_REPORT_CACHE_PATH"] = str(transcripts.parent / "report-cache.json")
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
    script = repo_root / "harness" / "common" / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    subprocess.run([sys.executable, str(script), "register", "--parent", parent_path], env=env, check=True)

    # Pin `now` so the seeded 1h/24h-old entries always land in the 7d window —
    # otherwise the test rots: once real time is >7d past now_utc, both repos
    # bucket to 7d=0 and the sort falls back to alphabetical (mobile < web).
    rc, out, err = run_report(registry=registry, transcripts=transcripts,
                              env_extra={"DEVKIT_FAKE_NOW": now_utc.isoformat()})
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
    script = repo_root / "harness" / "common" / "bin" / "devkit-projects.py"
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
    script = repo_root / "harness" / "common" / "bin" / "devkit-projects.py"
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
    script = repo_root / "harness" / "common" / "bin" / "devkit-projects.py"
    env = dict(os.environ)
    env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    subprocess.run([sys.executable, str(script), "register", "--parent", parent_path], env=env, check=True)

    rc, out, err = run_report(registry=registry, transcripts=transcripts)
    assert rc == 0, err
    assert "web" in out
    assert "(other)" in out
