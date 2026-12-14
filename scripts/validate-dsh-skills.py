#!/usr/bin/env python3
"""Validate a skills directory against DeepSeek Harness discovery rules.

dsh's local skill provider skips an unparsable or misnamed skill with nothing
but a log warning, so a broken skill disappears from the catalog silently. Run
this over `.agents/skills/` (or `harness/common/skills/`) to turn that into a
loud failure.

Usage: validate-dsh-skills.py <skills-dir>
Exit 0 when every skill is discoverable, 1 otherwise.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n", re.S)


def problems_in(skills_dir: Path) -> list[str]:
    problems: list[str] = []
    for entry in sorted(skills_dir.iterdir()):
        # `_shared/` holds reference material skills link to, not a skill itself.
        if not entry.is_dir() or entry.name.startswith("_"):
            continue
        skill_file = entry / "SKILL.md"
        if not skill_file.is_file():
            problems.append(f"{entry.name}: no SKILL.md (dsh discovers <name>/SKILL.md only, never nested)")
            continue
        frontmatter = FRONTMATTER.match(skill_file.read_text())
        if frontmatter is None:
            problems.append(f"{entry.name}: missing YAML frontmatter")
            continue
        name = re.search(r"^name:\s*(.+)$", frontmatter.group(1), re.M)
        description = re.search(r"^description:\s*(.+)$", frontmatter.group(1), re.M)
        if description is None or not description.group(1).strip():
            problems.append(f"{entry.name}: frontmatter requires description")
        if name is None or not name.group(1).strip():
            problems.append(f"{entry.name}: frontmatter requires name")
            continue
        declared = name.group(1).strip().strip("\"'")
        if not SKILL_NAME.fullmatch(declared):
            problems.append(f"{entry.name}: name '{declared}' is not kebab-case")
        elif declared != entry.name:
            problems.append(f"{entry.name}: name '{declared}' does not match its directory")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: validate-dsh-skills.py <skills-dir>", file=sys.stderr)
        return 2
    skills_dir = Path(argv[1])
    if not skills_dir.is_dir():
        print(f"Not a directory: {skills_dir}", file=sys.stderr)
        return 2
    problems = problems_in(skills_dir)
    if problems:
        print(f"Skill validation failed for {skills_dir}:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
