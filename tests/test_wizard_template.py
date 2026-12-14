"""Tests for the wizard skill's shared library (harness/common/skills/wizard/template.sh).

Exercises set_gitlab_var / set_aws_ssm / write_env / require_env_scope with
stubbed `glab` and `aws` executables on PATH inside a scratch tmp dir. Never
invokes a real CLI, and asserts secret values never appear in argv (only on
stdin, or in a mode-0600 temp file for AWS).

Pure subprocess/bash tests against the library portion of template.sh (the
lines before the "STAGES:" marker), so a test never runs the file's own
example stages.
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_SH = REPO_ROOT / "harness" / "common" / "skills" / "wizard" / "template.sh"


def _library_only(tmp_path: Path) -> Path:
    """Copy just the library portion of template.sh (everything before the
    STAGES marker) so sourcing it never runs the file's own example stages."""
    text = TEMPLATE_SH.read_text()
    marker = "# STAGES: author this section."
    assert marker in text, "template.sh STAGES marker moved or renamed"
    library_text = text[: text.index(marker)]
    lib_path = tmp_path / "wizard-lib.sh"
    lib_path.write_text(library_text)
    return lib_path


_FAKE_GLAB = """#!/usr/bin/env bash
# Records argv (never the piped value) and the piped stdin separately.
echo "$@" >> "$GLAB_ARGV_LOG"
cat > "$GLAB_STDIN_LOG"
if [[ "$1" == "variable" && "$2" == "set" && "${GLAB_SET_FAILS:-0}" == "1" ]]; then
  exit 1
fi
exit 0
"""

_FAKE_AWS = """#!/usr/bin/env bash
echo "$@" >> "$AWS_ARGV_LOG"
if [[ "$1" == "sts" ]]; then
  exit 0
fi
exit 0
"""


