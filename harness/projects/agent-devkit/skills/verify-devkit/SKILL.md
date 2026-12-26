---
name: verify-devkit
description: Verifies a change to agent-devkit itself end to end — installs the harness into a disposable target repo, drives the affected feature (installer, hooks, config loader, review packs), runs the test suite and the CI-safe eval tier, and captures evidence. Use when the user says "verify the devkit", "verify this change", "smoke test the installer", "does this work on a fresh repo", or before pushing a PR against agent-devkit.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Verify the devkit (verify-devkit)

Drives the real `install.sh` the way a consumer does: fresh target repo → install → exercise the
installed harness (hooks, config loader, review packs, project skills) → run `scripts/test.sh`
and the eval validate tier. The installed harness is the app; `/tmp` targets are its disposable
data dirs.

## Launch

Run from the agent-devkit repo root (`git rev-parse --show-toplevel`).

```bash
RUN_ID="$(date +%Y%m%d-%H%M%S)"
ROOT="/tmp/devkit-verify-$RUN_ID"      # /tmp is on the hook rm allowlist — never use $TMPDIR
EV="$PWD/.devkit/verify/$RUN_ID"       # gitignored evidence, survives cleanup
mkdir -p "$ROOT/proj" "$EV"
git -C "$ROOT/proj" init -q
bash install.sh typescript python --pack iso27001 "$ROOT/proj" > "$EV/install-claude.log" 2>&1
echo "exit=$?"
```

Usable = exit 0 and `$ROOT/proj/.claude/CLAUDE.md`, `.claude/rules/`, `.claude/skills/`,
`.claude/hooks/`, `lib/` and both `.opencodereview/rule.json` / `security-rule.json` exist
(valid JSON; `rule.json` ends with `"path": "**/*"`).

## Doctor

Read-only; run first whenever a result looks off.

```bash
git rev-parse --show-toplevel; git status --short
command -v jq python3 git; python3 --version; command -v ocr || echo "ocr absent — scope falls back to git diff (fine)"
bash -n install.sh
python3 -m pytest --version || echo "no pytest — scripts/test.sh falls back to uvx"
```

- `jq` missing: pack merge degrades to common-only and every hook exits 0 silently — install it first.
- `ocr` missing: `/review` falls back to plain git diff; not a failure.

## Drive

Open the feature map first: [features/README.md](features/README.md). Match the diff
(`git diff --stat` plus untracked files) to every feature file whose surface moved:

- installer / flags / targets → [features/install.md](features/install.md)
- hooks (`block-*`, `validate-*`, `pre-commit-security`) → [features/hooks.md](features/hooks.md)
- `.devkit/config.json` loader, forge detection → [features/config.md](features/config.md)
- `.opencodereview/` packs, `--pack`, security rule → [features/packs.md](features/packs.md)

Then always, the gates the repo ships for itself:

```bash
scripts/test.sh                                    # pytest -n auto, full suite
python3 scripts/skill-trigger-evals.py validate
python3 scripts/rule-loading-evals.py validate
python3 scripts/skill-behaviour-evals.py validate
python3 scripts/evals-affected.py                  # which LIVE suites this branch needs
```

Run a live tier only when `evals-affected.py` names it — live runs call `claude -p` and cost tokens.

## Evidence

Write everything under `$EV` (`.devkit/verify/<RUN_ID>/` — gitignored, survives cleanup):

- `install-<target>.log` — installer stdout/stderr and exit code
- `tree-<target>.txt` — `find "$ROOT/<target>" -maxdepth 3 | sort`
- `checks.txt` — every assertion with its actual output, not just "ok"
- `pytest.txt` — the `N passed` / failure lines
- `evals.txt` — each `validate` command output
- `hook-<name>.json` — hook stdout JSON and exit code, per probe

Proof standards: drive the real user path (`install.sh`, hook script with a real payload on
stdin, `devkit_config.py` CLI); capture the action and the resulting state (installed files,
JSON decision, hook log entry); never weaken a check to pass; report an unreachable path as
failed with the command and unmet precondition.

## Cleanup

```bash
rm -rf "$ROOT"        # /tmp/devkit-verify-$RUN_ID — never the repo, never $EV
```

Nothing else is started (no servers, no ports). Evidence in `$EV` must still exist after
cleanup. Report its path.

## Helpers

The repo ships every piece this skill calls — no extra scripts:

- `install.sh` — the surface under test (`--help` lists flags)
- `scripts/test.sh` — pytest + xdist (uvx fallback)
- `scripts/{skill-trigger,rule-loading,skill-behaviour}-evals.py validate` — CI-safe eval tier
- `scripts/evals-affected.py` — selects live suites from the branch diff
- `harness/common/lib/devkit_config.py` — config loader CLI
- `harness/common/bin/devkit-forge` — forge adapter CLI
- `harness/common/hooks/<hook>.sh` — hook entry points (JSON payload on stdin)
