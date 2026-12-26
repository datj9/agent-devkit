#!/usr/bin/env python3
"""Shared agent-devkit config loader.

Two optional JSON files, merged (per-repo wins):
  * global:   $DEVKIT_GLOBAL_CONFIG, else $XDG_CONFIG_HOME/agent-devkit/config.json,
              else ~/.config/agent-devkit/config.json
  * per-repo: <repo root>/.devkit/config.json (repo root = nearest dir with .git)

Every key is optional; see README "Configuration" for the schema. Every script
and hook reads config through this module (or its CLI below) - no per-script
parsing.

CLI (for shell hooks):
  devkit_config.py get <dotted.key>   scalar -> raw text, list/dict -> JSON, null -> ""
  devkit_config.py lines <key>        one list item per line
  devkit_config.py enabled <name>     exit 0 when integrations.<name> is enabled
  devkit_config.py ticket-pattern     ERE for a ticket id
  devkit_config.py protected-environments   one protected environment name per line
  devkit_config.py remote             forge, host and repo of origin (tab separated)
Exit 2 on an invalid config, with the reason on stderr.
"""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Mapping
from typing import Any

FORGES = ("github", "gitlab", "bitbucket")
TRACKERS = (
    "github-issues",
    "gitlab-issues",
    "bitbucket-issues",
    "jira",
    "linear",
    "notion",
    "none",
)
INTEGRATIONS = ("notion", "testmo", "team_inbox")
GENERIC_TICKET = "[A-Z][A-Z0-9]+-[0-9]+"
PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9]*$")

DEFAULTS: dict[str, Any] = {
    "forge": None,
    "forge_host": None,
    "tracker": None,
    "ticket_prefixes": [],
    "environments": [],
    "protected_branches": ["main", "master"],
    "integrations": {},
}


class ConfigError(Exception):
    """Invalid config or an undetectable forge. Message is user-facing."""


@dataclass(frozen=True)
class Remote:
    forge: str | None
    host: str
    repo: str


# --- locating + reading ------------------------------------------------------


def global_config_path(env: Mapping[str, str] | None = None) -> Path:
    if env is None:
        env = os.environ
    if env.get("DEVKIT_GLOBAL_CONFIG"):
        return Path(env["DEVKIT_GLOBAL_CONFIG"])
    base = env.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "agent-devkit" / "config.json"


def find_repo_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return current


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read config {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"config {path} must be a JSON object")
    return data


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


# --- validation --------------------------------------------------------------


def _check_str_list(config: dict[str, Any], key: str, where: str) -> None:
    value = config[key]
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ConfigError(f"{where}: '{key}' must be a list of non-empty strings")


def _validate(config: dict[str, Any], where: str) -> None:
    if config["forge"] is not None and config["forge"] not in FORGES:
        raise ConfigError(f"{where}: 'forge' must be one of {', '.join(FORGES)}, got {config['forge']!r}")
    if config["tracker"] is not None and config["tracker"] not in TRACKERS:
        raise ConfigError(f"{where}: 'tracker' must be one of {', '.join(TRACKERS)}, got {config['tracker']!r}")
    if config["forge_host"] is not None and not isinstance(config["forge_host"], str):
        raise ConfigError(f"{where}: 'forge_host' must be a string")
    _check_str_list(config, "ticket_prefixes", where)
    bad = [p for p in config["ticket_prefixes"] if not PREFIX_RE.match(p)]
    if bad:
        raise ConfigError(f"{where}: 'ticket_prefixes' must be uppercase letters/digits, got {bad}")
    _check_str_list(config, "protected_branches", where)
    environments = config["environments"]
    if not isinstance(environments, list):
        raise ConfigError(f"{where}: 'environments' must be a list")
    for item in environments:
        ok = isinstance(item, str) and item or isinstance(item, dict) and isinstance(item.get("name"), str)
        if not ok:
            raise ConfigError(f"{where}: each 'environments' entry is a name or {{\"name\": ..., \"protected\": bool}}")
    if not isinstance(config["integrations"], dict):
        raise ConfigError(f"{where}: 'integrations' must be an object")
    for name, value in config["integrations"].items():
        if not isinstance(value, dict):
            raise ConfigError(f"{where}: 'integrations.{name}' must be an object")


def with_defaults(raw: dict[str, Any], where: str = ".devkit/config.json") -> dict[str, Any]:
    config = _merge(DEFAULTS, raw)
    _validate(config, where)
    return config


