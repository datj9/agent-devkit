"""Tests for the /ci-variables helper (backup -> plan -> apply -> verify).

Driven against the GitLab backend of the forge adapter: `glab` is replaced by
a fake on PATH that serves an in-memory variables store, and the tests run in a
scratch repo whose origin is on a GitLab host (auto-detected, no config). The
other backends' CI variable calls are unit-tested in test_forge_*.py.
"""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "harness"
    / "common"
    / "skills"
    / "ci-variables"
    / "scripts"
    / "ci_variables.py"
)
sys.path.insert(0, str(SCRIPT.parent))
import ci_variables

FAKE_GLAB = r"""#!/usr/bin/env python3
import json, os, sys
from urllib.parse import unquote, urlparse, parse_qs

state_path = os.environ["FAKE_GLAB_STATE"]
state = json.load(open(state_path))
argv = sys.argv[1:]
method = argv[argv.index("--method") + 1]
url = next(a for a in argv if a.startswith("projects"))
body = json.load(open(argv[argv.index("--input") + 1])) if "--input" in argv else None
with open(os.environ["FAKE_GLAB_LOG"], "a") as log:
    log.write(json.dumps({"method": method, "url": url}) + "\n")

if url.startswith("projects?search="):
    print(json.dumps(state["projects"])); sys.exit(0)
parsed = urlparse(url)
parts = parsed.path.split("/")
scope = parse_qs(parsed.query).get("filter[environment_scope]", [None])[0]
variables = state["variables"]
if method == "GET":
    print(json.dumps(variables)); sys.exit(0)
fail_on = os.environ.get("FAKE_GLAB_FAIL_ON")
if fail_on:
    with open(os.environ["FAKE_GLAB_LOG"]) as log:
        write_count = sum(1 for line in log if json.loads(line)["method"] != "GET")
    if write_count == int(fail_on):
        print("500 Internal Server Error", file=sys.stderr); sys.exit(1)
if method == "POST":
    variables.append(body)
else:
    key = unquote(parts[3])
    match = [v for v in variables if v["key"] == key and v["environment_scope"] == scope]
    if not match:
        print("404 Variable Not Found", file=sys.stderr); sys.exit(1)
    if method == "PUT":
        match[0]["value"] = body["value"]
    else:
        variables.remove(match[0])
json.dump(state, open(state_path, "w"))
print("{}")
"""

DEPLOY_CONFIG = "STAGE=$CI_ENVIRONMENT_NAME\nCOMPRESS_FILES_QUEUE_NAME={scope}-janus-compress-documents\nAPI_TOKEN=s3cr3t\n"
SCOPES = ["dev", "test", "uat", "prod"]


def file_variable(scope: str) -> dict:
    return {
        "key": "DEPLOY_CONFIG",
        "value": DEPLOY_CONFIG.format(scope=scope),
        "environment_scope": scope,
        "variable_type": "file",
        "protected": False,
        "masked": False,
        "raw": False,
        "description": None,
    }


@pytest.fixture
def gitlab(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "glab"
    fake.write_text(FAKE_GLAB)
    fake.chmod(0o755)
    state_path = tmp_path / "state.json"
    state = {
        "projects": [{"path": "billing", "path_with_namespace": "acme/billing"}],
        "variables": [file_variable(s) for s in SCOPES],
    }
    state_path.write_text(json.dumps(state))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_GLAB_STATE", str(state_path))
    monkeypatch.setenv("FAKE_GLAB_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setenv("CI_VARIABLES_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv("GITLAB_HOST", raising=False)
    repo = tmp_path / "checkout"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "remote", "add", "origin", "git@gitlab.example.com:acme/web.git"],
        check=True,
    )
    monkeypatch.chdir(repo)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)

    class Store:
        def variables(self):
            return json.loads(state_path.read_text())["variables"]

        def value(self, key, scope):
            return next(
                (
                    v["value"]
                    for v in self.variables()
                    if v["key"] == key and v["environment_scope"] == scope
                ),
                None,
            )

        def set_value(self, key, scope, value):
            data = json.loads(state_path.read_text())
            next(
                v
                for v in data["variables"]
                if v["key"] == key and v["environment_scope"] == scope
            )["value"] = value
            state_path.write_text(json.dumps(data))

        def add_variable(self, variable):
            data = json.loads(state_path.read_text())
            data["variables"].append(variable)
            state_path.write_text(json.dumps(data))

        def add_env_variable(self, key, scope, value, is_masked=False):
            store_state = json.loads(state_path.read_text())
            store_state["variables"].append(
                {
                    **file_variable(scope),
                    "key": key,
                    "value": value,
                    "variable_type": "env_var",
                    "masked": is_masked,
                }
            )
            state_path.write_text(json.dumps(store_state))

        def writes(self):
            log = tmp_path / "calls.log"
            calls = (
                [json.loads(line) for line in log.read_text().splitlines()]
                if log.exists()
                else []
            )
            return [c for c in calls if c["method"] != "GET"]

    return Store()


