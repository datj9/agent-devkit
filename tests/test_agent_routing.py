import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON = REPO_ROOT / "harness" / "common"
AGENTS_DIR = COMMON / "agents"
STATE_SCRIPT = COMMON / "bin" / "devkit-state.sh"
VALID_EFFORTS = {"low", "medium", "high", "xhigh", "max"}
# devkit-state.sh names the spec gate step "speccheck"; its agent is spec-reviewer.
STEP_FOR_AGENT = {"spec-reviewer": "speccheck"}


def _frontmatter_field(agent_file: Path, field: str) -> str | None:
    frontmatter = agent_file.read_text().split("---")[1]
    match = re.search(rf"^{field}: *(\S+)$", frontmatter, re.MULTILINE)
    return match.group(1) if match else None


def _state_model_for(step: str) -> str | None:
    # The script dispatches on argv at the bottom, so parse model_for() rather than sourcing it.
    model_for_body = STATE_SCRIPT.read_text().split("model_for() {", 1)[1].split("esac", 1)[0]
    match = re.search(rf'^\s*{re.escape(step)}\)\s*echo "(\w+)"', model_for_body, re.MULTILINE)
    return match.group(1) if match else None


AGENT_FILES = sorted(AGENTS_DIR.glob("*.md"))


@pytest.mark.unit
@pytest.mark.parametrize("agent_file", AGENT_FILES, ids=lambda path: path.stem)
def test_agent_frontmatter_sets_valid_effort(agent_file: Path) -> None:
    assert _frontmatter_field(agent_file, "effort") in VALID_EFFORTS


@pytest.mark.unit
@pytest.mark.parametrize("agent_file", AGENT_FILES, ids=lambda path: path.stem)
def test_state_model_matches_agent_frontmatter(agent_file: Path) -> None:
    step = STEP_FOR_AGENT.get(agent_file.stem, agent_file.stem)
    assert _state_model_for(step) == _frontmatter_field(agent_file, "model")


@pytest.mark.unit
@pytest.mark.parametrize("agent_name", ["security", "spec-reviewer"])
def test_verdict_gates_never_run_on_haiku(agent_name: str) -> None:
    assert _frontmatter_field(AGENTS_DIR / f"{agent_name}.md", "model") != "haiku"


@pytest.mark.unit
@pytest.mark.parametrize("agent_name", ["security", "spec-reviewer"])
def test_verdict_gates_never_run_at_low_effort(agent_name: str) -> None:
    # A gate that misses a gap lets a wrong spec or an unsafe diff through to the next step.
    assert _frontmatter_field(AGENTS_DIR / f"{agent_name}.md", "effort") not in {None, "low"}
