---
name: ci-variables
description: Adds, updates, or deletes a CI/CD variable (GitHub Actions variables/secrets, GitLab CI/CD variables, Bitbucket Pipelines variables) - or one NAME=VALUE entry inside a file variable such as DEPLOY_CONFIG - across chosen environment scopes of a repo, with a mandatory backup, an engineer-reviewed plan, and a post-write verification. Use when the user says "edit DEPLOY_CONFIG", "update the CI variable", "add an env var to dev and staging", "remove X from DEPLOY_CONFIG", "change the queue name in CI settings", or "back up the CI variables".
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# CI Variables

Change CI/CD variables safely: **backup -> plan -> review -> apply -> verify**.
Nothing is written to the forge before the engineer approves the printed plan.

Script: `skills/ci-variables/scripts/ci_variables.py` (forge adapter; forge + host from
`.devkit/config.json` or `origin`, `--forge` / `--host` override; auth: `_shared/forge-access.md`).

| Forge | What a variable is | Scope |
|---|---|---|
| GitLab | project CI/CD variable | `environment_scope` (`*` = all) |
| GitHub | Actions variable; `--masked` = Actions secret (write-only) | `*` = repository, else environment name |
| Bitbucket Cloud | Pipelines variable; `--masked` = secured | `*` = repository, else deployment environment name |

## Targets and cases

| Target | Flags | add | update | delete |
|---|---|---|---|---|
| Entry inside a file variable (DEPLOY_CONFIG) | `--key DEPLOY_CONFIG --entry NAME` | append `NAME=VALUE` | replace the line | drop the line |
| The CI variable itself | `--key NAME`, no `--entry` | POST (needs `--scope`) | PUT value | DELETE |

`--key` defaults to `DEPLOY_CONFIG`. `--project` takes a full path (`acme/billing`) or a
bare repo name resolved in the origin remote's namespace (`billing` -> `acme/billing`). `--scope` is repeatable; omitted
means every scope the variable already exists in. `${env}` inside `--value` becomes each
scope's name (`${env}-api-compress-documents` -> `dev-api-compress-documents`).

## Workflow

1. **Collect** project, key, entry (if any), operation, value, and scopes. If the user did
   not name scopes, ask - never default to a production scope silently. Valid scopes are
   the `environments` in `.devkit/config.json` when that list is set.
2. **Backup + plan** (read-only against the forge):
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/ci-variables/scripts/ci_variables.py" plan update \
     --project billing --entry COMPRESS_FILES_QUEUE_NAME \
     --value '${env}-api-compress-documents' --scope dev --scope staging
   ```
   This writes `~/.agent-devkit-backups/<project>/<KEY>-<stamp>.backup.json` (every scope, mode
   600) and a `.plan.json` beside it, then prints the per-scope `-`/`+` diff and the
   untouched scopes. Validation fails the plan (exit 2) when: `add` hits an existing entry
   or variable, `update`/`delete` targets a missing one, an entry is duplicated in the file,
   or every scope already holds the value.
3. **Review gate.** Show the engineer the printed plan verbatim and stop. Call out any
   production scope (anything marked `"protected": true` in `environments`), and remind them that a renamed resource (queue, bucket, topic) must already
   exist in that environment. Apply only after an explicit "apply" / "go ahead". A change to
   the scope list means re-running `plan`, not editing the plan file.
4. **Apply + verify:**
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/ci-variables/scripts/ci_variables.py" apply <plan.json>
   ```
   Apply first re-reads the forge and aborts, writing nothing, if any scope (targeted or not,
   including one that appeared or vanished) drifted from the backup since the plan. After
   writing, it re-reads every scope: changed scopes must equal the plan, untouched scopes
   must equal the backup. It prints `MATCH`/`MISMATCH` per scope and `Verify: PASS|FAIL`.
   Write-only secrets (GitHub) verify by existence only and `restore` skips them.
   If a write fails partway, it prints the scopes already written, runs verify, prints a
   `restore <backup> --scope ...` command for the targeted scopes, and exits non-zero.
5. **Report** the per-scope table, the backup path, and that running services keep the old
   value until the next deploy of each environment.

## Recovery

- `verify <plan.json>` re-runs the check at any time (read-only).
- `restore <backup.json> [--scope S]` puts scopes back to the backup - PUT a changed value,
  POST a deleted variable with its original attributes, DELETE one that was added - then
  verifies. Offer it on `Verify: FAIL`; run it only with the engineer's approval. Use the
  printed command as-is: it passes `--scope` for the targeted scopes only, so a teammate's
  later change in an untouched scope is not reverted. Without `--scope` every scope resets.

## Secret hygiene

- Never `cat`, `jq` or `echo` a backup or plan file into the transcript - they hold full
  values. The script's own output is the only view: old values of secret-looking names
  (`*TOKEN*`, `*SECRET*`, `*PASS*`, `*AUTH*`, `*CONN*`, `*_KEY`, `*_URL`, `*_URI`, ...),
  any value holding URL credentials (`scheme://user:pw@host`), and both old and new values
  of masked variables (including entries inside a masked file variable) print as
  `<redacted, N chars>`.
- Never pass a secret on the command line in chat; for a secret value ask the engineer to
  run the `plan` command themselves (`! python3 ...`) and paste back only the plan path.
- In zsh, `echo "$json"` rewrites `\n` escapes and corrupts JSON - use files or `print -r`.

## Out of scope

- Group- or instance-level variables (project variables only).
- Changing `protected` / `masked` / `variable_type` on an existing variable - do it in the
  forge UI.
- The CI pipeline or the cloud resources the values point at. For a human-only cutover
  script, use `/wizard`.