def run_plan(capsys, *extra):
    assert ci_variables.main(["plan", *extra]) == 0
    output = capsys.readouterr().out
    plan_path = next(
        line.split()[1] for line in output.splitlines() if line.startswith("Plan:")
    )
    return plan_path, output


@pytest.mark.integration
def test_plan_update_entry_writes_private_backup_and_no_gitlab_writes(gitlab, capsys):
    plan_path, output = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "COMPRESS_FILES_QUEUE_NAME",
        "--value",
        "${env}-janus-api-compress-documents",
        "--scope",
        "dev",
        "--scope",
        "test",
    )

    plan = json.loads(Path(plan_path).read_text())
    assert plan["project"] == "acme/billing"
    assert [t["scope"] for t in plan["targets"]] == ["dev", "test"]
    assert (
        "COMPRESS_FILES_QUEUE_NAME=test-janus-api-compress-documents"
        in plan["targets"][1]["after"]
    )
    backup = Path(plan["backup"])
    assert len(json.loads(backup.read_text())["variables"]) == 4
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert "Untouched scopes: prod, uat" in output
    assert gitlab.writes() == []


@pytest.mark.integration
def test_apply_update_changes_only_target_scopes_and_verifies(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "acme/billing",
        "--entry",
        "COMPRESS_FILES_QUEUE_NAME",
        "--value",
        "${env}-janus-api-compress-documents",
        "--scope",
        "dev",
    )

    assert ci_variables.main(["apply", plan_path]) == 0

    assert "Verify: PASS" in capsys.readouterr().out
    assert gitlab.value("DEPLOY_CONFIG", "dev") == (
        "STAGE=$CI_ENVIRONMENT_NAME\nCOMPRESS_FILES_QUEUE_NAME=dev-janus-api-compress-documents\nAPI_TOKEN=s3cr3t\n"
    )
    assert gitlab.value("DEPLOY_CONFIG", "prod") == DEPLOY_CONFIG.format(scope="prod")


@pytest.mark.integration
def test_add_entry_appends_line_and_delete_entry_removes_it(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "add",
        "--project",
        "billing",
        "--entry",
        "NEW_FLAG",
        "--value",
        "on",
        "--scope",
        "uat",
    )
    assert ci_variables.main(["apply", plan_path]) == 0
    assert gitlab.value("DEPLOY_CONFIG", "uat").endswith(
        "API_TOKEN=s3cr3t\nNEW_FLAG=on\n"
    )

    plan_path, _ = run_plan(
        capsys,
        "delete",
        "--project",
        "billing",
        "--entry",
        "NEW_FLAG",
        "--scope",
        "uat",
    )
    assert ci_variables.main(["apply", plan_path]) == 0
    assert gitlab.value("DEPLOY_CONFIG", "uat") == DEPLOY_CONFIG.format(scope="uat")


