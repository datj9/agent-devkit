#!/usr/bin/env python3
"""Pixel pet for the devkit statusline.

    devkit-pet.py list
    devkit-pet.py preview
    devkit-pet.py pick --plan PATH [--ask-first] [--typing-mod DIR]
        (preview, then ask; --ask-first offers a plain no first; then the animation options)
    devkit-pet.py rows --pet NAME [--mood MOOD] [--frame N] [--activity ACTIVITY]   (title line, then four rows)

Pets are JSON themes in ../statusline/pets/ (a character grid plus a palette, after
Namenomeaning/pixel-pet). Two pixel rows share one text row through the upper-half
block, in 24-bit colour like the rest of the statusline. The statusline caches the
`rows` output, so this script only runs when a pet, mood or frame is new.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:  # the statusline runs this on the system python3 (3.9); annotations are never evaluated
    from typing import NotRequired, TypeGuard

    Pixel = tuple[int, int, str | None]
    Grid = list[list[str | None]]

PETS_DIR = Path(__file__).resolve().parent.parent / "statusline" / "pets"
PLAN_KEY = "statusline_pet"
MOTION_KEY = "statusline_pet_motion"
MOTIONS = ("subtle", "lively")
PLUGIN_DIRS_VAR = "CLAUDE_CODE_PLUGIN_DIRS"
REACTIONS = """
Your pet reacts to Claude Code on its own (hooks/pet-event.sh, no tokens):
  you send a prompt        waves          Claude reads a file   reads
  Claude edits or runs     types          a tool fails          red eyes, sweats
  a permission prompt      waves, waits   the turn ends         waves
  subagents running        ⚙ 2 in the header
  60s with nothing going on  falls asleep
