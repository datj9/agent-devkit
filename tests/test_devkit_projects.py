"""Unit + integration tests for devkit-projects CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


def run_cli(*args, registry: Path = None, transcripts: Path = None, env_extra=None):
    """Invoke devkit-projects.py as a subprocess. Returns (returncode, stdout, stderr)."""
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "harness" / "common" / "bin" / "devkit-projects.py"
    env = {"PATH": "/usr/bin:/bin"}
    env.update(os.environ)
    if registry is not None:
        env["DEVKIT_PROJECTS_REGISTRY"] = str(registry)
    if transcripts is not None:
        env["DEVKIT_TRANSCRIPT_PATHS"] = str(transcripts)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.returncode, proc.stdout, proc.stderr


@pytest.fixture
def registry(tmp_path):
    return tmp_path / "devkit-projects.json"


@pytest.mark.integration
def test_register_parent_creates_file(registry, tmp_path):
    parent = tmp_path / "Projects" / "acme"
    parent.mkdir(parents=True)

    rc, out, err = run_cli("register", "--parent", str(parent), registry=registry)
    assert rc == 0, err
    data = json.loads(registry.read_text())
    assert data == {"version": 1, "parents": [str(parent.resolve())], "paths": []}


@pytest.mark.integration
def test_register_path_creates_file(registry, tmp_path):
    path = tmp_path / "work" / "special"
    path.mkdir(parents=True)

    rc, out, err = run_cli("register", "--path", str(path), registry=registry)
    assert rc == 0, err
    data = json.loads(registry.read_text())
    assert data == {"version": 1, "parents": [], "paths": [str(path.resolve())]}


@pytest.mark.integration
def test_register_is_idempotent(registry, tmp_path):
    parent = tmp_path / "P"
    parent.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    run_cli("register", "--parent", str(parent), registry=registry)
    data = json.loads(registry.read_text())
    assert data["parents"] == [str(parent.resolve())]


@pytest.mark.integration
def test_list_shows_registered_entries(registry, tmp_path):
    parent = tmp_path / "P"
    parent.mkdir()
    path = tmp_path / "Q"
    path.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    run_cli("register", "--path", str(path), registry=registry)

    rc, out, err = run_cli("list", registry=registry)
    assert rc == 0, err
    assert str(parent.resolve()) in out
    assert str(path.resolve()) in out
    assert "parent" in out.lower()
    assert "path" in out.lower()


@pytest.mark.integration
def test_list_marks_missing_paths(registry, tmp_path):
    parent = tmp_path / "vanishing"
    parent.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    parent.rmdir()

    rc, out, err = run_cli("list", registry=registry)
    assert rc == 0, err
    assert "(missing)" in out


@pytest.mark.integration
def test_remove_deletes_entry(registry, tmp_path):
    parent = tmp_path / "P"
    parent.mkdir()
    path = tmp_path / "Q"
    path.mkdir()
    run_cli("register", "--parent", str(parent), registry=registry)
    run_cli("register", "--path", str(path), registry=registry)

    rc, out, err = run_cli("remove", str(parent), registry=registry)
    assert rc == 0, err
    data = json.loads(registry.read_text())
    assert data["parents"] == []
    assert data["paths"] == [str(path.resolve())]


@pytest.mark.integration
def test_remove_unknown_path_exits_nonzero(registry, tmp_path):
    rc, out, err = run_cli("remove", str(tmp_path / "nope"), registry=registry)
    assert rc != 0
    assert "not registered" in (out + err).lower()


@pytest.mark.integration
def test_register_warns_on_subdirectory_overlap(registry, tmp_path, capsys):
    a = tmp_path / "a"
    a.mkdir()
    ab = tmp_path / "a" / "b"
    ab.mkdir()
    run_cli("register", "--parent", str(a), registry=registry)
    rc, out, err = run_cli("register", "--parent", str(ab), registry=registry)
    assert rc == 0, err
    assert "overlap" in (err + out).lower() or "warning" in (err + out).lower()


@pytest.mark.integration
def test_malformed_registry_fails_loudly(registry):
    registry.write_text("{ this is not json")
    rc, out, err = run_cli("list", registry=registry)
    assert rc != 0
    assert str(registry) in err