@pytest.mark.integration
@pytest.mark.parametrize(
    "operation, entry, message",
    [
        ("add", "STAGE", "already exists"),
        ("update", "MISSING", "not found"),
        ("delete", "MISSING", "not found"),
    ],
)
def test_plan_rejects_add_existing_and_update_or_delete_missing(
    gitlab, capsys, operation, entry, message
):
    extra = ["--value", "x"] if operation != "delete" else []
    assert (
        ci_variables.main(
            ["plan", operation, "--project", "billing", "--entry", entry, *extra]
        )
        == 2
    )
    assert message in capsys.readouterr().err


@pytest.mark.integration
def test_plan_redacts_secret_looking_old_values(gitlab, capsys):
    _, output = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "API_TOKEN",
        "--value",
        "rotated",
    )
    assert "s3cr3t" not in output
    assert "<redacted, 6 chars>" in output


@pytest.mark.integration
def test_apply_aborts_when_live_value_drifted_after_plan(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "STAGE",
        "--value",
        "dev",
        "--scope",
        "dev",
    )
    gitlab.set_value("DEPLOY_CONFIG", "dev", "STAGE=changed-by-someone\n")

    assert ci_variables.main(["apply", plan_path]) == 2

    assert "live value changed" in capsys.readouterr().err
    assert gitlab.writes() == []


@pytest.mark.integration
def test_apply_aborts_when_untouched_scope_drifted_after_plan(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "STAGE",
        "--value",
        "dev",
        "--scope",
        "dev",
    )
    gitlab.set_value("DEPLOY_CONFIG", "prod", "STAGE=teammate-change\n")

    assert ci_variables.main(["apply", plan_path]) == 2

    error_output = capsys.readouterr().err
    assert "live value changed" in error_output and "prod" in error_output
    assert gitlab.writes() == []


@pytest.mark.integration
def test_apply_aborts_when_scope_appeared_after_plan(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "STAGE",
        "--value",
        "dev",
        "--scope",
        "dev",
    )
    gitlab.add_variable(file_variable("qc"))

    assert ci_variables.main(["apply", plan_path]) == 2

    assert "qc" in capsys.readouterr().err
    assert gitlab.writes() == []


@pytest.mark.integration
def test_verify_restore_hint_scopes_only_targeted_scopes(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "STAGE",
        "--value",
        "x",
        "--scope",
        "test",
        "--scope",
        "uat",
    )
    assert ci_variables.main(["apply", plan_path]) == 0
    capsys.readouterr()
    gitlab.set_value("DEPLOY_CONFIG", "prod", "STAGE=teammate-change\n")

    assert ci_variables.main(["verify", plan_path]) == 1

    output = capsys.readouterr().out
    backup = json.loads(Path(plan_path).read_text())["backup"]
    assert f"restore {backup} --scope test --scope uat" in output
    assert "--scope prod" not in output


@pytest.mark.integration
def test_apply_failure_on_second_write_prints_scoped_restore(
    gitlab, capsys, monkeypatch
):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "STAGE",
        "--value",
        "x",
        "--scope",
        "test",
        "--scope",
        "uat",
    )
    monkeypatch.setenv("FAKE_GLAB_FAIL_ON", "2")

    assert ci_variables.main(["apply", plan_path]) == 2

    captured = capsys.readouterr()
    backup = json.loads(Path(plan_path).read_text())["backup"]
    assert "Written before failure: test" in captured.out
    assert f"restore {backup} --scope test --scope uat" in captured.out
    assert "500 Internal Server Error" in captured.err
    assert gitlab.value("DEPLOY_CONFIG", "test") != DEPLOY_CONFIG.format(scope="test")
    assert gitlab.value("DEPLOY_CONFIG", "uat") == DEPLOY_CONFIG.format(scope="uat")


