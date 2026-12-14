from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (
    REPO_ROOT
    / "harness"
    / "common"
    / "skills"
    / "quota-guard"
    / "scripts"
    / "quota_check.py"
)

_spec = importlib.util.spec_from_file_location("quota_check", SCRIPT)
assert _spec and _spec.loader
quota_check = importlib.util.module_from_spec(_spec)
sys.modules["quota_check"] = quota_check
_spec.loader.exec_module(quota_check)

NOW = 1791702725
RESETS = 1791704400
CACHE = {
    "ts": 1791702700,
    "five_hour": 87,
    "seven_day": 40,
    "seven_day_resets_at": 1792292400,
    "five_hour_resets_at": RESETS,
}


@pytest.fixture
def jakarta(monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Jakarta")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def epoch(hour: int, minute: int, second: int) -> int:
    return int(time.mktime((2026, 10, 11, hour, minute, second, 0, 0, -1)))


def decide(cache, now=NOW, pause=85, arm=70):
    return quota_check.decide(cache, now, pause, arm)


@pytest.mark.unit
def test_cache_path_default_config_dir_has_no_suffix():
    assert quota_check.cache_path({}) == Path("/tmp/devkit-rate-limits.json")


@pytest.mark.unit
def test_cache_path_home_claude_dir_has_no_suffix():
    env = {"HOME": "/Users/x", "CLAUDE_CONFIG_DIR": "/Users/x/.claude/"}
    assert quota_check.cache_path(env) == Path("/tmp/devkit-rate-limits.json")


@pytest.mark.unit
def test_cache_path_custom_config_dir_uses_basename_suffix():
    env = {"HOME": "/Users/x", "CLAUDE_CONFIG_DIR": "/Users/x/.ccs/instances/long/"}
    assert quota_check.cache_path(env) == Path("/tmp/devkit-rate-limits-long.json")


@pytest.mark.integration
def test_read_cache_missing_file_returns_none(tmp_path):
    assert quota_check.read_cache(tmp_path / "absent.json") is None


@pytest.mark.integration
@pytest.mark.parametrize("text", ["not json", "[1, 2]"])
def test_read_cache_non_object_returns_none(tmp_path, text):
    path = tmp_path / "cache.json"
    path.write_text(text)
    assert quota_check.read_cache(path) is None


@pytest.mark.integration
def test_read_cache_valid_object_returns_dict(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text(json.dumps(CACHE))
    assert quota_check.read_cache(path) == CACHE


@pytest.mark.unit
def test_decide_row1_no_cache_is_unknown():
    verdict = decide(None)
    assert verdict.decision == "UNKNOWN"
    assert verdict.five_hour is None
    assert verdict.resume_at is None
    assert verdict.stale is None
    assert verdict.cache_age_s is None
    assert verdict.reason == "no readable quota cache"


@pytest.mark.unit
def test_decide_row2_passed_reset_is_ok_at_zero(jakarta):
    verdict = decide(CACHE, now=1791704470)
    assert verdict.decision == "OK"
    assert verdict.five_hour == 0
    assert verdict.resume_at is None
    assert verdict.stale is True
    assert verdict.reason == "5-hour window reset at 14:40"


@pytest.mark.unit
def test_decide_row3_no_five_hour_and_fresh_is_unknown():
    verdict = decide({"ts": NOW, "five_hour": None, "five_hour_resets_at": None})
    assert verdict.decision == "UNKNOWN"
    assert verdict.five_hour is None
    assert verdict.reason == "Claude Code reported no 5-hour usage"


@pytest.mark.unit
def test_decide_row4_no_five_hour_and_stale_is_unknown():
    verdict = decide({"ts": NOW - 900, "five_hour": None})
    assert verdict.decision == "UNKNOWN"
    assert verdict.reason == "cache is stale and has no 5-hour value"


@pytest.mark.unit
def test_decide_row5_at_pause_threshold_is_pause(jakarta):
    verdict = decide(CACHE)
    assert verdict.decision == "PAUSE"
    assert verdict.five_hour == 87
    assert verdict.resume_at == 1791704460
    assert verdict.cache_age_s == 25
    assert verdict.stale is False
    assert verdict.reason == "5-hour usage 87% >= pause 85%"


@pytest.mark.unit
def test_decide_row6_between_arm_and_pause_is_arm(jakarta):
    verdict = decide({**CACHE, "five_hour": 75})
    assert verdict.decision == "ARM"
    assert verdict.resume_at == 1791704460
    assert (
        verdict.reason
        == "5-hour usage 75% >= arm 70%: keep one safety-net resume scheduled"
    )


@pytest.mark.unit
def test_decide_row7_below_arm_is_ok():
    verdict = decide({**CACHE, "five_hour": 40})
    assert verdict.decision == "OK"
    assert verdict.five_hour == 40
    assert verdict.resume_at is None
    assert verdict.reason == "5-hour usage 40% < arm 70%"


@pytest.mark.unit
def test_decide_boolean_five_hour_is_not_a_number():
    verdict = decide({"ts": NOW, "five_hour": True})
    assert verdict.decision == "UNKNOWN"
    assert verdict.reason == "Claude Code reported no 5-hour usage"


@pytest.mark.unit
def test_decide_float_at_pause_floors_to_85():
    verdict = decide({**CACHE, "five_hour": 85.4})
    assert verdict.decision == "PAUSE"
    assert verdict.five_hour == 85


@pytest.mark.unit
def test_decide_float_below_pause_is_arm_and_floors_to_84():
    verdict = decide({**CACHE, "five_hour": 84.9})
    assert verdict.decision == "ARM"
    assert verdict.five_hour == 84


@pytest.mark.unit
def test_decide_stale_pause_stays_pause_with_lower_bound_suffix():
    verdict = decide({**CACHE, "ts": NOW - 900})
    assert verdict.decision == "PAUSE"
    assert verdict.stale is True
    assert verdict.reason.endswith("(cache 900s old, a lower bound)")


@pytest.mark.unit
def test_decide_pause_without_resets_notes_unknown_reset_before_stale_suffix():
    verdict = decide({"ts": NOW - 900, "five_hour": 90})
    assert verdict.resume_at is None
    assert verdict.reason == (
        "5-hour usage 90% >= pause 85%; reset time unknown (cache 900s old, a lower bound)"
    )


@pytest.mark.unit
def test_decide_missing_ts_marks_age_unknown():
    verdict = decide({"five_hour": 40})
    assert verdict.stale is True
    assert verdict.cache_age_s is None
    assert verdict.reason.endswith(" (cache age unknown, a lower bound)")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("resets_at", "expected"),
    [
        (epoch(14, 40, 0), epoch(14, 41, 0)),
        (epoch(15, 28, 40), epoch(15, 31, 0)),
        (epoch(14, 58, 10), epoch(15, 1, 0)),
    ],
)
def test_resume_epoch_rounds_up_and_skips_half_hours(jakarta, resets_at, expected):
    assert quota_check.resume_epoch(resets_at) == expected


@pytest.mark.unit
@pytest.mark.parametrize("argv", [["--pause", "85", "--arm", "85"], ["--pause", "0"]])
def test_main_rejects_invalid_thresholds(argv):
    with pytest.raises(SystemExit) as raised:
        quota_check.main(argv)
    assert raised.value.code == 2


@pytest.mark.integration
def test_render_pause_example_matches_nine_lines(jakarta, tmp_path):
    path = tmp_path / "cache.json"
    expected = "\n".join(
        [
            "DECISION: PAUSE",
            "FIVE_HOUR: 87",
            "RESETS_AT: 1791704400 (14:40)",
            "RESUME_AT: 1791704460 (14:41)",
            "CRON: 41 14 11 10 *",
            "CACHE_AGE_S: 25",
            "STALE: no",
            "REASON: 5-hour usage 87% >= pause 85%",
            f"CACHE: {path}",
        ]
    )
    assert quota_check.render(decide(CACHE), path) == expected


@pytest.mark.integration
def test_render_after_reset_example_matches_nine_lines(jakarta, tmp_path):
    path = tmp_path / "cache.json"
    expected = "\n".join(
        [
            "DECISION: OK",
            "FIVE_HOUR: 0",
            "RESETS_AT: 1791704400 (14:40)",
            "RESUME_AT: n/a",
            "CRON: n/a",
            "CACHE_AGE_S: 1770",
            "STALE: yes",
            "REASON: 5-hour window reset at 14:40",
            f"CACHE: {path}",
        ]
    )
    assert quota_check.render(decide(CACHE, now=1791704470), path) == expected


@pytest.mark.integration
def test_main_prints_verdict_and_exits_zero(jakarta, tmp_path, capsys):
    path = tmp_path / "cache.json"
    path.write_text(json.dumps(CACHE))
    code = quota_check.main(["--cache", str(path), "--now", str(NOW)])
    assert code == 0
    assert capsys.readouterr().out.splitlines()[0] == "DECISION: PAUSE"
