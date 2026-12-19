"""End-to-end: devkit-forge in a repo with NO .devkit/config.json and a
github.com origin, with `gh` replaced by a logging fake on PATH."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1] / "harness" / "common" / "bin" / "devkit-forge"

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
argv = sys.argv[1:]
stdin = "" if sys.stdin.isatty() else sys.stdin.read()
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(json.dumps({"argv": argv, "stdin": stdin}) + "\n")
routes = json.load(open(os.environ["FAKE_GH_ROUTES"]))
if argv[:1] == ["api"]:
    method = argv[argv.index("--method") + 1]
    endpoint = argv[-1].split("?")[0]
    key = f"{method} {endpoint}"
else:
    key = " ".join(argv[:3])
if key not in routes:
    sys.stderr.write(f"no route {key}\n"); sys.exit(1)
print(json.dumps(routes[key]))
'''


@pytest.fixture
def github_repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "git@github.com:acme/app.git"], check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH)
    (bin_dir / "gh").chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_GH_LOG": str(tmp_path / "gh.log"),
        "FAKE_GH_ROUTES": str(tmp_path / "routes.json"),
    }
    return repo, env


def _run(repo: Path, env: dict[str, str], routes: dict, *args: str, stdin: str | None = None):
    Path(env["FAKE_GH_ROUTES"]).write_text(json.dumps(routes))
    return subprocess.run([str(BIN), *args], cwd=repo, env=env, input=stdin, text=True, capture_output=True, check=False)


def _log(env: dict[str, str]) -> list[dict]:
    path = Path(env["FAKE_GH_LOG"])
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.mark.integration
def test_remote_autodetects_github_without_config(github_repo) -> None:
    repo, env = github_repo
    result = _run(repo, env, {}, "remote")
    assert result.stdout.strip() == "github\tgithub.com\tacme/app"


@pytest.mark.integration
def test_create_issue_defaults_to_github_issues(github_repo, tmp_path: Path) -> None:
    repo, env = github_repo
    body = tmp_path / "body.md"
    body.write_text("steps")
    result = _run(
        repo, env, {"POST repos/acme/app/issues": {"html_url": "https://github.com/acme/app/issues/9"}},
        "create-issue", "--title", "Crash", "--body-file", str(body), "--label", "bug",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "https://github.com/acme/app/issues/9"


@pytest.mark.integration
def test_ci_var_set_masked_uses_gh_secret_with_stdin(github_repo) -> None:
    repo, env = github_repo
    routes = {
        "GET repos/acme/app/environments": {"environments": []},
        "GET repos/acme/app/actions/variables": {"variables": []},
        "GET repos/acme/app/actions/secrets": {"secrets": []},
        "secret set API_KEY": "",
    }
    result = _run(repo, env, routes, "ci-var", "set", "API_KEY", "--masked", stdin="hunter2\n")
    assert result.returncode == 0, result.stderr
    secret_call = _log(env)[-1]
    assert secret_call["argv"][:3] == ["secret", "set", "API_KEY"]
    assert "hunter2" not in secret_call["argv"] and secret_call["stdin"] == "hunter2"


@pytest.mark.integration
def test_unknown_host_without_config_fails_with_actionable_message(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "git@code.internal:a/b.git"], check=True)
    result = subprocess.run([str(BIN), "remote"], cwd=repo, text=True, capture_output=True, check=False)
    assert result.returncode == 2
    assert ".devkit/config.json" in result.stderr
