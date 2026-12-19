"""Tests for the shared devkit config loader (harness/common/lib/devkit_config.py).

Pure filesystem: every test builds its own repo + global config under tmp_path.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "harness" / "common" / "lib"
sys.path.insert(0, str(LIB))

import devkit_config  # noqa: E402


def _repo(tmp_path: Path, config: dict | None = None) -> Path:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    if config is not None:
        (repo / ".devkit").mkdir()
        (repo / ".devkit" / "config.json").write_text(json.dumps(config))
    return repo


def _global(tmp_path: Path, config: dict) -> Path:
    path = tmp_path / "global" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(config))
    return path


@pytest.mark.unit
def test_defaults_when_no_config_files(tmp_path: Path) -> None:
    config = devkit_config.load_config(cwd=_repo(tmp_path), global_path=tmp_path / "none.json")

    assert config["forge"] is None
    assert config["tracker"] is None
    assert config["ticket_prefixes"] == []
    assert config["environments"] == []
    assert config["protected_branches"] == ["main", "master"]
    for name in ("notion", "testmo", "team_inbox"):
        assert devkit_config.integration_enabled(config, name) is False


@pytest.mark.unit
def test_repo_config_wins_over_global(tmp_path: Path) -> None:
    global_path = _global(tmp_path, {"forge": "gitlab", "ticket_prefixes": ["ABC"], "forge_host": "g.example"})
    repo = _repo(tmp_path, {"forge": "github", "ticket_prefixes": ["XY"]})

    config = devkit_config.load_config(cwd=repo, global_path=global_path)

    assert config["forge"] == "github"
    assert config["ticket_prefixes"] == ["XY"]
    assert config["forge_host"] == "g.example"


@pytest.mark.unit
def test_integrations_merge_per_key(tmp_path: Path) -> None:
    global_path = _global(tmp_path, {"integrations": {"notion": {"enabled": True, "db": "x"}}})
    repo = _repo(tmp_path, {"integrations": {"testmo": {"enabled": True}}})

    config = devkit_config.load_config(cwd=repo, global_path=global_path)

    assert devkit_config.integration_enabled(config, "notion")
    assert devkit_config.integration_enabled(config, "testmo")
    assert not devkit_config.integration_enabled(config, "team_inbox")


@pytest.mark.unit
def test_config_found_from_subdirectory(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"forge": "bitbucket"})
    sub = repo / "src" / "deep"
    sub.mkdir(parents=True)

    config = devkit_config.load_config(cwd=sub, global_path=tmp_path / "none.json")

    assert config["forge"] == "bitbucket"


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad",
    [
        {"forge": "sourceforge"},
        {"tracker": "trello"},
        {"ticket_prefixes": "EP"},
        {"protected_branches": [1]},
        {"integrations": []},
        {"environments": [{"protected": True}]},
    ],
)
def test_invalid_values_raise_clear_error(tmp_path: Path, bad: dict) -> None:
    with pytest.raises(devkit_config.ConfigError) as excinfo:
        devkit_config.load_config(cwd=_repo(tmp_path, bad), global_path=tmp_path / "none.json")
    assert ".devkit/config.json" in str(excinfo.value) or "config" in str(excinfo.value)


@pytest.mark.unit
def test_invalid_json_raises(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    (repo / ".devkit" / "config.json").write_text("{not json")
    with pytest.raises(devkit_config.ConfigError):
        devkit_config.load_config(cwd=repo, global_path=tmp_path / "none.json")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("remote", "forge", "host", "repo"),
    [
        ("git@github.com:acme/app.git", "github", "github.com", "acme/app"),
        ("https://github.com/acme/app", "github", "github.com", "acme/app"),
        ("ssh://git@bitbucket.org/team/svc.git", "bitbucket", "bitbucket.org", "team/svc"),
        ("https://user@bitbucket.org/team/svc.git", "bitbucket", "bitbucket.org", "team/svc"),
        ("git@gitlab.com:group/sub/proj.git", "gitlab", "gitlab.com", "group/sub/proj"),
        ("https://gitlab.example.com/group/proj.git", "gitlab", "gitlab.example.com", "group/proj"),
    ],
)
def test_detect_forge_from_remote(remote: str, forge: str, host: str, repo: str) -> None:
    remote_info = devkit_config.detect_forge(remote)

    assert remote_info == devkit_config.Remote(forge=forge, host=host, repo=repo)


@pytest.mark.unit
def test_detect_forge_unknown_host_is_none_unless_forge_host_matches() -> None:
    assert devkit_config.detect_forge("git@code.internal:a/b.git").forge is None
    detected = devkit_config.detect_forge("git@code.internal:a/b.git", {"forge": "github", "forge_host": "code.internal"})
    assert detected.forge == "github"


@pytest.mark.unit
def test_resolve_forge_prefers_config_then_remote(tmp_path: Path) -> None:
    config = devkit_config.with_defaults({})
    remote = devkit_config.resolve_remote(config, remote_url="git@github.com:a/b.git")
    assert remote.forge == "github"

    config = devkit_config.with_defaults({"forge": "gitlab", "forge_host": "git.acme.io"})
    remote = devkit_config.resolve_remote(config, remote_url="git@git.acme.io:a/b.git")
    assert (remote.forge, remote.host, remote.repo) == ("gitlab", "git.acme.io", "a/b")


@pytest.mark.unit
def test_resolve_forge_unknown_raises_actionable_error() -> None:
    config = devkit_config.with_defaults({})
    with pytest.raises(devkit_config.ConfigError) as excinfo:
        devkit_config.resolve_remote(config, remote_url="git@code.internal:a/b.git")
    assert '"forge"' in str(excinfo.value)


@pytest.mark.unit
def test_effective_tracker_defaults_to_forge_issues() -> None:
    assert devkit_config.effective_tracker(devkit_config.with_defaults({}), "github") == "github-issues"
    assert devkit_config.effective_tracker(devkit_config.with_defaults({"tracker": "none"}), "github") == "none"


@pytest.mark.unit
def test_environment_helpers_accept_strings_and_objects() -> None:
    config = devkit_config.with_defaults({"environments": ["dev", {"name": "live", "protected": True}]})

    assert devkit_config.environment_names(config) == ["dev", "live"]
    assert devkit_config.protected_environments(config) == ["live"]


@pytest.mark.unit
def test_ticket_pattern_generic_by_default_and_prefixes_when_set() -> None:
    assert devkit_config.ticket_pattern(devkit_config.with_defaults({})) == "[A-Z][A-Z0-9]+-[0-9]+"
    pattern = devkit_config.ticket_pattern(devkit_config.with_defaults({"ticket_prefixes": ["AB", "C1"]}))
    assert pattern == "(AB|C1)-[0-9]+"


@pytest.mark.integration
def test_cli_get_prints_scalars_and_json(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"forge": "github", "ticket_prefixes": ["AB"]})
    env = {**os.environ, "DEVKIT_GLOBAL_CONFIG": str(tmp_path / "none.json")}

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(LIB / "devkit_config.py"), *args],
            cwd=repo, env=env, text=True, capture_output=True, check=False,
        )

    assert run("get", "forge").stdout.strip() == "github"
    assert json.loads(run("get", "ticket_prefixes").stdout) == ["AB"]
    assert run("get", "forge_host").stdout == ""
    assert run("ticket-pattern").stdout.strip() == "(AB)-[0-9]+"
    assert run("enabled", "notion").returncode == 1
    assert run("lines", "protected_branches").stdout.split() == ["main", "master"]


@pytest.mark.integration
def test_cli_reports_invalid_config_and_exits_2(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"forge": "nope"})
    result = subprocess.run(
        [sys.executable, str(LIB / "devkit_config.py"), "get", "forge"],
        cwd=repo, env={**os.environ, "DEVKIT_GLOBAL_CONFIG": str(tmp_path / "x")},
        text=True, capture_output=True, check=False,
    )
    assert result.returncode == 2
    assert "forge" in result.stderr
