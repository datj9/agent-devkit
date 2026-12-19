"""Tests for the wizard skill's shared library (harness/common/skills/wizard/template.sh).

Exercises set_ci_var / set_aws_ssm / write_env / require_env_scope with a
stubbed forge adapter (DEVKIT_FORGE) and `aws` executable inside a scratch tmp
dir; environments come from a scratch .devkit/config.json. Never
invokes a real CLI, and asserts secret values never appear in argv (only on
stdin, or in a mode-0600 temp file for AWS).

Pure subprocess/bash tests against the library portion of template.sh (the
lines before the "STAGES:" marker), so a test never runs the file's own
example stages.
"""

from __future__ import annotations

import json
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


_FAKE_FORGE = """#!/usr/bin/env bash
# Records argv (never the piped value) and the piped stdin separately.
echo "$@" >> "$FORGE_ARGV_LOG"
cat > "$FORGE_STDIN_LOG"
[[ "${FORGE_FAILS:-0}" == "1" ]] && exit 1
exit 0
"""

LIB_DIR = REPO_ROOT / "harness" / "common" / "lib"


def _write_environments(tmp_path: Path, environments: list) -> None:
    (tmp_path / ".devkit").mkdir(exist_ok=True)
    (tmp_path / ".devkit" / "config.json").write_text(json.dumps({"environments": environments}))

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
    forge = bin_dir / "fake-forge"
    aws = bin_dir / "aws"
    forge.write_text(_FAKE_FORGE)
    aws.write_text(_FAKE_AWS)
    forge.chmod(0o755)
    aws.chmod(0o755)
    return bin_dir


def _run_lib_script(tmp_path: Path, env: dict, body: str) -> subprocess.CompletedProcess:
    lib = _library_only(tmp_path)
    script = tmp_path / "run.sh"
    script.write_text(f"set -euo pipefail\nsource {lib}\n{body}\n")
    full_env = {**os.environ, "AGENT_DEVKIT_LIB": str(LIB_DIR), **env}
    return subprocess.run(
        ["bash", str(script)],
        capture_output=True,
        text=True,
        check=False,
        env=full_env,
        cwd=tmp_path,
    )


def _forge_env(tmp_path: Path, bin_dir: Path, **extra: str) -> dict:
    return {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "DEVKIT_FORGE": str(bin_dir / "fake-forge"),
        "FORGE_ARGV_LOG": str(tmp_path / "argv.log"),
        "FORGE_STDIN_LOG": str(tmp_path / "stdin.log"),
        **extra,
    }


@pytest.mark.unit
def test_set_ci_var_never_puts_value_in_argv(tmp_path: Path) -> None:
    bin_dir = _make_fake_bin(tmp_path)
    secret = "super-secret-value-123"

    result = _run_lib_script(
        tmp_path,
        _forge_env(tmp_path, bin_dir),
        f'set_ci_var MY_VAR "{secret}" staging 1\necho "SKIPPED=${{#SKIPPED[@]}}"',
    )

    assert result.returncode == 0, result.stdout + result.stderr
    argv = (tmp_path / "argv.log").read_text()
    assert secret not in argv, "secret leaked into the forge adapter argv"
    assert secret in (tmp_path / "stdin.log").read_text(), "value must reach the adapter via stdin"
    assert "ci-var set MY_VAR --scope staging --masked" in argv
    assert "SKIPPED=0" in result.stdout


@pytest.mark.unit
def test_set_ci_var_records_failure_in_skipped(tmp_path: Path) -> None:
    bin_dir = _make_fake_bin(tmp_path)

    result = _run_lib_script(
        tmp_path,
        _forge_env(tmp_path, bin_dir, FORGE_FAILS="1"),
        'set_ci_var MY_VAR "hunter2hunter2" "*" 0\necho "WRITTEN=${#WRITTEN_CI[@]} SKIPPED=${#SKIPPED[@]}"',
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "WRITTEN=0 SKIPPED=1" in result.stdout


@pytest.mark.unit
def test_set_ci_var_protected_environment_requires_typed_confirmation(tmp_path: Path) -> None:
    """A protected-scope call must gate on require_env_scope; declining records
    SKIPPED and does not call the forge at all."""
    bin_dir = _make_fake_bin(tmp_path)
    _write_environments(tmp_path, ["staging", {"name": "live", "protected": True}])
    (tmp_path / "argv.log").touch()

    lib = _library_only(tmp_path)
    script = tmp_path / "run2.sh"
    script.write_text(
        f"set -euo pipefail\nsource {lib}\n"
        'set_ci_var MY_VAR "value" live 0\necho "SKIPPED=${#SKIPPED[@]}"\n'
    )
    run = subprocess.run(
        ["bash", str(script)],
        input="nope\n",
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "AGENT_DEVKIT_LIB": str(LIB_DIR), **_forge_env(tmp_path, bin_dir)},
        cwd=tmp_path,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "SKIPPED=0" not in run.stdout
    assert (tmp_path / "argv.log").read_text() == "", "the forge must never be called when confirmation is declined"


@pytest.mark.unit
def test_require_env_scope_accepts_any_scope_without_configured_environments(tmp_path: Path) -> None:
    result = _run_lib_script(tmp_path, {}, "if require_env_scope anything; then echo OK_SCOPE; fi")
    assert "OK_SCOPE" in result.stdout


@pytest.mark.unit
def test_require_env_scope_rejects_scope_outside_configured_list(tmp_path: Path) -> None:
    _write_environments(tmp_path, ["dev", "staging"])
    result = _run_lib_script(
        tmp_path, {}, 'if require_env_scope typo; then echo RAN; fi\necho "SKIPPED=${#SKIPPED[@]}"'
    )
    assert "RAN" not in result.stdout and "SKIPPED=1" in result.stdout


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
    _write_environments(tmp_path, [{"name": "prod", "protected": True}])
    script.write_text(
        f"set -euo pipefail\nsource {lib}\n"
        'set_aws_ssm /web/prod/MY_PARAM "value" example-prod\necho "SKIPPED=${#SKIPPED[@]}"\n'
    )
    full_env = {
        **os.environ,
        "AGENT_DEVKIT_LIB": str(LIB_DIR),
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
    """A declined protected-environment confirmation, used correctly inside an
    `if`, must skip only that stage - the rest of the script (under `set -e`)
    keeps running."""
    _write_environments(tmp_path, [{"name": "prod", "protected": True}])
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
        ["bash", str(script)], input="nope\n", capture_output=True, text=True, check=False, cwd=tmp_path,
        env={**os.environ, "AGENT_DEVKIT_LIB": str(LIB_DIR)},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "STAGE_RAN" not in result.stdout
    assert "AFTER_STAGE" in result.stdout, "declining must not abort the rest of the script"
    assert "SKIPPED=1" in result.stdout