@pytest.mark.integration
def test_variable_mode_add_update_delete_and_restore(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "add",
        "--project",
        "billing",
        "--key",
        "FEATURE_X",
        "--value",
        "1",
        "--scope",
        "dev",
    )
    assert ci_variables.main(["apply", plan_path]) == 0
    assert gitlab.value("FEATURE_X", "dev") == "1"

    plan_path, _ = run_plan(
        capsys, "update", "--project", "billing", "--key", "FEATURE_X", "--value", "2"
    )
    assert ci_variables.main(["apply", plan_path]) == 0
    assert gitlab.value("FEATURE_X", "dev") == "2"

    plan_path, _ = run_plan(
        capsys, "delete", "--project", "billing", "--key", "FEATURE_X"
    )
    assert ci_variables.main(["apply", plan_path]) == 0
    assert gitlab.value("FEATURE_X", "dev") is None

    backup = json.loads(Path(plan_path).read_text())["backup"]
    assert ci_variables.main(["restore", backup]) == 0
    assert gitlab.value("FEATURE_X", "dev") == "2"


@pytest.mark.integration
def test_variable_mode_add_requires_scope(gitlab, capsys):
    assert (
        ci_variables.main(
            [
                "plan",
                "add",
                "--project",
                "billing",
                "--key",
                "FEATURE_X",
                "--value",
                "1",
            ]
        )
        == 2
    )
    assert "needs at least one --scope" in capsys.readouterr().err


@pytest.mark.integration
def test_restore_puts_changed_scope_back(gitlab, capsys):
    plan_path, _ = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--entry",
        "STAGE",
        "--value",
        "x",
        "--scope",
        "test",
    )
    assert ci_variables.main(["apply", plan_path]) == 0

    backup = json.loads(Path(plan_path).read_text())["backup"]
    assert ci_variables.main(["restore", backup, "--scope", "test"]) == 0
    assert gitlab.value("DEPLOY_CONFIG", "test") == DEPLOY_CONFIG.format(scope="test")


@pytest.mark.integration
def test_plan_skips_scopes_already_at_target_value(gitlab, capsys):
    value = "test-janus-compress-documents"
    assert (
        ci_variables.main(
            [
                "plan",
                "update",
                "--project",
                "billing",
                "--entry",
                "COMPRESS_FILES_QUEUE_NAME",
                "--value",
                value,
                "--scope",
                "test",
            ]
        )
        == 2
    )
    assert "nothing to change" in capsys.readouterr().err


@pytest.mark.unit
def test_edit_entry_preserves_other_lines_and_missing_trailing_newline():
    assert (
        ci_variables.edit_entry("A=1\n# note\nB=2", "update", "B", "3")
        == "A=1\n# note\nB=3"
    )


@pytest.mark.unit
def test_edit_entry_update_keeps_crlf_line_endings():
    assert (
        ci_variables.edit_entry("A=1\r\nB=2\r\n", "update", "B", "3")
        == "A=1\r\nB=3\r\n"
    )


@pytest.mark.unit
def test_edit_entry_add_keeps_crlf_line_endings():
    assert (
        ci_variables.edit_entry("A=1\r\nB=2\r\n", "add", "C", "3")
        == "A=1\r\nB=2\r\nC=3\r\n"
    )


@pytest.mark.unit
def test_edit_entry_delete_keeps_crlf_line_endings():
    assert (
        ci_variables.edit_entry("A=1\r\nB=2\r\nC=3", "delete", "B", None)
        == "A=1\r\nC=3"
    )


@pytest.mark.unit
def test_entry_value_on_crlf_file_has_no_trailing_carriage_return():
    assert ci_variables.entry_value("A=1\r\nB=2\r\n", "A") == "1"
    assert ci_variables.entry_value("A=1\r\nB=2", "B") == "2"


@pytest.mark.unit
def test_parse_json_pages_merges_paginated_arrays():
    assert ci_variables.parse_json_pages('[{"a":1}]\n[{"a":2}]') == [{"a": 1}, {"a": 2}]


@pytest.mark.integration
def test_script_runs_as_cli(gitlab):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0 and "plan" in result.stdout


MASKED_OLD_URL = "https://abc:hunter2@sentry.example.com/1"
MASKED_NEW_URL = "https://abc:rotated9@sentry.example.com/1"


