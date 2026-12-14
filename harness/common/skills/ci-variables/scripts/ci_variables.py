#!/usr/bin/env python3
"""Backup -> plan -> apply -> verify for GitLab CI/CD variables.

Two targets:
  * entry mode (--entry NAME): one NAME=VALUE line inside a dotenv-style
    file variable such as DEPLOY_CONFIG, edited per environment scope.
  * variable mode (no --entry): the CI variable itself, per scope.

Operations: add | update | delete. `plan` always writes a backup first; nothing
is written to GitLab until `apply` runs on a plan the engineer reviewed.
Values never reach stdout except the new value the engineer supplied and old
values whose name does not look secret. Masked variables and values carrying
URL credentials are always redacted, old and new.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

DEFAULT_HOST = "gitlab.com"
SCOPE_PLACEHOLDER = "${env}"
SECRET_NAME = re.compile(
    r"(?i)(TOKEN|SECRET|PASS|AUTH|PRIVATE|CREDENTIAL|_KEY$|^KEY$|API_KEY|DSN|CONN|_URI$|_URL$)"
)
# user:password@ (or :password@) inside any URL, whatever the variable is called.
CREDENTIAL_URL = re.compile(r"://[^@/\s]+@")
ENTRY_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
POST_ATTRIBUTES = ("variable_type", "protected", "masked", "raw", "description")


class CiVariableError(Exception):
    pass


# --- GitLab access ---------------------------------------------------------


def glab(
    host: str, method: str, url: str, body: dict | None = None, paginate: bool = False
) -> object:
    command = ["glab", "api", "--hostname", host, "-X", method, url]
    if paginate:
        command.append("--paginate")
    body_path = None
    if body is not None:
        handle, body_path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(handle, "w") as body_file:
            json.dump(body, body_file)
        command += ["--input", body_path, "-H", "Content-Type: application/json"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    finally:
        if body_path:
            os.unlink(body_path)
    if result.returncode != 0:
        # stderr can echo the request; keep only the first line.
        first_line = (result.stderr or result.stdout).strip().splitlines()[:1]
        raise CiVariableError(
            f"glab {method} {url.split('?')[0]} failed: {' '.join(first_line)}"
        )
    return parse_json_pages(result.stdout) if result.stdout.strip() else None


def parse_json_pages(text: str) -> object:
    """--paginate concatenates one JSON array per page; merge them."""
    decoder = json.JSONDecoder()
    pages, position = [], 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        page, position = decoder.raw_decode(text, position)
        pages.append(page)
    if len(pages) == 1:
        return pages[0]
    return [item for page in pages for item in page]


def resolve_project(host: str, project: str) -> str:
    if "/" in project:
        return project
    candidates = (
        glab(host, "GET", f"projects?search={quote(project)}&simple=true&per_page=50")
        or []
    )
    matches = [
        c["path_with_namespace"]
        for c in candidates
        if c["path"].lower() == project.lower()
    ]
    if len(matches) != 1:
        raise CiVariableError(
            f"project '{project}' matched {matches or 'nothing'}; pass the full path"
        )
    return matches[0]


def variables_url(
    project_path: str, key: str | None = None, scope: str | None = None
) -> str:
    url = f"projects/{quote(project_path, safe='')}/variables"
    if key:
        url += f"/{quote(key, safe='')}"
    if scope is not None:
        url += f"?filter%5Benvironment_scope%5D={quote(scope, safe='')}"
    return url


def fetch_key(host: str, project_path: str, key: str) -> dict[str, dict]:
    variables = (
        glab(host, "GET", variables_url(project_path) + "?per_page=100", paginate=True)
        or []
    )
    return {v["environment_scope"]: v for v in variables if v["key"] == key}


# --- dotenv entries --------------------------------------------------------


def find_entry(lines: list[str], name: str) -> int | None:
    indexes = [
        i
        for i, line in enumerate(lines)
        if line.split("=", 1)[0].strip() == name and "=" in line
    ]
    if len(indexes) > 1:
        raise CiVariableError(
            f"entry {name} appears {len(indexes)} times; fix the file by hand"
        )
    return indexes[0] if indexes else None


def line_ending(value: str) -> str:
    return "\r\n" if "\r\n" in value else "\n"


def edit_entry(value: str, operation: str, name: str, new_value: str | None) -> str:
    newline = line_ending(value)
    has_trailing_newline = value.endswith(newline)
    lines = value.split(newline)[:-1] if has_trailing_newline else value.split(newline)
    index = find_entry(lines, name)
    if operation == "add" and index is not None:
        raise CiVariableError(f"entry {name} already exists; use update")
    if operation in ("update", "delete") and index is None:
        raise CiVariableError(f"entry {name} not found; use add")
    if operation == "add":
        edited = [*lines, f"{name}={new_value}"]
    elif operation == "update":
        edited = [*lines[:index], f"{name}={new_value}", *lines[index + 1 :]]
    else:
        edited = [*lines[:index], *lines[index + 1 :]]
    return newline.join(edited) + (newline if has_trailing_newline else "")


def entry_value(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    lines = value.split(line_ending(value))
    index = find_entry(lines, name)
    return None if index is None else lines[index].split("=", 1)[1]


# --- backup + plan ---------------------------------------------------------


def backup_dir(project_path: str) -> Path:
    root = Path(
        os.environ.get("CI_VARIABLES_BACKUP_DIR", Path.home() / ".agent-devkit-backups")
    )
    directory = root / project_path.replace("/", "__")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory


def write_private(path: Path, payload: object) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        json.dump(payload, handle, indent=2)


def select_scopes(
    existing: dict[str, dict], requested: list[str] | None, args: argparse.Namespace
) -> list[str]:
    if requested:
        return requested
    if args.entry is None and args.operation == "add":
        raise CiVariableError("adding a variable needs at least one --scope")
    if not existing:
        raise CiVariableError(f"{args.key} does not exist in any scope")
    return sorted(existing)


def plan_target(scope: str, current: dict | None, args: argparse.Namespace) -> dict:
    new_value = (
        args.value.replace(SCOPE_PLACEHOLDER, scope) if args.value is not None else None
    )
    if args.entry is not None:
        if current is None:
            raise CiVariableError(f"{args.key} does not exist in scope '{scope}'")
        if current.get("value") is None:
            raise CiVariableError(
                f"{args.key} value is hidden in scope '{scope}'; cannot edit entries"
            )
        after = edit_entry(current["value"], args.operation, args.entry, new_value)
        return {
            "scope": scope,
            "method": "PUT",
            "before": current["value"],
            "after": after,
            "masked": bool(current.get("masked")),
        }
    if args.operation == "add":
        if current is not None:
            raise CiVariableError(
                f"{args.key} already exists in scope '{scope}'; use update"
            )
        attributes = {
            "variable_type": args.variable_type,
            "protected": args.protected,
            "masked": args.masked,
        }
        return {
            "scope": scope,
            "method": "POST",
            "before": None,
            "after": new_value,
            "masked": bool(args.masked),
            "attributes": attributes,
        }
    if current is None:
        raise CiVariableError(f"{args.key} does not exist in scope '{scope}'")
    if args.operation == "update":
        return {
            "scope": scope,
            "method": "PUT",
            "before": current["value"],
            "after": new_value,
            "masked": bool(current.get("masked")),
        }
    return {
        "scope": scope,
        "method": "DELETE",
        "before": current["value"],
        "after": None,
        "masked": bool(current.get("masked")),
    }


def command_plan(args: argparse.Namespace) -> int:
    if args.operation in ("add", "update") and args.value is None:
        raise CiVariableError(f"{args.operation} needs --value")
    if args.entry is not None and not ENTRY_NAME.match(args.entry):
        raise CiVariableError(f"invalid entry name: {args.entry}")
    project_path = resolve_project(args.host, args.project)
    existing = fetch_key(args.host, project_path, args.key)
    planned = [
        plan_target(s, existing.get(s), args)
        for s in select_scopes(existing, args.scope, args)
    ]
    targets = [t for t in planned if t["before"] != t["after"]]
    if not targets:
        raise CiVariableError(
            "every selected scope already has that value; nothing to change"
        )

    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    directory = backup_dir(project_path)
    backup_path = directory / f"{args.key}-{stamp}.backup.json"
    write_private(
        backup_path,
        {
            "host": args.host,
            "project": project_path,
            "key": args.key,
            "variables": list(existing.values()),
        },
    )
    plan_path = directory / f"{args.key}-{stamp}.plan.json"
    plan = {
        "host": args.host,
        "project": project_path,
        "key": args.key,
        "entry": args.entry,
        "operation": args.operation,
        "backup": str(backup_path),
        "targets": targets,
    }
    write_private(plan_path, plan)

    print(f"Backup: {backup_path} ({len(existing)} scope(s), mode 600)")
    print(f"Plan:   {plan_path}")
    print(
        f"Change: {args.operation} {args.key}{'.' + args.entry if args.entry else ''} in {project_path}"
    )
    for target in targets:
        print(render_target(plan, target))
    untouched = sorted(set(existing) - {t["scope"] for t in targets})
    print(f"Untouched scopes: {', '.join(untouched) or 'none'}")
    return 0


def display(name: str, value: str | None, is_masked: bool = False) -> str:
    if value is None:
        return "(absent)"
    if is_masked or SECRET_NAME.search(name) or CREDENTIAL_URL.search(value):
        return f"<redacted, {len(value)} chars>"
    return value


def render_target(plan: dict, target: dict) -> str:
    name = plan["entry"] or plan["key"]
    if plan["entry"]:
        before, after = (
            entry_value(target["before"], name),
            entry_value(target["after"], name),
        )
    else:
        before, after = target["before"], target["after"]
    is_masked = bool(target.get("masked"))
    # The engineer supplied the new value, so it is shown unless GitLab masks the
    # variable or the value carries URL credentials.
    shows_new_value = (
        after is not None and not is_masked and not CREDENTIAL_URL.search(after)
    )
    shown_after = after if shows_new_value else display(name, after, is_masked)
    shown_before = display(name, before, is_masked)
    return f"  [{target['scope']}] {target['method']}\n    - {name}={shown_before}\n    + {name}={shown_after}"


# --- apply + verify + restore ----------------------------------------------


def load_plan(path: str) -> dict:
    return json.loads(Path(path).read_text())


def write_target(
    plan: dict,
    scope: str,
    method: str,
    value: str | None,
    attributes: dict | None = None,
) -> None:
    host, project, key = plan["host"], plan["project"], plan["key"]
    if method == "POST":
        body = {
            "key": key,
            "value": value,
            "environment_scope": scope,
            **(attributes or {}),
        }
        glab(host, "POST", variables_url(project), body)
    elif method == "PUT":
        glab(host, "PUT", variables_url(project, key, scope), {"value": value})
    else:
        glab(host, "DELETE", variables_url(project, key, scope))


def load_backup(plan: dict) -> dict:
    return json.loads(Path(plan["backup"]).read_text())


def drifted_scopes(backup: dict, live: dict[str, dict]) -> list[str]:
    """Scopes whose live value differs from the backup, incl. appeared/vanished."""
    original = {v["environment_scope"]: v["value"] for v in backup["variables"]}
    return sorted(
        scope
        for scope in set(original) | set(live)
        if (live.get(scope) or {}).get("value") != original.get(scope)
    )


def restore_command(plan: dict) -> str:
    scope_flags = " ".join(f"--scope {t['scope']}" for t in plan["targets"])
    return f"restore {plan['backup']} {scope_flags}"


def command_apply(args: argparse.Namespace) -> int:
    plan = load_plan(args.plan)
    live = fetch_key(plan["host"], plan["project"], plan["key"])
    drifted = drifted_scopes(load_backup(plan), live)
    if drifted:
        raise CiVariableError(
            f"live value changed since the plan in: {', '.join(drifted)}; re-run plan"
        )
    written_scopes: list[str] = []
    try:
        for target in plan["targets"]:
            write_target(
                plan,
                target["scope"],
                target["method"],
                target["after"],
                target.get("attributes"),
            )
            written_scopes.append(target["scope"])
            print(f"  [{target['scope']}] {target['method']} done")
    except CiVariableError:
        print(f"Written before failure: {', '.join(written_scopes) or 'none'}")
        verify(plan)
        print(f"Recover with: {restore_command(plan)}")
        raise
    return verify(plan)


def verify(plan: dict) -> int:
    backup = load_backup(plan)
    expected = {v["environment_scope"]: v["value"] for v in backup["variables"]}
    expected.update({t["scope"]: t["after"] for t in plan["targets"]})
    live = fetch_key(plan["host"], plan["project"], plan["key"])
    targeted = {t["scope"] for t in plan["targets"]}
    mismatches = 0
    for scope in sorted(set(expected) | set(live)):
        actual = (live.get(scope) or {}).get("value")
        is_match = actual == expected.get(scope)
        mismatches += 0 if is_match else 1
        role = "changed" if scope in targeted else "untouched"
        print(f"  [{scope}] {'MATCH' if is_match else 'MISMATCH'} ({role})")
    print(
        "Verify: PASS"
        if mismatches == 0
        else f"Verify: FAIL ({mismatches} scope(s)) - restore with: {restore_command(plan)}"
    )
    return 0 if mismatches == 0 else 1


def command_verify(args: argparse.Namespace) -> int:
    return verify(load_plan(args.plan))


def command_restore(args: argparse.Namespace) -> int:
    backup = json.loads(Path(args.backup).read_text())
    host, project, key = backup["host"], backup["project"], backup["key"]
    original = {v["environment_scope"]: v for v in backup["variables"]}
    live = fetch_key(host, project, key)
    scopes = args.scope or sorted(set(original) | set(live))
    plan = {"host": host, "project": project, "key": key}
    for scope in scopes:
        before, now = original.get(scope), live.get(scope)
        if before is None and now is not None:
            write_target(plan, scope, "DELETE", None)
        elif before is not None and now is None:
            write_target(
                plan,
                scope,
                "POST",
                before["value"],
                {a: before[a] for a in POST_ATTRIBUTES if a in before},
            )
        elif before is not None and now["value"] != before["value"]:
            write_target(plan, scope, "PUT", before["value"])
        else:
            continue
        print(f"  [{scope}] restored")
    restored = fetch_key(host, project, key)
    failed = [
        s
        for s in scopes
        if (restored.get(s) or {}).get("value") != (original.get(s) or {}).get("value")
    ]
    print("Restore: PASS" if not failed else f"Restore: FAIL in {', '.join(failed)}")
    return 0 if not failed else 1


# --- CLI -------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--host", default=os.environ.get("GITLAB_HOST", DEFAULT_HOST))
    commands = parser.add_subparsers(dest="command", required=True)

    plan = commands.add_parser(
        "plan", help="back up, then write a reviewable plan (no GitLab writes)"
    )
    plan.add_argument("operation", choices=["add", "update", "delete"])
    plan.add_argument(
        "--project", required=True, help="full path (acme/billing) or bare repo name"
    )
    plan.add_argument(
        "--key", default="DEPLOY_CONFIG", help="CI variable key (default DEPLOY_CONFIG)"
    )
    plan.add_argument(
        "--entry",
        help="NAME=VALUE line inside a file variable; omit to target the variable itself",
    )
    plan.add_argument(
        "--value", help=f"new value; {SCOPE_PLACEHOLDER} is replaced by each scope name"
    )
    plan.add_argument(
        "--scope",
        action="append",
        help="environment scope; repeatable; default all existing",
    )
    plan.add_argument("--variable-type", default="env_var", choices=["env_var", "file"])
    plan.add_argument("--protected", action="store_true")
    plan.add_argument("--masked", action="store_true")
    plan.set_defaults(handler=command_plan)

    apply = commands.add_parser("apply", help="apply a reviewed plan, then verify")
    apply.add_argument("plan")
    apply.set_defaults(handler=command_apply)

    verify_parser = commands.add_parser(
        "verify", help="re-read GitLab and compare with the plan"
    )
    verify_parser.add_argument("plan")
    verify_parser.set_defaults(handler=command_verify)

    restore = commands.add_parser("restore", help="put scopes back to a backup")
    restore.add_argument("backup")
    restore.add_argument("--scope", action="append")
    restore.set_defaults(handler=command_restore)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except CiVariableError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