def load_config(
    cwd: Path | str | None = None,
    global_path: Path | str | None = None,
) -> dict[str, Any]:
    start = Path(cwd) if cwd is not None else Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    global_file = Path(global_path) if global_path is not None else global_config_path()
    repo_file = find_repo_root(start) / ".devkit" / "config.json"
    merged = _merge(_read_json(global_file), _read_json(repo_file))
    return with_defaults(merged, where=f"{repo_file} (merged over {global_file})")


# --- derived values ----------------------------------------------------------


def integration_enabled(config: dict[str, Any], name: str) -> bool:
    entry = config.get("integrations", {}).get(name)
    return isinstance(entry, dict) and entry.get("enabled") is True


def environment_names(config: dict[str, Any]) -> list[str]:
    return [item if isinstance(item, str) else item["name"] for item in config["environments"]]


def protected_environments(config: dict[str, Any]) -> list[str]:
    return [
        item["name"]
        for item in config["environments"]
        if isinstance(item, dict) and item.get("protected") is True
    ]


def ticket_pattern(config: dict[str, Any]) -> str:
    prefixes = config["ticket_prefixes"]
    if not prefixes:
        return GENERIC_TICKET
    return f"({'|'.join(prefixes)})-[0-9]+"


def effective_tracker(config: dict[str, Any], forge: str | None) -> str:
    if config["tracker"]:
        return config["tracker"]
    return f"{forge}-issues" if forge in FORGES else "none"


# --- forge detection ---------------------------------------------------------

_SCP_LIKE = re.compile(r"^(?:[^@/]+@)?([^:/]+):(?!//)(.+)$")


def _split_remote(url: str) -> tuple[str, str]:
    url = url.strip()
    if "://" in url:
        rest = url.split("://", 1)[1]
        authority, _, path = rest.partition("/")
        host = authority.rsplit("@", 1)[-1].split(":", 1)[0]
    else:
        match = _SCP_LIKE.match(url)
        if not match:
            return "", ""
        host, path = match.group(1), match.group(2)
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")]
    return host.lower(), path


def detect_forge(remote_url: str, config: dict[str, Any] | None = None) -> Remote:
    host, repo = _split_remote(remote_url)
    forge: str | None = None
    configured_host = (config or {}).get("forge_host")
    if config and config.get("forge") and (not configured_host or configured_host.lower() == host):
        forge = config["forge"]
    elif host == "github.com":
        forge = "github"
    elif host == "bitbucket.org":
        forge = "bitbucket"
    elif "gitlab" in host:
        forge = "gitlab"
    return Remote(forge=forge, host=host, repo=repo)


def origin_url(cwd: Path | str | None = None) -> str:
    try:
        done = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=cwd, capture_output=True, text=True, check=False,
        )
    except OSError:
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def resolve_remote(
    config: dict[str, Any],
    remote_url: str | None = None,
    cwd: Path | str | None = None,
) -> Remote:
    url = origin_url(cwd) if remote_url is None else remote_url
    remote = detect_forge(url, config) if url else Remote(forge=config["forge"], host="", repo="")
    if remote.forge is None:
        raise ConfigError(
            f"cannot tell which forge hosts {url or 'this repo (no origin remote)'}; "
            'set "forge" (github | gitlab | bitbucket) and "forge_host" in .devkit/config.json'
        )
    if not remote.host and config["forge_host"]:
        remote = Remote(forge=remote.forge, host=config["forge_host"], repo=remote.repo)
    return remote


# --- CLI ---------------------------------------------------------------------


def _lookup(config: dict[str, Any], dotted: str) -> Any:
    value: Any = config
    for part in dotted.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _print_value(value: Any) -> None:
    if value is None:
        return
    if isinstance(value, (dict, list)):
        print(json.dumps(value))
    elif isinstance(value, bool):
        print("true" if value else "false")
    else:
        print(value)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    command, args = argv[0], argv[1:]
    try:
        config = load_config()
        if command == "get" and len(args) == 1:
            _print_value(_lookup(config, args[0]))
        elif command == "lines" and len(args) == 1:
            value = _lookup(config, args[0])
            items = value if isinstance(value, list) else []
            for item in items:
                print(item if isinstance(item, str) else item.get("name", ""))
        elif command == "enabled" and len(args) == 1:
            return 0 if integration_enabled(config, args[0]) else 1
        elif command == "protected-environments":
            for name in protected_environments(config):
                print(name)
        elif command == "ticket-pattern":
            print(ticket_pattern(config))
        elif command == "remote":
            remote = resolve_remote(config)
            print(f"{remote.forge}\t{remote.host}\t{remote.repo}")
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except ConfigError as exc:
        print(f"devkit config: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