@pytest.mark.integration
@pytest.mark.parametrize(
    "operation, extra",
    [("update", ["--value", MASKED_NEW_URL]), ("delete", [])],
)
def test_plan_never_prints_masked_variable_values(gitlab, capsys, operation, extra):
    gitlab.add_env_variable("SENTRY_ENDPOINT", "dev", MASKED_OLD_URL, is_masked=True)

    plan_path, output = run_plan(
        capsys, operation, "--project", "billing", "--key", "SENTRY_ENDPOINT", *extra
    )

    assert "hunter2" not in output
    assert "rotated9" not in output
    assert f"<redacted, {len(MASKED_OLD_URL)} chars>" in output
    plan = json.loads(Path(plan_path).read_text())
    assert plan["targets"][0]["masked"] is True


@pytest.mark.integration
def test_plan_redacts_masked_parent_file_variable_entries(gitlab, capsys):
    gitlab.add_env_variable("MASKED_CONFIG", "dev", "SENTRY_HOST=hidden-host\n", True)

    _, output = run_plan(
        capsys,
        "update",
        "--project",
        "billing",
        "--key",
        "MASKED_CONFIG",
        "--entry",
        "SENTRY_HOST",
        "--value",
        "new-hidden-host",
    )

    assert "hidden-host" not in output


@pytest.mark.integration
@pytest.mark.parametrize(
    "variable_name, old_value",
    [
        ("DB_PASS", "plainpass1"),
        ("REDIS_PASS", "plainpass2"),
        ("BASIC_AUTH", "plainpass3"),
        ("MONGO_URI", "mongodb+srv://cluster.example.com"),
        ("REDIS_CONN", "redis.example.com:6379"),
        ("CALLBACK_ENDPOINT", "redis://:plainpass4@cache.example.com:6379"),
    ],
)
def test_plan_redacts_secret_names_and_credential_urls(
    gitlab, capsys, variable_name, old_value
):
    gitlab.add_env_variable(variable_name, "dev", old_value)

    _, output = run_plan(
        capsys, "delete", "--project", "billing", "--key", variable_name
    )

    assert old_value not in output
    assert f"<redacted, {len(old_value)} chars>" in output


@pytest.mark.integration
def test_plan_entry_on_hidden_value_exits_cleanly(gitlab, capsys):
    gitlab.set_value("DEPLOY_CONFIG", "dev", None)

    exit_code = ci_variables.main(
        [
            "plan",
            "update",
            "--project",
            "billing",
            "--entry",
            "STAGE",
            "--value",
            "dev",
            "--scope",
            "dev",
        ]
    )

    assert exit_code == 2
    assert "value is hidden in scope 'dev'" in capsys.readouterr().err


@pytest.mark.integration
def test_plan_and_apply_on_github_go_through_the_adapter(tmp_path, monkeypatch, capsys):
    from forge.github import GitHubForge

    from .forge_fakes import FakeCli

    store = {"*": "old"}

    def list_vars(call):
        return {"variables": [{"name": "FEATURE", "value": store["*"]}]}

    def patch_var(call):
        store["*"] = call["body"]["value"]
        return {}

    cli = FakeCli({
        "GET repos/acme/app/environments": {"environments": []},
        "GET repos/acme/app/actions/variables": list_vars,
        "GET repos/acme/app/actions/secrets": {"secrets": []},
        "PATCH repos/acme/app/actions/variables/FEATURE": patch_var,
    })
    monkeypatch.setattr(ci_variables, "get_forge", lambda name, host: GitHubForge(host=host, cli=cli))
    monkeypatch.setenv("CI_VARIABLES_BACKUP_DIR", str(tmp_path / "backups"))

    assert ci_variables.main([
        "--forge", "github", "--host", "github.com", "plan", "update",
        "--project", "acme/app", "--key", "FEATURE", "--value", "new",
    ]) == 0
    plan_path = next(line.split()[1] for line in capsys.readouterr().out.splitlines() if line.startswith("Plan:"))
    assert json.loads(Path(plan_path).read_text())["forge"] == "github"
    assert ci_variables.main(["apply", plan_path]) == 0
    assert store["*"] == "new"
    assert "Verify: PASS" in capsys.readouterr().out