"""
PET_NAME = re.compile(r"[a-z0-9_-]+")
NO_PET = "none"
MOODS = ("happy", "tired", "stressed", "sleepy")
PREVIEW_MOODS = ("happy", "tired", "stressed")
# working: Claude edits or runs something, or you type · reading: Claude reads · waving: a new
# prompt, a finished turn or a permission prompt · alert: a tool just failed.
ACTIVITIES = ("working", "reading", "waving", "alert")
SWEAT_COLOR = "#89dceb"
ALERT_EYES = "#f38ba8"
RESET = "\033[0m"
# Transparent pixel. A plain space gets trimmed off the start of a statusline row, which
# shifts every row by a different amount; the Braille blank is just as empty but not whitespace.
BLANK = "⠀"


class PetTheme(TypedDict):
    name: str
    title: str
    tagline: str
    sprite: list[str]
    palette: dict[str, str]
    eyes: list[tuple[int, int]]
    lid: str
    sweat: tuple[int, int]
    order: NotRequired[int]
    bob: NotRequired[bool]
    state_colors: NotRequired[dict[str, dict[str, str]]]
    activity_frames: NotRequired[dict[str, list[list[Pixel]]]]


def _is_object_dict(value: object) -> TypeGuard[dict[object, object]]:
    return isinstance(value, dict)


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _mapping(value: object, what: str) -> dict[str, object]:
    if not _is_object_dict(value):
        raise TypeError(f"{what} must be an object")
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise TypeError(f"{what} has a non-text key")
        result[key] = item
    return result


def _sequence(value: object, what: str) -> list[object]:
    if not _is_object_list(value):
        raise TypeError(f"{what} must be a list")
    return list(value)


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} must be text")
    return value


def _number(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{what} must be a whole number")
    return value


def _point(value: object, what: str) -> tuple[int, int]:
    pair = _sequence(value, what)
    if len(pair) != 2:
        raise ValueError(f"{what} must be [column, row]")
    return _number(pair[0], what), _number(pair[1], what)


def _pixel(value: object, what: str) -> Pixel:
    triple = _sequence(value, what)
    if len(triple) != 3:
        raise ValueError(f"{what} must be [column, row, colour key or null]")
    key = triple[2]
    return (
        _number(triple[0], what),
        _number(triple[1], what),
        None if key is None else _text(key, what),
    )


def _text_map(value: object, what: str) -> dict[str, str]:
    return {
        key: _text(item, f"{what}.{key}") for key, item in _mapping(value, what).items()
    }


def parse_pet(content: object) -> PetTheme:
    """Validate decoded theme JSON; raises ValueError or TypeError naming the first thing wrong."""
    raw = _mapping(content, "pet theme")
    missing = [
        key
        for key in (
            "name",
            "title",
            "tagline",
            "sprite",
            "palette",
            "eyes",
            "lid",
            "sweat",
        )
        if key not in raw
    ]
    if missing:
        raise ValueError(f"missing {', '.join(missing)}")
    pet: PetTheme = {
        "name": _text(raw["name"], "name"),
        "title": _text(raw["title"], "title"),
        "tagline": _text(raw["tagline"], "tagline"),
        "sprite": [
            _text(row, "sprite row") for row in _sequence(raw["sprite"], "sprite")
        ],
        "palette": _text_map(raw["palette"], "palette"),
        "eyes": [_point(eye, "eyes") for eye in _sequence(raw["eyes"], "eyes")],
        "lid": _text(raw["lid"], "lid"),
        "sweat": _point(raw["sweat"], "sweat"),
    }
    if "order" in raw:
        pet["order"] = _number(raw["order"], "order")
    bob = raw.get("bob")
    if isinstance(bob, bool):
        pet["bob"] = bob
    elif "bob" in raw:
        raise ValueError("bob must be true or false")
    if "state_colors" in raw:
        pet["state_colors"] = _state_colors(raw["state_colors"])
    if "activity_frames" in raw:
        pet["activity_frames"] = _activity_frames(raw["activity_frames"])
    _check_references(pet)
    return pet


def _check_references(pet: PetTheme) -> None:
    """Every colour key and pixel a render touches must exist, so a bad theme fails here, not mid-render."""
    sprite, palette = pet["sprite"], pet["palette"]
    width = len(sprite[0]) if sprite else 0
    if not sprite or len(sprite) % 2 or any(len(row) != width for row in sprite):
        raise ValueError("sprite must be an even number of rows of equal width")
    unknown = {
        cell for row in sprite for cell in row if cell != "." and cell not in palette
    }
    if pet["lid"] not in palette:
        unknown.add(pet["lid"])
    points = [*pet["eyes"], pet["sweat"]]
    for frames in pet.get("activity_frames", {}).values():
        for frame in frames:
            for column, row, key in frame:
                points.append((column, row))
                if key is not None and key not in palette:
                    unknown.add(key)
    if unknown:
        raise ValueError(f"colour keys not in palette: {', '.join(sorted(unknown))}")
    if any(
        not (0 <= column < width and 0 <= row < len(sprite)) for column, row in points
    ):
        raise ValueError("a pixel lies outside the sprite")


def _state_colors(value: object) -> dict[str, dict[str, str]]:
    return {
        key: _text_map(colors, f"state_colors.{key}")
        for key, colors in _mapping(value, "state_colors").items()
    }


def _activity_frames(value: object) -> dict[str, list[list[Pixel]]]:
    return {
        key: [
            [
                _pixel(pixel, f"activity_frames.{key}")
                for pixel in _sequence(frame, f"activity_frames.{key}")
            ]
            for frame in _sequence(frames, f"activity_frames.{key}")
        ]
        for key, frames in _mapping(value, "activity_frames").items()
    }


def load_pet(path: Path) -> PetTheme:
    """Read one theme file; raises OSError, ValueError or TypeError when it is unusable."""
    return parse_pet(json.loads(path.read_text(encoding="utf-8")))


def load_pets(pets_dir: Path = PETS_DIR) -> list[PetTheme]:
    pets: list[PetTheme] = []
    for path in sorted(pets_dir.glob("*.json")):
        try:
            pets.append(load_pet(path))
        except (
            OSError,
            ValueError,
            TypeError,
        ) as error:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
            print(f"devkit-pet: skipping {path.name}: {error}", file=sys.stderr)
    return sorted(pets, key=lambda pet: (pet.get("order", 99), pet["name"]))


def rgb(hex_color: str) -> str:
    return ";".join(str(int(hex_color[index : index + 2], 16)) for index in (1, 3, 5))


def pixel_grid(pet: PetTheme, mood: str, frame: int, activity: str = "") -> Grid:
    """Hex colour (or None for transparent) per pixel, with the mood, activity and frame applied.

    Frames cycle rest, bob, rest, blink — a blink never coincides with the bob. While an
    activity runs, the pet plays its activity_frames instead of bobbing or blinking.
    """
    state = activity if mood == "happy" and activity else mood
    overrides = {
        key: colors[state]
        for key, colors in pet.get("state_colors", {}).items()
        if state in colors
    }
    palette = {**pet["palette"], **overrides}
    grid = [
        [palette[cell] if cell != "." else None for cell in row]
        for row in pet["sprite"]
    ]
    if state in ACTIVITIES:
        return activity_grid(pet, grid, palette, state, frame)
    eyes_closed = mood in ("tired", "sleepy") or (mood == "happy" and frame % 4 == 3)
    if eyes_closed:
        for column, row in pet["eyes"]:
            grid[row][column] = palette[pet["lid"]]
    if mood == "stressed" and frame % 2 == 0:
        column, row = pet["sweat"]
        grid[row][column] = SWEAT_COLOR
    # The top row is kept empty so a happy pet can rise one pixel; a scene ("bob": false) stays put.
    if mood == "happy" and frame % 4 == 1 and pet.get("bob", True) and not any(grid[0]):
        grid = grid[1:] + [[None] * len(grid[0])]
    return grid


def activity_grid(
    pet: PetTheme, grid: Grid, palette: dict[str, str], activity: str, frame: int
) -> Grid:
    """A pet without frames for the activity holds still, except that it hops to wave."""
    frames = pet.get("activity_frames", {}).get(activity)
    for column, row, key in frames[frame % len(frames)] if frames else []:
        grid[row][column] = palette[key] if key else None
    if activity == "alert":
        for column, row in pet["eyes"]:
            grid[row][column] = ALERT_EYES
        if frame % 2 == 0:
            column, row = pet["sweat"]
            grid[row][column] = SWEAT_COLOR
    if (
        activity == "waving"
        and not frames
        and frame % 2 == 1
        and pet.get("bob", True)
        and not any(grid[0])
    ):
        grid = grid[1:] + [[None] * len(grid[0])]
    return grid


def render_rows(
    pet: PetTheme, mood: str = "happy", frame: int = 0, activity: str = ""
) -> list[str]:
    grid = pixel_grid(pet, mood, frame, activity)
    rows: list[str] = []
    for top_index in range(0, len(grid), 2):
        cells: list[str] = []
        for upper, lower in zip(grid[top_index], grid[top_index + 1]):
            if upper and lower:
                cells.append(f"\033[38;2;{rgb(upper)};48;2;{rgb(lower)}m▀{RESET}")
            elif upper:
                cells.append(f"\033[38;2;{rgb(upper)}m▀{RESET}")
            elif lower:
                cells.append(f"\033[38;2;{rgb(lower)}m▄{RESET}")
            else:
                cells.append(BLANK)
        rows.append("".join(cells))
    return rows


def preview(pets: list[PetTheme]) -> str:
    blocks: list[str] = []
    for number, pet in enumerate(pets, 1):
        moods = [render_rows(pet, mood) for mood in PREVIEW_MOODS]
        header = f"{number}. {pet['title']} — {pet['tagline']}"
        body = ["   " + "   ".join(parts) for parts in zip(*moods)]
        labels = "   " + "   ".join(
            mood.ljust(len(pet["sprite"][0])) for mood in PREVIEW_MOODS
        )
        blocks.append("\n".join([header, *body, f"\033[2m{labels}{RESET}"]))
    return "\n\n".join(blocks)


def write_json(path: Path, content: dict[str, object]) -> None:
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".json")
    with os.fdopen(handle, "w") as stream:
        json.dump(content, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    os.replace(temporary, path)


def read_json_object(path: Path) -> dict[str, object]:
    """A missing file is an empty object; anything else must decode to one (ValueError or TypeError otherwise)."""
    return _mapping(json.loads(path.read_text()), path.name) if path.is_file() else {}


def save_choice(plan_path: Path, key: str, choice: str) -> None:
    plan = read_json_object(plan_path)
    write_json(plan_path, {**plan, key: choice})


def user_settings_path() -> Path:
    return (
        Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
        / "settings.json"
    )


def enable_typing_mod(settings_path: Path, mod_dir: Path) -> bool:
    """Add the mod to CLAUDE_CODE_PLUGIN_DIRS in the user settings; False when the file is not plain JSON."""
    try:
        settings = read_json_object(settings_path)
        env = _mapping(settings.get("env", {}), "env")
        current = env.get(PLUGIN_DIRS_VAR, "")
        if not isinstance(current, str):
            return False
    except (ValueError, TypeError):
        return False
    dirs = [entry for entry in current.split(os.pathsep) if entry]
    if str(mod_dir) not in dirs:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(
            settings_path,
            {
                **settings,
                "env": {**env, PLUGIN_DIRS_VAR: os.pathsep.join([*dirs, str(mod_dir)])},
            },
        )
    return True


def pick(
    plan_path: Path,
    pets: list[PetTheme],
    answers: list[str] | None = None,
    ask_first: bool = False,
    ask_animation: bool = False,
    typing_mod: Path | None = None,
    settings_path: Path | None = None,
) -> str:
    """Save the engineer's pet. With ask_first (install onboarding), a plain "no" skips the
    preview entirely; with ask_animation, the motion and typing options follow a pet.
    `answers` replaces the keyboard, so every branch is testable."""
    scripted = iter(answers) if answers is not None else None

    def ask(prompt: str) -> str:
        if scripted is None:
            return input(prompt).strip()
        try:
            return next(scripted).strip()
        except StopIteration:
            raise SystemExit("ran out of answers") from None

    def finish(choice: str) -> str:
        save_choice(plan_path, PLAN_KEY, choice)
        title = (
            "no pet"
            if choice == NO_PET
            else next(pet["title"] for pet in pets if pet["name"] == choice)
        )
        print(
            f"Saved: {title}. Change it any time with `.claude/bin/devkit-pet.py pick --plan {plan_path}`."
        )
        if ask_animation and choice != NO_PET:
            choose_animation(title)
        return choice

    def choose_animation(title: str) -> None:
        print(REACTIONS)
        print(
            "Motion between those moments:\n  1. subtle — still, changing only with its mood (default)\n  2. lively — also bobs and blinks"
        )
        reply = ask("Motion [1-2, Enter for subtle]: ")
        motion = MOTIONS[1] if reply == "2" else MOTIONS[0]
        save_choice(plan_path, MOTION_KEY, motion)
        print(f"Saved: {motion}.")
        if typing_mod is None:
            return
        target = settings_path or user_settings_path()
        if ask(
            f"\nLet {title} type along while you type a prompt? Adds the pet-typing mod to {target} [y/N] "
        ).lower() not in ("y", "yes"):
            print(f"Skipped. Try it for one session: claude --plugin-dir {typing_mod}")
            return
        if enable_typing_mod(target, typing_mod):
            print(
                f"Added {typing_mod} to {PLUGIN_DIRS_VAR}. Open a new Claude Code session to load it."
            )
        else:
            print(
                f"{target} is not plain JSON, left as it is. Add {typing_mod} to {PLUGIN_DIRS_VAR} in its env yourself."
            )

    if ask_first and ask("Add a pixel pet to your statusline? [y/N] ").lower() not in (
        "y",
        "yes",
    ):
        return finish(NO_PET)
    print("Pick a pixel pet for your statusline:\n")
    print(preview(pets))
    print("\n0. No pet")
    while True:
        reply = ask(f"\nYour pet [1-{len(pets)}, 0 for none]: ")
        if reply.isdigit() and 0 <= int(reply) <= len(pets):
            return finish(NO_PET if reply == "0" else pets[int(reply) - 1]["name"])
        if scripted is not None:
            raise SystemExit(f"not a choice: {reply!r}")
        print(f"Type a number from 0 to {len(pets)}.")


def print_rows(name: str, mood: str, frame: int, activity: str) -> int:
    """Only the requested file is read, so one broken theme cannot take down another pet's statusline.
    The statusline discards stderr, so an unusable pet is silent there: it falls back to its plain line."""
    if not PET_NAME.fullmatch(name):
        return 1
    try:
        pet = load_pet(PETS_DIR / f"{name}.json")
    except (OSError, ValueError, TypeError):
        return 1
    if pet["name"] != name:
        return 1
    print("\n".join([pet["title"], *render_rows(pet, mood, frame, activity)]))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("preview")
    pick_parser = commands.add_parser("pick")
    pick_parser.add_argument("--plan", type=Path, required=True)
    pick_parser.add_argument(
        "--ask-first",
        action="store_true",
        help="ask yes/no before showing the pets (install onboarding)",
    )
    pick_parser.add_argument(
        "--typing-mod",
        type=Path,
        help="the pet-typing mod folder to offer (a devkit checkout's)",
    )
    rows_parser = commands.add_parser("rows")
    rows_parser.add_argument("--pet", required=True)
    rows_parser.add_argument("--mood", choices=MOODS, default="happy")
    rows_parser.add_argument("--frame", type=int, default=0)
    rows_parser.add_argument("--activity", choices=ACTIVITIES, default="")
    args = parser.parse_args()

    if args.command == "rows":
        return print_rows(args.pet, args.mood, args.frame, args.activity)
    pets = load_pets()
    if args.command == "list":
        print(
            "\n".join(
                f"{pet['name']}\t{pet['title']} — {pet['tagline']}" for pet in pets
            )
        )
        return 0
    if args.command == "preview":
        print(preview(pets))
        return 0
    if args.command == "pick":
        pick(
            args.plan,
            pets,
            ask_first=args.ask_first,
            ask_animation=True,
            typing_mod=args.typing_mod,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