def _make_fake_bin(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    glab = bin_dir / "glab"
    aws = bin_dir / "aws"
    glab.write_text(_FAKE_GLAB)
    aws.write_text(_FAKE_AWS)
    glab.chmod(0o755)
    aws.chmod(0o755)
    return bin_dir


def _run_lib_script(tmp_path: Path, env: dict, body: str) -> subprocess.CompletedProcess:
    lib = _library_only(tmp_path)
    script = tmp_path / "run.sh"
    script.write_text(f"set -euo pipefail\nsource {lib}\n{body}\n")
    full_env = {**os.environ, **env}
    return subprocess.run(
        ["bash", str(script)],
        capture_output=True,
        text=True,
        check=False,
        env=full_env,
        cwd=tmp_path,
    )


@pytest.mark.unit
def test_set_gitlab_var_never_puts_value_in_argv(tmp_path: Path) -> None:
    bin_dir = _make_fake_bin(tmp_path)
    argv_log = tmp_path / "argv.log"
    stdin_log = tmp_path / "stdin.log"
    secret = "super-secret-value-123"

    result = _run_lib_script(
        tmp_path,
        {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "GLAB_ARGV_LOG": str(argv_log),
            "GLAB_STDIN_LOG": str(stdin_log),
        },
        f'set_gitlab_var MY_VAR "{secret}" qc 0\necho "SKIPPED=${{#SKIPPED[@]}}"',
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert secret not in argv_log.read_text(), "secret leaked into glab argv"
    assert secret in stdin_log.read_text(), "value must reach glab via stdin"
    assert "--raw" in argv_log.read_text()
    assert "SKIPPED=0" in result.stdout


@pytest.mark.unit
def test_set_gitlab_var_falls_back_to_update_when_set_fails(tmp_path: Path) -> None:
    bin_dir = _make_fake_bin(tmp_path)
    argv_log = tmp_path / "argv.log"
    stdin_log = tmp_path / "stdin.log"

    result = _run_lib_script(
        tmp_path,
        {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "GLAB_ARGV_LOG": str(argv_log),
            "GLAB_STDIN_LOG": str(stdin_log),
            "GLAB_SET_FAILS": "1",
        },
        'set_gitlab_var MY_VAR "hunter2hunter2" qc 0\necho "WRITTEN=${WRITTEN_GITLAB[*]}"',
    )

    assert result.returncode == 0, result.stdout + result.stderr
    argv_text = argv_log.read_text()
    assert "variable set MY_VAR" in argv_text
    assert "variable update MY_VAR" in argv_text
    assert "WRITTEN=MY_VAR" in result.stdout


@pytest.mark.unit
def test_set_gitlab_var_prod_requires_typed_confirmation(tmp_path: Path) -> None:
    """A prod-scoped call must gate on require_env_scope; declining records
    SKIPPED and does not call glab at all."""
    bin_dir = _make_fake_bin(tmp_path)
    argv_log = tmp_path / "argv.log"
    stdin_log = tmp_path / "stdin.log"
    argv_log.touch()

    # Feed a declined confirmation on stdin (anything but the literal "prod").
    lib = _library_only(tmp_path)
    script = tmp_path / "run2.sh"
    script.write_text(
        f"set -euo pipefail\nsource {lib}\n"
        'set_gitlab_var MY_VAR "value" prod 0\necho "SKIPPED=${#SKIPPED[@]}"\n'
    )
    full_env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "GLAB_ARGV_LOG": str(argv_log),
        "GLAB_STDIN_LOG": str(stdin_log),
    }
    run = subprocess.run(
        ["bash", str(script)],
        input="nope\n",
        capture_output=True,
        text=True,
        check=False,
        env=full_env,
        cwd=tmp_path,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "SKIPPED=0" not in run.stdout
    assert argv_log.read_text() == "", "glab must never be invoked when prod confirmation is declined"


@pytest.mark.unit
def test_set_aws_ssm_never_puts_value_in_argv(tmp_path: Path) -> None:
    bin_dir = _make_fake_bin(tmp_path)
    argv_log = tmp_path / "argv.log"
    secret = "aws-secret-value-456"

    result = _run_lib_script(
        tmp_path,
        {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "AWS_ARGV_LOG": str(argv_log),
        },
        f'set_aws_ssm /web/qc/MY_PARAM "{secret}" acme-qc\necho "SKIPPED=${{#SKIPPED[@]}}"',
    )

    assert result.returncode == 0, result.stdout + result.stderr
    argv_text = argv_log.read_text()
    assert secret not in argv_text, "secret leaked into aws argv"
    assert "file://" in argv_text, "value must be passed as --value file://<path>"
    assert "SKIPPED=0" in result.stdout

    # The temp file referenced by file:// must have held the secret and be
    # gone by the time the function returns (RETURN trap cleanup).
    for token in argv_text.split():
        if token.startswith("file://"):
            value_path = token[len("file://") :]
            assert not Path(value_path).exists(), "temp value file must be removed after use"


@pytest.mark.unit
def test_set_aws_ssm_prod_parameter_requires_typed_confirmation(tmp_path: Path) -> None:
    bin_dir = _make_fake_bin(tmp_path)
    argv_log = tmp_path / "argv.log"
    argv_log.touch()

    lib = _library_only(tmp_path)
    script = tmp_path / "run.sh"
    script.write_text(
        f"set -euo pipefail\nsource {lib}\n"
        'set_aws_ssm /web/prod/MY_PARAM "value" acme-prod\necho "SKIPPED=${#SKIPPED[@]}"\n'
    )
    full_env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "AWS_ARGV_LOG": str(argv_log),
    }
    result = subprocess.run(
        ["bash", str(script)],
        input="nope\n",
        capture_output=True,
        text=True,
        check=False,
        env=full_env,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "SKIPPED=0" not in result.stdout
    assert argv_log.read_text() == "", "aws must never be invoked when prod confirmation is declined"


@pytest.mark.unit
def test_write_env_preserves_existing_file_mode(tmp_path: Path) -> None:
    lib = _library_only(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("EXISTING=1\n")
    env_file.chmod(0o640)

    script = tmp_path / "run.sh"
    script.write_text(
        f"set -euo pipefail\nsource {lib}\n"
        f'ENV_FILE="{env_file}"\nwrite_env NEW_KEY "value"\n'
    )
    result = subprocess.run(
        ["bash", str(script)], capture_output=True, text=True, check=False, cwd=tmp_path
    )

    assert result.returncode == 0, result.stdout + result.stderr
    mode = stat.S_IMODE(env_file.stat().st_mode)
    assert oct(mode) == oct(0o640), f"write_env must preserve the original .env mode, got {oct(mode)}"
    assert "NEW_KEY=value" in env_file.read_text()


@pytest.mark.unit
def test_require_env_scope_decline_does_not_abort_script(tmp_path: Path) -> None:
    """A declined prod confirmation, used correctly inside an `if`, must skip
    only that stage — the rest of the script (under `set -e`) keeps running."""
    lib = _library_only(tmp_path)
    script = tmp_path / "run.sh"
    script.write_text(
        f"set -euo pipefail\nsource {lib}\n"
        "if require_env_scope prod; then\n"
        "  echo STAGE_RAN\n"
        "fi\n"
        "echo AFTER_STAGE\n"
        'echo "SKIPPED=${#SKIPPED[@]}"\n'
    )
    result = subprocess.run(
        ["bash", str(script)], input="nope\n", capture_output=True, text=True, check=False, cwd=tmp_path
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "STAGE_RAN" not in result.stdout
    assert "AFTER_STAGE" in result.stdout, "declining must not abort the rest of the script"
    assert "SKIPPED=1" in result.stdout
