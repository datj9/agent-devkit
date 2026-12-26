# Config loader and forge detection

`devkit_config.py` is the one shared loader for `.devkit/config.json` (per repo) merged over the global `~/.config/agent-devkit/config.json` (per repo wins), with forge auto-detection from the `origin` remote; every hook and script reads config through its CLI.

## Sub-features

- `config-keys` — `forge`, `forge_host`, `tracker`, `ticket_prefixes`, `environments`, `protected_branches`, `integrations`; every key is optional.
- `config-defaults` — `protected_branches: ["main", "master"]`, empty `ticket_prefixes` / `environments` / `integrations`, `ticket-pattern` → `[A-Z][A-Z0-9]+-[0-9]+`.
- `config-cli` — `get <dotted.key>` (scalar raw, list/dict JSON, null empty), `lines <key>`, `enabled <integration>`, `ticket-pattern`, `protected-environments`, `remote`.
- `config-merge` — per-repo `.devkit/config.json` overlays the global file; the merge is deep for objects (e.g. `integrations`).
- `forge-autodetect` — `remote` prints `forge<TAB>host<TAB>repo` parsed from the `origin` URL (github.com → github, bitbucket.org → bitbucket, hostname containing `gitlab` → gitlab).
- `config-invalid` — a bad key value exits 2 with `devkit config: ...` on stderr.

## How to get to it (user POV)

- `python3 "$DEVKIT/harness/common/lib/devkit_config.py" <subcommand> [arg]` run from inside a repo (repo root = nearest dir with `.git`).
- Hooks and scripts read it implicitly through `devkit_config` from `harness/common/hooks/_lib.sh`.

## Driving it with bash

Preconditions: `DEVKIT` = agent-devkit repo root; `mkdir -p "$ROOT/cfg" && git -C "$ROOT/cfg" init -q`; `cd "$ROOT/cfg"`; `export DEVKIT_GLOBAL_CONFIG=/nonexistent` (isolate from the real global config); `CFG="python3 $DEVKIT/harness/common/lib/devkit_config.py"`.

- **Defaults on an empty repo**: `$CFG lines protected_branches` → `main` then `master`; `$CFG ticket-pattern` → `[A-Z][A-Z0-9]+-[0-9]+`; `$CFG get integrations.notion` → empty line.
- **Read a per-repo value**: `mkdir -p .devkit && printf '%s' '{"protected_branches":["trunk"],"ticket_prefixes":["PROJ"],"environments":["dev","prod"]}' > .devkit/config.json`; then `$CFG lines protected_branches` → `trunk`; `$CFG ticket-pattern` → `(PROJ)-[0-9]+`; `$CFG get protected_branches` → `["trunk"]`.
- **Integration gate**: `$CFG enabled notion; echo "exit=$?"` → `exit=1`; set `.devkit/config.json` to `{"integrations":{"notion":{"enabled":true}}}` → `exit=0`.
- **Forge auto-detect (GitHub)**: `git remote add origin git@github.com:acme/web.git`; `$CFG remote` → `github	github.com	acme/web` (tab-separated).
- **Forge auto-detect (GitLab self-hosted)**: `git remote set-url origin https://gitlab.example.com/acme/web.git`; `$CFG remote` → `gitlab	gitlab.example.com	acme/web`.
- **Invalid config**: `printf '%s' '{"forge":"svn"}' > .devkit/config.json`; `$CFG get forge; echo "exit=$?"` → stderr `devkit config: ... 'forge' must be one of ...`, `exit=2`. Restore a valid file or delete `.devkit/config.json` after.

## Gotchas

- A real `~/.config/agent-devkit/config.json` merges into every result; always export `DEVKIT_GLOBAL_CONFIG=/nonexistent` for isolated probes (or `XDG_CONFIG_HOME` if unset).
- Repo root is the nearest ancestor containing `.git` — running from a subdirectory still reads the repo's `.devkit/config.json`.
- The installer adds `.devkit/` to the target `.gitignore`, so a team-shared config needs an explicit `!.devkit/config.json` or a repo-level decision to un-ignore it.
- `remote` without an `origin` remote and without `forge` set exits 2 with a hint to set `forge` / `forge_host`.
- `enabled` only returns 0 when the integration entry is an object with `"enabled": true` — a bare string does not enable it.
- `ticket_prefixes` must be uppercase letters/digits; invalid entries exit 2.
