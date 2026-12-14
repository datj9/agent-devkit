#!/usr/bin/env python3
"""Read the devkit statusline quota cache and print a fixed decision block."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

DEFAULT_PAUSE = 85
DEFAULT_ARM = 70
STALE_AFTER_S = 300  # devkit-statusline.sh SHARED_RL_TTL
RESUME_DELAY_S = 60

Decision = Literal["OK", "ARM", "PAUSE", "UNKNOWN"]


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    five_hour: int | None
    resets_at: int | None
    resume_at: int | None
    cache_age_s: int | None
    stale: bool | None
    reason: str


def cache_path(env: Mapping[str, str]) -> Path:
    config_dir = env.get("CLAUDE_CONFIG_DIR", "")
    default_dir = env.get("HOME", "") + "/.claude"
    if config_dir in ("", default_dir, default_dir + "/"):
        suffix = ""
    else:
        suffix = "-" + Path(config_dir.rstrip("/")).name
    return Path(f"/tmp/devkit-rate-limits{suffix}.json")


def read_cache(path: Path) -> dict[str, object] | None:
    try:
        parsed: object = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    return {str(key): value for key, value in parsed.items()}


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def resume_epoch(resets_at: int) -> int:
    resume = resets_at + RESUME_DELAY_S
    if resume % 60 != 0:
        resume += 60 - resume % 60
    # One-shot crons on :00/:30 may fire up to 90 s early, before the reset.
    if time.localtime(resume).tm_min in (0, 30):
        resume += 60
    return resume


def _clock(epoch: int) -> str:
    return time.strftime("%H:%M", time.localtime(epoch))


def _stale_suffix(age: int | None, stale: bool) -> str:
    if not stale:
        return ""
    if age is None:
        return " (cache age unknown, a lower bound)"
    return f" (cache {age}s old, a lower bound)"


def _suffix(resets: int | None, age: int | None, stale: bool) -> str:
    return ("" if resets is not None else "; reset time unknown") + _stale_suffix(
        age, stale
    )


def decide(cache: dict[str, object] | None, now: int, pause: int, arm: int) -> Verdict:
    if cache is None:
        return Verdict(
            "UNKNOWN", None, None, None, None, None, "no readable quota cache"
        )

    pct = _number(cache.get("five_hour"))
    resets_raw = _number(cache.get("five_hour_resets_at"))
    resets = int(resets_raw) if resets_raw is not None else None
    timestamp = _number(cache.get("ts"))
    age = int(now - timestamp) if timestamp is not None else None
    stale = age is None or age > STALE_AFTER_S

    if resets is not None and resets <= now:
        reason = f"5-hour window reset at {_clock(resets)}"
        return Verdict("OK", 0, resets, None, age, stale, reason)
    if pct is None:
        if not stale:
            return Verdict(
                "UNKNOWN",
                None,
                resets,
                None,
                age,
                stale,
                "Claude Code reported no 5-hour usage",
            )
        return Verdict(
            "UNKNOWN",
            None,
            resets,
            None,
            age,
            stale,
            "cache is stale and has no 5-hour value",
        )

    used = math.floor(pct)
    resume_at = resume_epoch(resets) if resets is not None else None
    if pct >= pause:
        reason = f"5-hour usage {used}% >= pause {pause}%" + _suffix(resets, age, stale)
        return Verdict("PAUSE", used, resets, resume_at, age, stale, reason)
    if pct >= arm:
        reason = (
            f"5-hour usage {used}% >= arm {arm}%: keep one safety-net resume scheduled"
        )
        return Verdict(
            "ARM",
            used,
            resets,
            resume_at,
            age,
            stale,
            reason + _suffix(resets, age, stale),
        )
    reason = f"5-hour usage {used}% < arm {arm}%" + _stale_suffix(age, stale)
    return Verdict("OK", used, resets, None, age, stale, reason)


def _epoch_text(epoch: int | None) -> str:
    return "unknown" if epoch is None else f"{epoch} ({_clock(epoch)})"


def render(verdict: Verdict, path: Path) -> str:
    if verdict.decision in ("ARM", "PAUSE"):
        resume_text = _epoch_text(verdict.resume_at)
    else:
        resume_text = "n/a"
    if verdict.resume_at is None:
        cron = "n/a"
    else:
        moment = time.localtime(verdict.resume_at)
        cron = f"{moment.tm_min} {moment.tm_hour} {moment.tm_mday} {moment.tm_mon} *"
    stale_text = "n/a" if verdict.stale is None else ("yes" if verdict.stale else "no")
    lines = [
        f"DECISION: {verdict.decision}",
        f"FIVE_HOUR: {'unknown' if verdict.five_hour is None else verdict.five_hour}",
        f"RESETS_AT: {_epoch_text(verdict.resets_at)}",
        f"RESUME_AT: {resume_text}",
        f"CRON: {cron}",
        f"CACHE_AGE_S: {'n/a' if verdict.cache_age_s is None else verdict.cache_age_s}",
        f"STALE: {stale_text}",
        f"REASON: {verdict.reason}",
        f"CACHE: {path}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Decide whether to pause for the 5-hour usage limit."
    )
    parser.add_argument("--pause", type=int, default=DEFAULT_PAUSE)
    parser.add_argument("--arm", type=int, default=DEFAULT_ARM)
    parser.add_argument("--cache", type=Path, default=cache_path(os.environ))
    parser.add_argument("--now", type=int, default=int(time.time()))
    args = parser.parse_args(argv)
    if not 1 <= args.pause <= 100:
        parser.error("--pause must be between 1 and 100")
    if not 0 <= args.arm < args.pause:
        parser.error("--arm must be >= 0 and < --pause")
    verdict = decide(read_cache(args.cache), args.now, args.pause, args.arm)
    print(render(verdict, args.cache))
    return 0


if __name__ == "__main__":
    sys.exit(main())
