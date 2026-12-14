"""Statusline pixel pets: themes are valid, render to four rows, react to what the statusline
knows (limits, pace, cache, context, idleness) with one note at a time, and onboard safely."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PETS_DIR = REPO_ROOT / "statusline" / "pets"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
NOTE = "←"

_spec = importlib.util.spec_from_file_location(
    "devkit_pet", REPO_ROOT / "harness" / "common" / "bin" / "devkit-pet.py"
)
assert _spec and _spec.loader
devkit_pet = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(devkit_pet)

PETS = devkit_pet.load_pets(PETS_DIR)
PET_FILES = sorted(path.name for path in PETS_DIR.glob("*.json"))


def _visible(text: str) -> str:
    return ANSI.sub("", text)


def _pet(name: str) -> dict:
    return next(pet for pet in PETS if pet["name"] == name)


@pytest.mark.unit
def test_twelve_pets_with_distinct_names_titles_and_order() -> None:
    assert len(PETS) == 12
    assert [pet["name"] for pet in PETS[:3]] == ["cat", "house", "blob"], (
        "existing pets keep their numbers"
    )
    assert len({pet["title"] for pet in PETS}) == 12
    assert [pet["order"] for pet in PETS] == list(range(1, 13))


@pytest.mark.unit
@pytest.mark.parametrize("pet", PETS, ids=lambda pet: pet["name"])
def test_pet_theme_is_well_formed(pet: dict) -> None:
    sprite, palette = pet["sprite"], pet["palette"]
    width = len(sprite[0])
    assert (
        len(sprite) == 8
        and 10 <= width <= 14
        and {len(row) for row in sprite} == {width}
    ), "8 rows, 10-14 columns"
    assert set("".join(sprite)) - {"."} <= set(palette), (
        "every pixel letter needs a palette colour"
    )
    assert all(re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in palette.values())
    assert sprite[0] == "." * width, "the top row stays empty so the pet can bob"
    assert pet["lid"] in palette
    for column, row in pet["eyes"]:
        assert sprite[row][column] in palette, "eyes sit on a drawn pixel"
    sweat_column, sweat_row = pet["sweat"]
    assert sprite[sweat_row][sweat_column] == ".", "the sweat drop needs empty space"
    assert isinstance(pet.get("bob", True), bool)
    for key, colors in pet.get("state_colors", {}).items():
        assert key in palette and set(colors) <= set(devkit_pet.MOODS) | set(
            devkit_pet.ACTIVITIES
        )
        assert all(re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in colors.values())
    for activity, frames in pet.get("activity_frames", {}).items():
        assert activity in devkit_pet.ACTIVITIES and frames
        for column, row, key in (pixel for frame in frames for pixel in frame):
            assert (
                0 <= row < 8 and 0 <= column < width and (key is None or key in palette)
            )


@pytest.mark.unit
@pytest.mark.parametrize("pet", PETS, ids=lambda pet: pet["name"])
def test_rows_are_four_and_never_start_or_end_with_whitespace(pet: dict) -> None:
    # Claude Code trims statusline rows; a trimmed edge shears the sprite apart.
    width = len(pet["sprite"][0])
    for mood in devkit_pet.MOODS:
        for frame in range(4):
            rows = devkit_pet.render_rows(pet, mood, frame)
            assert len(rows) == 4
            for row in rows:
                visible = _visible(row)
                assert visible == visible.strip() and len(visible) == width, (
                    pet["name"],
                    mood,
                    frame,
                    visible,
                )


@pytest.mark.unit
def test_moods_and_frames_change_the_picture() -> None:
    cat = _pet("cat")
    rest = devkit_pet.pixel_grid(cat, "happy", 0)
    assert devkit_pet.pixel_grid(cat, "happy", 1) == rest[1:] + [[None] * 10], (
        "frame 1 bobs up one pixel"
    )
    blink = devkit_pet.pixel_grid(cat, "happy", 3)
    assert blink[0] == rest[0] and blink != rest, "frame 3 blinks without bobbing"
    assert (
        devkit_pet.pixel_grid(cat, "tired", 0)
        == devkit_pet.pixel_grid(cat, "sleepy", 0)
        == blink
    )
    sweat_column, sweat_row = cat["sweat"]
    assert (
        devkit_pet.pixel_grid(cat, "stressed", 0)[sweat_row][sweat_column]
        == devkit_pet.SWEAT_COLOR
    )
    assert devkit_pet.pixel_grid(cat, "stressed", 1)[sweat_row][sweat_column] is None


@pytest.mark.unit
def test_state_colours_follow_the_mood() -> None:
    monkey = _pet("monkey")
    screen_row = next(index for index, row in enumerate(monkey["sprite"]) if "S" in row)
    screen = monkey["sprite"][screen_row].index("S")
    for mood, color in monkey["state_colors"]["S"].items():
        assert devkit_pet.pixel_grid(monkey, mood, 0)[screen_row][screen] == color


@pytest.mark.unit
def test_bobo_types_on_a_blue_screen_while_claude_works() -> None:
    monkey = _pet("monkey")
    resting = devkit_pet.pixel_grid(monkey, "happy", 0, "working")
    typing = devkit_pet.pixel_grid(monkey, "happy", 1, "working")
    assert resting != typing, "the hand moves between frames"
    assert resting[4][4] is None and typing[4][4] is not None and typing[5][4] is None
    assert monkey["state_colors"]["S"]["working"] in [
        cell for row in resting for cell in row
    ]
    assert devkit_pet.pixel_grid(
        monkey, "stressed", 0, "working"
    ) == devkit_pet.pixel_grid(monkey, "stressed", 0), (
        "a worried pet shows its worry, not the activity"
    )


@pytest.mark.unit
def test_a_scene_pet_never_bobs_its_furniture() -> None:
    monkey = _pet("monkey")
    assert monkey["bob"] is False
    assert devkit_pet.pixel_grid(monkey, "happy", 1) == devkit_pet.pixel_grid(
        monkey, "happy", 0
    )


@pytest.mark.unit
def test_pets_without_activity_frames_hold_still_while_claude_works() -> None:
    cat = _pet("cat")
    still = devkit_pet.pixel_grid(cat, "happy", 0)
    assert all(
        devkit_pet.pixel_grid(cat, "happy", frame, "working") == still
        for frame in range(4)
    )


@pytest.mark.unit
@pytest.mark.parametrize("name", [pet["name"] for pet in PETS])
def test_every_pet_shows_a_failed_tool_with_red_eyes(name: str) -> None:
    pet = _pet(name)
    for frame in (0, 1):
        grid = devkit_pet.pixel_grid(pet, "happy", frame, "alert")
        assert all(
            grid[row][column] == devkit_pet.ALERT_EYES for column, row in pet["eyes"]
        )
    sweat_column, sweat_row = pet["sweat"]
    assert (
        devkit_pet.pixel_grid(pet, "happy", 0, "alert")[sweat_row][sweat_column]
        == devkit_pet.SWEAT_COLOR
    )


@pytest.mark.unit
def test_bobo_raises_his_hand_to_wave_and_a_plain_pet_hops() -> None:
    monkey = _pet("monkey")
    waving = devkit_pet.pixel_grid(monkey, "happy", 0, "waving")
    assert waving[3][4] is not None and waving[5][4] is None, (
        "the arm is up, not on the keyboard"
    )
    assert devkit_pet.pixel_grid(monkey, "happy", 1, "waving") != waving
    cat = _pet("cat")
    assert devkit_pet.pixel_grid(cat, "happy", 1, "waving") != devkit_pet.pixel_grid(
        cat, "happy", 0, "waving"
    )


@pytest.mark.unit
def test_bobo_reads_on_a_still_screen_of_its_own_colour() -> None:
    monkey = _pet("monkey")
    reading = [
        devkit_pet.pixel_grid(monkey, "happy", frame, "reading") for frame in (0, 1)
    ]
    assert reading[0] == reading[1], "reading holds still; only typing moves the hand"
    assert (
        reading[0][3][1]
        == monkey["state_colors"]["S"]["reading"]
        != monkey["state_colors"]["S"]["working"]
    )


@pytest.mark.unit
def test_rows_are_truecolor() -> None:
    rows = "".join(devkit_pet.render_rows(_pet("blob")))
    assert "38;2;" in rows and "38;5;" not in rows


@pytest.mark.unit
@pytest.mark.parametrize(
    "answers,ask_first,expected",
    [
        (["2"], False, "house"),
        (["0"], False, "none"),
        (["y", "1"], True, "cat"),
        (["12"], False, "monkey"),
        (["n"], True, "none"),
        ([""], True, "none"),
    ],
)
def test_pick_saves_the_choice_and_keeps_the_rest_of_the_plan(
    tmp_path: Path, answers: list[str], ask_first: bool, expected: str
) -> None:
    plan = tmp_path / "devkit-plan.json"
    plan.write_text(json.dumps({"session_tokens": 1, "statusline_pet": ""}))
    assert devkit_pet.pick(plan, PETS, answers=answers, ask_first=ask_first) == expected
    saved = json.loads(plan.read_text())
    assert saved == {"session_tokens": 1, "statusline_pet": expected}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("motion_answer", "motion"), [("", "subtle"), ("1", "subtle"), ("2", "lively")]
)
def test_pick_shows_the_reactions_and_saves_the_motion(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], motion_answer: str, motion: str
) -> None:
    plan = tmp_path / "devkit-plan.json"
    plan.write_text("{}")
    devkit_pet.pick(plan, PETS, answers=["12", motion_answer], ask_animation=True)
    assert json.loads(plan.read_text()) == {
        "statusline_pet": "monkey",
        "statusline_pet_motion": motion,
    }
    assert "red eyes" in capsys.readouterr().out, (
        "the hook reactions are listed before the choice"
    )


@pytest.mark.unit
def test_pick_adds_the_typing_mod_to_the_user_settings_once(tmp_path: Path) -> None:
    plan, settings, mod = (
        tmp_path / "devkit-plan.json",
        tmp_path / "settings.json",
        tmp_path / "pet-typing-mod",
    )
    settings.write_text(
        json.dumps(
            {
                "model": "opus",
                "env": {"CLAUDE_CODE_PLUGIN_DIRS": "/other/mod", "KEEP": "1"},
            }
        )
    )
    for _ in range(2):
        devkit_pet.pick(
            plan,
            PETS,
            answers=["12", "", "y"],
            ask_animation=True,
            typing_mod=mod,
            settings_path=settings,
        )
    saved = json.loads(settings.read_text())
    assert saved["model"] == "opus" and saved["env"]["KEEP"] == "1"
    assert saved["env"]["CLAUDE_CODE_PLUGIN_DIRS"] == f"/other/mod{os.pathsep}{mod}"


@pytest.mark.unit
@pytest.mark.parametrize("settings_text", [None, "{ not json"])
def test_declining_the_typing_mod_or_unreadable_settings_leave_them_alone(
    tmp_path: Path, settings_text: str | None
) -> None:
    plan, settings, mod = (
        tmp_path / "devkit-plan.json",
        tmp_path / "settings.json",
        tmp_path / "pet-typing-mod",
    )
    if settings_text is None:
        devkit_pet.pick(
            plan,
            PETS,
            answers=["12", "", "n"],
            ask_animation=True,
            typing_mod=mod,
            settings_path=settings,
        )
        assert not settings.exists()
    else:
        settings.write_text(settings_text)
        devkit_pet.pick(
            plan,
            PETS,
            answers=["12", "", "y"],
            ask_animation=True,
            typing_mod=mod,
            settings_path=settings,
        )
        assert settings.read_text() == settings_text


@pytest.mark.unit
def test_no_pet_skips_the_animation_questions(tmp_path: Path) -> None:
    plan = tmp_path / "devkit-plan.json"
    devkit_pet.pick(
        plan, PETS, answers=["0"], ask_animation=True, typing_mod=tmp_path / "mod"
    )
    assert json.loads(plan.read_text()) == {"statusline_pet": "none"}


@pytest.mark.unit
def test_pick_rejects_an_out_of_range_answer(tmp_path: Path) -> None:
    plan = tmp_path / "devkit-plan.json"
    plan.write_text("{}")
    with pytest.raises(SystemExit):
        devkit_pet.pick(plan, PETS, answers=["13"])
    assert json.loads(plan.read_text()) == {}


def _pet_layout(root: Path, broken: dict[str, str]) -> Path:
    """A copy of devkit-pet.py with the cat and blob themes plus the given broken files, laid out as installed."""
    (root / "bin").mkdir(parents=True)
    pets = root / "statusline" / "pets"
    pets.mkdir(parents=True)
    shutil.copy(
        REPO_ROOT / "harness" / "common" / "bin" / "devkit-pet.py",
        root / "bin" / "devkit-pet.py",
    )
    for name in ("cat", "blob"):
        shutil.copy(PETS_DIR / f"{name}.json", pets / f"{name}.json")
    for name, text in broken.items():
        (pets / f"{name}.json").write_text(text)
    return root / "bin" / "devkit-pet.py"


def _run_pet(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


MALFORMED_PETS = {
    "bad-json": "{ not json",
    "no-sprite": json.dumps({"name": "no-sprite", "title": "T", "tagline": "t"}),
    "wrong-type": json.dumps(
        {
            **json.loads((PETS_DIR / "cat.json").read_text()),
            "name": "wrong-type",
            "eyes": "x",
        }
    ),
    "unknown-colour": json.dumps(
        {
            **json.loads((PETS_DIR / "cat.json").read_text()),
            "name": "unknown-colour",
            "lid": "?",
        }
    ),
    "eye-off-sprite": json.dumps(
        {
            **json.loads((PETS_DIR / "cat.json").read_text()),
            "name": "eye-off-sprite",
            "eyes": [[99, 0]],
        }
    ),
}


@pytest.mark.unit
def test_load_pets_skips_a_malformed_file_with_a_warning_and_keeps_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = _pet_layout(tmp_path, MALFORMED_PETS)
    loaded = devkit_pet.load_pets(script.parent.parent / "statusline" / "pets")
    assert [pet["name"] for pet in loaded] == ["cat", "blob"]
    warnings = capsys.readouterr().err
    assert all(f"{name}.json" in warnings for name in MALFORMED_PETS), (
        "each skipped file is named"
    )


@pytest.mark.unit
@pytest.mark.parametrize("broken", sorted(MALFORMED_PETS))
def test_rows_for_a_good_pet_works_while_another_pet_file_is_malformed(
    tmp_path: Path, broken: str
) -> None:
    script = _pet_layout(tmp_path, {broken: MALFORMED_PETS[broken]})
    result = _run_pet(
        script, "rows", "--pet", "cat", "--mood", "stressed", "--frame", "2"
    )
    assert result.returncode == 0 and len(result.stdout.splitlines()) == 5
    assert result.stderr == "", (
        "rows never reads the other files, so it has nothing to warn about"
    )


@pytest.mark.unit
@pytest.mark.parametrize("broken", sorted(MALFORMED_PETS))
def test_rows_for_a_malformed_pet_returns_1_silently_so_the_statusline_falls_back(
    tmp_path: Path, broken: str
) -> None:
    # The statusline sends rows' stderr to /dev/null: the skip warning is only ever seen from list/preview/pick.
    script = _pet_layout(tmp_path, {broken: MALFORMED_PETS[broken]})
    result = _run_pet(script, "rows", "--pet", broken)
    assert result.returncode == 1 and result.stdout == ""


@pytest.mark.unit
@pytest.mark.parametrize("name", ["dragon", "../escape", "Cat", "", "cat.json"])
def test_rows_for_an_unknown_or_unsafe_pet_name_returns_1(
    tmp_path: Path, name: str
) -> None:
    result = _run_pet(_pet_layout(tmp_path, {}), "rows", "--pet", name)
    assert result.returncode == 1 and result.stdout == ""


@pytest.mark.unit
def test_list_warns_about_a_malformed_pet_on_stderr_and_still_lists_the_rest(
    tmp_path: Path,
) -> None:
    result = _run_pet(_pet_layout(tmp_path, {"bad-json": "{ not json"}), "list")
    assert result.returncode == 0 and [
        line.split("\t")[0] for line in result.stdout.splitlines()
    ] == ["cat", "blob"]
    assert "bad-json.json" in result.stderr


def _install(project: Path) -> subprocess.CompletedProcess[str]:
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(project)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    project = tmp_path_factory.mktemp("installed") / "project"
    result = _install(project)
    assert result.returncode == 0, result.stderr
    return project


def _statusline(
    project: Path,
    pet: str,
    *,
    context_pct: float = 10.0,
    five_hour: dict | None = None,
    seven_day: dict | None = None,
    prompt_cache: dict | None = None,
    idle_seconds: int = 0,
    state_dir: Path | None = None,
    motion: str = "subtle",
    session_id: str = "",
    with_transcript: bool = True,
) -> list[str]:
    plan = project / ".claude" / "devkit-plan.json"
    plan.write_text(
        json.dumps(
            {
                **json.loads(plan.read_text()),
                "statusline_pet": pet,
                "statusline_pet_motion": motion,
            }
        )
    )
    # Context comes from the session transcript (the script ignores stdin's rounded percentage).
    session_id = session_id or f"pet-test-{uuid.uuid4().hex}"
    transcript = project / ".claude" / "projects" / "pet" / f"{session_id}.jsonl"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    usage = {
        "input_tokens": int(2000 * context_pct),
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
        "output_tokens": 1,
    }
    entry = {
        "type": "assistant",
        "timestamp": "2026-10-06T09:00:00.000Z",
        "message": {"usage": usage},
    }
    transcript.write_text(json.dumps(entry) + "\n")
    if idle_seconds:
        past = time.time() - idle_seconds
        os.utime(transcript, (past, past))
    stdin = {
        "session_id": session_id,
        "cwd": str(project),
        "transcript_path": str(transcript),
        "workspace": {"current_dir": str(project), "project_dir": str(project)},
        "model": {"id": "claude-test", "display_name": "Test"},
        "context_window": {"context_window_size": 200000},
        "rate_limits": {
            "five_hour": five_hour or {"used_percentage": 5.0},
            "seven_day": seven_day or {"used_percentage": 5.0},
        },
    }
    if prompt_cache is not None:
        stdin["prompt_cache"] = prompt_cache
    if not with_transcript:
        del stdin["transcript_path"]
    state_dir = state_dir or project.parent / f"state-{uuid.uuid4().hex}"
    state_dir.mkdir(exist_ok=True)
    env = {
        "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin",
        "HOME": str(project),
        "CLAUDE_PROJECT_DIR": str(project),
        "DEVKIT_STATUSLINE_ANIMATE": "0",
        # Own rate-limit cache and pet state, so parallel tests never read each other's numbers.
        "CLAUDE_CONFIG_DIR": str(state_dir),
        "DEVKIT_PET_STATE_DIR": str(state_dir),
    }
    result = subprocess.run(
        [str(project / ".claude" / "bin" / "devkit-statusline.sh")],
        input=json.dumps(stdin),
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    return [_visible(line) for line in result.stdout.splitlines()]


def _notes(lines: list[str]) -> list[str]:
    return [line for line in lines if NOTE in line]


@pytest.mark.integration
def test_non_interactive_install_ships_pets_and_does_not_prompt(tmp_path: Path) -> None:
    project = tmp_path / "project"
    result = _install(project)
    assert result.returncode == 0, result.stderr
    assert (
        sorted(
            path.name
            for path in (project / ".claude" / "statusline" / "pets").glob("*.json")
        )
        == PET_FILES
    )
    assert (project / ".claude" / "bin" / "devkit-statusline-pet.sh").is_file()
    assert "devkit-pet.py pick" in result.stdout, (
        "non-interactive installs point at the picker instead of asking"
    )
    plan = json.loads((project / ".claude" / "devkit-plan.json").read_text())
    assert plan["statusline_pet"] == "" and plan["statusline_pet_motion"] == "subtle"


@pytest.mark.integration
def test_reinstall_keeps_the_chosen_pet(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _install(project)
    plan = project / ".claude" / "devkit-plan.json"
    plan.write_text(
        json.dumps({**json.loads(plan.read_text()), "statusline_pet": "blob"})
    )
    rerun = subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(project)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert rerun.returncode == 0, rerun.stderr
    assert json.loads(plan.read_text())["statusline_pet"] == "blob"
    assert "devkit-pet.py pick" not in rerun.stdout, (
        "an engineer who already chose is not asked again"
    )


@pytest.mark.integration
@pytest.mark.parametrize("pet_only", [False, True], ids=["full-install", "pet-only"])
def test_updating_an_old_layout_drops_the_legacy_pets_dir(
    tmp_path: Path, pet_only: bool
) -> None:
    project = tmp_path / "project"
    _install(project)
    claude_dir = project / ".claude"
    legacy = claude_dir / "pets"
    (claude_dir / "statusline" / "pets").rename(legacy)
    rerun = (
        _pet_only(str(project))
        if pet_only
        else subprocess.run(
            ["bash", str(REPO_ROOT / "install.sh"), "typescript", str(project)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
    )
    assert rerun.returncode == 0, rerun.stdout + rerun.stderr
    assert not legacy.exists()
    assert (
        sorted(
            path.name for path in (claude_dir / "statusline" / "pets").glob("*.json")
        )
        == PET_FILES
    )
    assert len(_statusline(project, "monkey")) == 4


@pytest.mark.integration
def test_statusline_shows_the_pet_beside_aligned_meters_and_falls_back_without_one(
    installed: Path,
) -> None:
    lines = _statusline(installed, "cat")
    assert len(lines) == 4
    assert "Miu ♪" in lines[0] and "project" in lines[0]
    assert [line[12:16] for line in lines[1:]] == ["ctx ", "sess", "week"], (
        "one meter per row, fixed-width labels"
    )
    assert len({line.index("%") for line in lines[1:]}) == 1, (
        "percentages are right-aligned"
    )
    assert not _notes(lines), "nothing to act on, nothing to say"
    plain = _statusline(installed, "")
    assert max(len(line) for line in lines) < len(plain[0]), "stacking keeps rows short"

    for no_pet in ("", "none", "dragon", "../escape"):
        fallback = _statusline(installed, no_pet)
        assert len(fallback) == 1 and "ctx" in fallback[0], (
            f"pet {no_pet!r} must leave the plain statusline"
        )


@pytest.mark.integration
def test_a_wide_pet_keeps_its_meters_aligned(installed: Path) -> None:
    lines = _statusline(installed, "monkey")
    assert "Bobo" in lines[0]
    assert [line[16:20] for line in lines[1:]] == ["ctx ", "sess", "week"]


@pytest.mark.integration
def test_tired_pet_suggests_compact_when_context_is_high(installed: Path) -> None:
    lines = _statusline(installed, "house", context_pct=82.0)
    assert _notes(lines) == [lines[1]] and "/compact" in lines[1], (
        "the note sits on the meter that caused it"
    )


@pytest.mark.integration
def test_near_both_limits_shows_only_the_most_urgent_note(installed: Path) -> None:
    lines = _statusline(
        installed,
        "blob",
        five_hour={"used_percentage": 95.0},
        seven_day={"used_percentage": 95.0},
    )
    assert "💦" in lines[0]
    assert _notes(lines) == [lines[2]] and "5-hour limit" in lines[2]


@pytest.mark.integration
def test_a_full_window_that_resets_soon_is_not_an_alarm(installed: Path) -> None:
    five_hour = {"used_percentage": 93.0, "resets_at": int(time.time()) + 300}
    lines = _statusline(installed, "blob", five_hour=five_hour)
    assert "♪" in lines[0] and not _notes(lines)


@pytest.mark.integration
def test_burn_rate_forecast_warns_before_the_window_runs_out(
    installed: Path, tmp_path: Path
) -> None:
    state = tmp_path / "state"
    state.mkdir()
    now = int(time.time())
    # 40% twenty minutes ago, 61% now: the rest goes in ~20 minutes, long before a reset 2h away.
    account = f"-{state.name}"
    (state / f"devkit-rate-history{account}.txt").write_text(
        f"{now - 1200} 400\n{now - 600} 500\n"
    )
    lines = _statusline(
        installed,
        "blob",
        five_hour={"used_percentage": 61.0, "resets_at": now + 7200},
        state_dir=state,
    )
    assert _notes(lines) == [lines[2]] and "runs out" in lines[2] and "💦" in lines[0]


@pytest.mark.integration
def test_week_pace_compares_usage_with_time_gone(installed: Path) -> None:
    now = int(time.time())
    # 52% of the week gone (3.36 days left) but 72% used.
    seven_day = {"used_percentage": 72.0, "resets_at": now + int(604800 * 0.48)}
    lines = _statusline(installed, "cat", seven_day=seven_day)
    assert "+20% ahead of pace" in lines[3]
    assert _notes(lines) == [lines[3]] and "days left at this pace" in lines[3]
    calm = _statusline(
        installed,
        "cat",
        seven_day={"used_percentage": 30.0, "resets_at": now + int(604800 * 0.48)},
    )
    assert "on pace" in calm[3] and not _notes(calm)


@pytest.mark.integration
def test_prompt_cache_hit_ratio_and_cooling_warning(installed: Path) -> None:
    now = int(time.time())
    warm = {
        "hit_ratio": 0.9916,
        "warm": True,
        "expires_at": now + 3000,
        "recache_tokens_if_cold": 345679,
    }
    lines = _statusline(installed, "cat", prompt_cache=warm)
    assert "◎ cache 99%" in lines[1] and "⏱" not in lines[1] and not _notes(lines), (
        "no countdown while it is far off"
    )

    cooling = {**warm, "expires_at": now + 230}
    lines = _statusline(installed, "cat", prompt_cache=cooling)
    assert (
        "⏳" in lines[0]
        and _notes(lines) == [lines[1]]
        and "◎ cache 99% ⏱ 4m" in lines[1]
    )
    assert "cache cools in 4m · next turn rewrites 345k tokens" in lines[1]

    cold = _statusline(
        installed, "cat", prompt_cache={**warm, "warm": False, "hit_ratio": 0.6}
    )
    assert "◎ cache 60% ❄ cold" in cold[1]


@pytest.mark.integration
def test_a_recent_cache_miss_names_its_cause(installed: Path) -> None:
    now = int(time.time())
    missed = {
        "hit_ratio": 0.68,
        "warm": True,
        "expires_at": now + 3000,
        "last_miss_at": now - 30,
        "last_miss_cause": "model_changed",
    }
    lines = _statusline(installed, "cat", prompt_cache=missed)
    assert _notes(lines) == [lines[1]] and "cache miss: model_changed" in lines[1]


@pytest.mark.integration
def test_an_idle_session_puts_the_pet_to_sleep(installed: Path) -> None:
    assert "💤" in _statusline(installed, "cat", idle_seconds=120)[0]
    assert "♪" in _statusline(installed, "cat", idle_seconds=0)[0]


@pytest.mark.integration
def test_a_fresh_transcript_means_claude_is_working(installed: Path) -> None:
    cache_dir = installed / ".claude" / ".devkit" / "pet-cache"
    _statusline(installed, "monkey", idle_seconds=0)
    assert list(cache_dir.glob("monkey-happy-working-*.txt")), (
        "Bobo switches to his working picture"
    )
    _statusline(installed, "monkey", idle_seconds=30)
    assert list(cache_dir.glob("monkey-happy-0.txt")), (
        "between 15s and 60s idle he just sits"
    )


def _pet_hook(
    project: Path, event: str, payload: dict, state_dir: Path
) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin",
        "CLAUDE_PROJECT_DIR": str(project),
        "DEVKIT_PET_STATE_DIR": str(state_dir),
    }
    return subprocess.run(
        [str(project / ".claude" / "hooks" / "pet-event.sh"), event],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _event(state_dir: Path, session: str, line: str, age_seconds: int = 0) -> None:
    state_dir.mkdir(exist_ok=True)
    (state_dir / f"devkit-pet-event-{session}.txt").write_text(
        f"{line} {int(time.time()) - age_seconds}\n"
    )


@pytest.mark.integration
def test_the_pet_hook_records_the_event_silently(
    installed: Path, tmp_path: Path
) -> None:
    _statusline(installed, "monkey")
    session = f"hook-{uuid.uuid4().hex}"
    result = _pet_hook(
        installed, "tool", {"session_id": session, "tool_name": "Bash"}, tmp_path
    )
    assert result.returncode == 0 and result.stdout == "" and result.stderr == "", (
        "a hook that prints costs tokens"
    )
    event, tool, epoch = (
        (tmp_path / f"devkit-pet-event-{session}.txt").read_text().split()
    )
    assert (event, tool) == ("tool", "Bash") and abs(int(epoch) - time.time()) < 5

    _pet_hook(
        installed,
        "error",
        {"session_id": session, "tool_name": "Bash", "is_interrupt": True},
        tmp_path,
    )
    assert (
        (tmp_path / f"devkit-pet-event-{session}.txt").read_text().startswith("tool ")
    ), "Esc is not a failure"

    _pet_hook(
        installed,
        "subagent-start",
        {"session_id": session, "agent_id": "agent-1"},
        tmp_path,
    )
    assert (tmp_path / f"devkit-pet-agents-{session}" / "agent-1").is_file()
    _pet_hook(
        installed,
        "subagent-stop",
        {"session_id": session, "agent_id": "agent-1"},
        tmp_path,
    )
    assert not (tmp_path / f"devkit-pet-agents-{session}" / "agent-1").exists()


@pytest.mark.integration
@pytest.mark.parametrize("pet", ["", "none"])
def test_the_pet_hook_does_nothing_without_a_pet(
    installed: Path, tmp_path: Path, pet: str
) -> None:
    _statusline(installed, pet)
    result = _pet_hook(
        installed, "tool", {"session_id": "no-pet", "tool_name": "Bash"}, tmp_path
    )
    assert result.returncode == 0 and not list(tmp_path.iterdir())


@pytest.mark.integration
@pytest.mark.parametrize(
    ("line", "face"),
    [
        ("tool Read", "📖 Read"),
        ("tool Bash", "⌨ Bash"),
        ("prompt -", "!"),
        ("done -", "🎉"),
    ],
)
def test_the_header_shows_what_claude_is_doing(
    installed: Path, tmp_path: Path, line: str, face: str
) -> None:
    session = f"face-{uuid.uuid4().hex}"
    _event(tmp_path, session, line)
    assert (
        f"Bobo {face}"
        in _statusline(installed, "monkey", state_dir=tmp_path, session_id=session)[0]
    )


@pytest.mark.integration
def test_a_failed_tool_shows_briefly_with_a_note(
    installed: Path, tmp_path: Path
) -> None:
    session = f"error-{uuid.uuid4().hex}"
    _event(tmp_path, session, "error Bash")
    lines = _statusline(installed, "monkey", state_dir=tmp_path, session_id=session)
    assert (
        "Bobo ✗" in lines[0]
        and _notes(lines) == [lines[1]]
        and "Bash failed" in lines[1]
    )
    _event(tmp_path, session, "error Bash", age_seconds=10)
    assert not _notes(
        _statusline(installed, "monkey", state_dir=tmp_path, session_id=session)
    )


@pytest.mark.integration
def test_without_a_transcript_a_permission_prompt_holds_until_the_tool_timeout(
    installed: Path, tmp_path: Path
) -> None:
    session = f"no-transcript-{uuid.uuid4().hex}"
    _event(tmp_path, session, "waiting -", age_seconds=90)
    lines = _statusline(
        installed,
        "monkey",
        state_dir=tmp_path,
        session_id=session,
        with_transcript=False,
    )
    assert "Bobo ✋" in lines[0] and "waiting for you" in lines[1]
    _event(tmp_path, session, "waiting -", age_seconds=700)
    stale = _statusline(
        installed,
        "monkey",
        state_dir=tmp_path,
        session_id=session,
        with_transcript=False,
    )
    assert "waiting for you" not in "\n".join(stale)


@pytest.mark.integration
def test_without_a_transcript_the_pet_neither_sleeps_nor_works(
    installed: Path, tmp_path: Path
) -> None:
    lines = _statusline(installed, "monkey", state_dir=tmp_path, with_transcript=False)
    assert "💤" not in lines[0] and "Bobo ♪" in lines[0]


@pytest.mark.integration
def test_a_permission_prompt_keeps_the_pet_awake_until_the_transcript_moves_on(
    installed: Path, tmp_path: Path
) -> None:
    session = f"wait-{uuid.uuid4().hex}"
    _event(tmp_path, session, "waiting -", age_seconds=90)
    lines = _statusline(
        installed, "monkey", idle_seconds=120, state_dir=tmp_path, session_id=session
    )
    assert "Bobo ✋" in lines[0] and "waiting for you" in lines[1]
    answered = _statusline(
        installed, "monkey", idle_seconds=30, state_dir=tmp_path, session_id=session
    )
    assert "✋" not in answered[0] and not _notes(answered)


@pytest.mark.integration
def test_bobo_types_while_you_type_even_when_claude_is_idle(
    installed: Path, tmp_path: Path
) -> None:
    session = f"typing-{uuid.uuid4().hex}"
    tmp_path.joinpath(f"devkit-pet-typing-{session}.txt").write_text(
        str(int(time.time()))
    )
    assert (
        "Bobo ✎"
        in _statusline(
            installed,
            "monkey",
            idle_seconds=120,
            state_dir=tmp_path,
            session_id=session,
        )[0]
    )
    stale = time.time() - 10
    os.utime(tmp_path / f"devkit-pet-typing-{session}.txt", (stale, stale))
    assert (
        "💤"
        in _statusline(
            installed,
            "monkey",
            idle_seconds=120,
            state_dir=tmp_path,
            session_id=session,
        )[0]
    )


@pytest.mark.integration
def test_running_subagents_are_counted_in_the_header(
    installed: Path, tmp_path: Path
) -> None:
    session = f"agents-{uuid.uuid4().hex}"
    agents = tmp_path / f"devkit-pet-agents-{session}"
    agents.mkdir()
    for agent in ("planner", "coder"):
        (agents / agent).touch()
    _event(tmp_path, session, "tool Edit")
    assert (
        "Bobo ⌨ Edit ⚙ 2"
        in _statusline(installed, "monkey", state_dir=tmp_path, session_id=session)[0]
    )


@pytest.mark.integration
def test_other_targets_never_get_the_pet_hook(tmp_path: Path) -> None:
    project = tmp_path / "codex-project"
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = subprocess.run(
        [
            "bash",
            str(REPO_ROOT / "install.sh"),
            "typescript",
            str(project),
            "--target",
            "codex",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    hooks = (project / ".codex" / "hooks.json").read_text()
    assert "pet-event" not in hooks and "PreToolUse" in hooks


@pytest.mark.integration
def test_the_pet_escalates_at_once_but_relaxes_only_after_a_hold(
    installed: Path, tmp_path: Path
) -> None:
    state = tmp_path / "state"
    state.mkdir()
    session = f"hold-{uuid.uuid4().hex}"

    def show(five_hour_pct: float) -> str:
        return _statusline(
            installed,
            "cat",
            five_hour={"used_percentage": five_hour_pct},
            state_dir=state,
            session_id=session,
        )[0]

    assert "♪" in show(5.0)
    assert "💦" in show(95.0), "escalation is immediate"
    assert "💦" in show(5.0), "a calmer reading must last before the pet relaxes"
    mood_file = state / f"devkit-pet-mood-{session}.txt"
    shown, pending, since = mood_file.read_text().split()
    assert (shown, pending) == ("stressed", "happy")
    mood_file.write_text(f"{shown} {pending} {int(since) - 31}\n")
    assert "♪" in show(5.0), "after the hold the pet relaxes"


@pytest.mark.integration
def test_pet_rows_come_from_the_cache_without_python(
    installed: Path, tmp_path: Path
) -> None:
    project = tmp_path / "copy"
    shutil.copytree(installed, project)
    first = _statusline(project, "duck")
    (project / ".claude" / "bin" / "devkit-pet.py").unlink()
    again = _statusline(project, "duck")
    assert len(again) == 4 and again[0].startswith(first[0][:10]), (
        "a cached pet renders without devkit-pet.py"
    )


def _pet_only(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPO_ROOT / "install.sh"), "--pet-only", *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )


def _snapshot(claude_dir: Path) -> dict[str, bytes]:
    skip = (
        "statusline/",
        "bin/devkit-pet.py",
        "bin/devkit-statusline.sh",
        "bin/devkit-statusline-pet.sh",
        "hooks/pet-event.sh",
        "settings.json",
        ".devkit/",
    )
    return {
        str(path.relative_to(claude_dir)): path.read_bytes()
        for path in claude_dir.rglob("*")
        if path.is_file() and not str(path.relative_to(claude_dir)).startswith(skip)
    }


def _hooks_without_pet(settings_path: Path) -> dict:
    hooks = {}
    for event, groups in json.loads(settings_path.read_text())["hooks"].items():
        kept = [
            {
                **group,
                "hooks": [
                    hook
                    for hook in group["hooks"]
                    if "pet-event.sh" not in hook["command"]
                ],
            }
            for group in groups
        ]
        kept = [group for group in kept if group["hooks"]]
        if kept:
            hooks[event] = kept
    return hooks


def _pet_hook_events(settings_path: Path) -> list[str]:
    return sorted(
        event
        for event, groups in json.loads(settings_path.read_text())["hooks"].items()
        for group in groups
        for hook in group["hooks"]
        if "pet-event.sh" in hook["command"]
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "from_cwd", [False, True], ids=["path-argument", "current-dir"]
)
def test_pet_only_refreshes_just_the_pet(tmp_path: Path, from_cwd: bool) -> None:
    project = tmp_path / "project"
    _install(project)
    claude_dir = project / ".claude"
    # Simulate an install from before pets existed.
    for pet_file in (claude_dir / "statusline" / "pets").glob("*.json"):
        pet_file.unlink()
    (claude_dir / "bin" / "devkit-statusline-pet.sh").unlink()
    (claude_dir / "bin" / "devkit-statusline.sh").write_text("#!/bin/bash\necho old\n")
    (claude_dir / "hooks" / "pet-event.sh").unlink()
    settings = claude_dir / "settings.json"
    settings.write_text(json.dumps({"hooks": _hooks_without_pet(settings)}))
    before, hooks_before = _snapshot(claude_dir), _hooks_without_pet(settings)

    result = _pet_only(cwd=project) if from_cwd else _pet_only(str(project))

    assert result.returncode == 0, result.stdout + result.stderr
    assert (
        sorted(
            path.name for path in (claude_dir / "statusline" / "pets").glob("*.json")
        )
        == PET_FILES
    )
    assert "statusline_pet" in (claude_dir / "bin" / "devkit-statusline.sh").read_text()
    assert (claude_dir / "bin" / "devkit-statusline-pet.sh").is_file()
    assert (claude_dir / "hooks" / "pet-event.sh").is_file()
    assert _snapshot(claude_dir) == before, (
        "--pet-only must not touch rules, skills or other hooks"
    )
    assert _hooks_without_pet(settings) == hooks_before, (
        "every other hook stays as it was"
    )
    assert _pet_hook_events(settings) == _pet_hook_events(
        REPO_ROOT / "harness" / "common" / "settings.json"
    )
    assert "devkit-pet.py pick" in result.stdout


@pytest.mark.integration
def test_pet_only_twice_keeps_one_copy_of_each_pet_hook_and_your_own_hooks(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _install(project)
    settings = project / ".claude" / "settings.json"
    own_hook = {
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": "echo mine"}],
    }
    current = json.loads(settings.read_text())
    current["hooks"]["PreToolUse"].append(own_hook)
    settings.write_text(json.dumps(current))

    assert _pet_only(str(project)).returncode == 0
    first = settings.read_text()
    assert _pet_only(str(project)).returncode == 0

    assert settings.read_text() == first
    assert own_hook in json.loads(first)["hooks"]["PreToolUse"]
    assert _pet_hook_events(settings) == _pet_hook_events(
        REPO_ROOT / "harness" / "common" / "settings.json"
    )


@pytest.mark.integration
def test_pet_only_needs_an_existing_devkit(tmp_path: Path) -> None:
    project = tmp_path / "bare"
    project.mkdir()
    result = _pet_only(str(project))
    assert result.returncode == 1 and "full install first" in result.stdout
    assert not (project / ".claude").exists()


@pytest.mark.integration
def test_pet_only_rejects_other_targets_and_dry_run_writes_nothing(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _install(project)
    assert _pet_only(str(project), "--target", "codex").returncode == 1
    for pet_file in (project / ".claude" / "statusline" / "pets").glob("*.json"):
        pet_file.unlink()
    dry = _pet_only(str(project), "--dry-run")
    assert dry.returncode == 0 and not list(
        (project / ".claude" / "statusline" / "pets").glob("*.json")
    )


@pytest.mark.unit
def test_saying_no_at_onboarding_skips_the_preview(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = tmp_path / "devkit-plan.json"
    plan.write_text("{}")
    devkit_pet.pick(plan, PETS, answers=["n"], ask_first=True)
    assert "Miu" not in capsys.readouterr().out, "declining must not dump the preview"


@pytest.mark.unit
def test_install_onboarding_asks_first_but_pet_only_goes_straight_to_the_picker() -> (
    None
):
    install = (REPO_ROOT / "install.sh").read_text()
    onboarding = install[
        install.index("offer_pet_pick() {") : install.index("install_claude() {")
    ]
    pet_only = install[
        install.index("install_pet_only() {") : install.index("offer_pet_pick() {")
    ]
    assert 'pick --plan "$plan" --ask-first' in onboarding
    assert "--ask-first" not in pet_only
