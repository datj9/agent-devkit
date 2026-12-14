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
