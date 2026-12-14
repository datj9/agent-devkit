# Per-Repo Token Tracking — Design

**Date:** 2026-05-07
**Status:** Draft (awaiting review)
**Branch:** `feat/token-report-per-repo`
**Location:** `references/` (this repo's convention; `docs/superpowers/` is gitignored)

## Goal

Let an engineer see how many Claude tokens each project (web, mobile, ml, api, …) is burning over multiple time windows. The user registers a parent directory once; the tool attributes every Claude Code / CCS session to a project based on `cwd` and prints a sorted table.

## Non-goals

- Real-time per-project budget enforcement (the existing global statusline budget already covers that).
- Cost-in-USD reporting (token totals only).
- Cross-machine aggregation (everything stays local to the user's machine).
- Modifying `devkit-usage.py`'s output contract — the statusline must keep working unchanged.

## User-facing surface

### CLI

```bash
devkit-projects register --parent <path>       # add a parent dir
devkit-projects register --path <path>         # add an explicit project path
devkit-projects list                           # show registered entries
devkit-projects remove <path>                  # remove (matches parents OR paths)
devkit-projects report [--sort-by 7d|30d|all]  # print table (default sort: 7d desc)
                       [--json]                # machine-readable
                       [--no-cache]            # bypass 10s cache
```

### Slash command

`/token-report` runs `bin/devkit-projects.py report` and inlines stdout into the chat as a code block. If the registry is empty, the slash command suggests `devkit-projects register --parent <path>`.

### Default report output

```
REPO              5H       7D       30D     ALL-TIME    SESSIONS
web          1.2M    14.5M     58.2M       203.4M          42
mobile         800K     9.1M     33.0M       142.0M          28
ml           250K     3.4M     12.1M        45.0M          11
…
(other)          50K     1.2M      4.8M        18.1M           7
─────────────────────────────────────────────────────────────────
TOTAL          2.25M    27.0M    103.3M       411.5M          88
```

- Numbers human-formatted (`K`, `M`, `B`), aligned.
- Tokens summed are total-cost-relevant: `input + output + cache_creation + cache_read` (matches `total_tokens()` in existing `devkit-usage.py`).
- Sessions count is distinct `sessionId` values per project.

## Architecture

### File layout

```
agent-devkit/
├── bin/
│   ├── _devkit_usage_lib.py    [NEW] shared transcript-scanning module
│   ├── devkit-usage.py         [REFACTORED] uses _devkit_usage_lib, behavior unchanged
│   └── devkit-projects.py      [NEW] CLI: register/list/remove/report
├── skills/
│   └── token-report/
│       └── SKILL.md            [NEW] /token-report slash command
├── tests/
│   └── test_devkit_projects.py [NEW] pytest unit + integration tests
└── install.sh                  [PATCH] copy new bin file + skill, smoke-check
```

### Shared module — `_devkit_usage_lib.py`

Owns the transcript-scanning primitives both CLIs need:

- `parse_ts(ts_str) -> datetime | None`
- `total_tokens(usage) -> int`
- `context_tokens_of(usage) -> int`
- `discover_search_roots() -> list[Path]` (Claude Code + CCS + `DEVKIT_TRANSCRIPT_PATHS`)
- `iter_usage_entries(roots, since=None) -> Iterable[UsageEntry]` — generator of `(timestamp, sessionId, cwd, usage_dict)` tuples, with optional `since` cutoff for early file skipping by mtime.

`devkit-usage.py` is refactored to import from this module — no behavioural change, just deduplication. The module has no I/O of its own besides reading transcripts.

### Registry — `~/.claude/devkit-projects.json`

```json
{
  "version": 1,
  "parents": ["/Users/dat/Documents/Projects/acme"],
  "paths":   ["/Users/dat/work/special-repo"]
}
```

- User-level (not per-project), so one registration covers every shell.
- Symlinks resolved at registration time; canonical absolute paths stored.
- Re-registering the same entry is a no-op (idempotent).
- File created on first `register` call. Missing file = empty registry.

### Attribution rule

Per usage entry's `cwd`:

1. **Explicit-path match wins.** If `cwd == p` or `cwd` is under `p` for any `p` in `paths`, attribute to `basename(p)`.
2. **Parent match.** Else if `cwd` is under any registered parent `P`, attribute to the **first directory component under P**. Example: `cwd = /…/acme/web/serverless/foo` with parent `/…/acme` → project `web`.
3. **Parent root.** If `cwd` equals a registered parent exactly (e.g. user is working at the parent itself), attribute to `(parent-root)` — a synthetic bucket so it's visible but distinguishable from real subprojects.
4. **No match.** Attribute to `(other)`.

The rule is per-line; sessions don't typically change `cwd` mid-flow but no assumption is required.

### Caching

`/tmp/devkit-projects-report.json` holds the latest computed report for 10s. Same TTL pattern as `devkit-usage-windows.json`. `--no-cache` busts it. Cache file is process-safe via `os.replace()` from a `.tmp` sibling.

### Time windows

Fixed columns: 5h, 7d, 30d, all-time. Computed in a single transcript pass — for each entry, bucket it into all windows whose `since` it satisfies. All-time is "no cutoff". 30d files are pre-filtered by mtime to skip ancient transcripts efficiently.

## Error handling

| Case | Behavior |
|---|---|
| Registry file missing | Empty registry. Report runs, all entries → `(other)`. Footer prints `Tip: register a parent dir with devkit-projects register --parent <path>`. |
| Registry file malformed JSON | Hard-fail with the path and the JSON parse error. Do NOT silently reset — that destroys user data. |
| Permission error reading a transcript | Skip that file, log to stderr. Mirrors existing `devkit-usage.py` behaviour. |
| Usage entry with no `cwd` field | Skip that entry. Older transcript formats may lack it. |
| Symlinked registered path that no longer exists | Keep it in the registry (don't auto-prune); attribution still works against the stored canonical path. `list` flags it with `(missing)`. |
| `cwd` that doesn't resolve under any parent or path | `(other)`. |
| Two parents where one is a subdirectory of the other | Longest-match wins for parent attribution. Warn on `register` if this would be created. |

## Testing

`tests/test_devkit_projects.py`, pytest. Coverage target 80%+ per common testing rule.

**Unit tests:**
- `attribute(cwd, parents, paths)` over all four attribution cases (explicit, parent, parent-root, other).
- Registry CRUD round-trip with a tmp config path: register parent → list → register path → list → remove parent → list.
- Window bucketing — mock `now`, build synthetic usage entries at known offsets (4h, 24h, 14d, 60d ago), assert each lands in the right window combination.
- Number formatting — `format_count(1234567) == "1.2M"` etc.
- Idempotency — registering the same parent twice produces one entry.
- Parent-collision warning — registering `/a/b` when `/a` is already a parent emits a warning to stderr.

**Integration tests:**
- Build a fixture transcript tree under `tmp_path/.claude/projects/<encoded-cwd>/<session>.jsonl` with known token counts and timestamps. Set `DEVKIT_TRANSCRIPT_PATHS` to that path. Run `report`. Assert the output table rows + totals.
- Empty registry → all entries fall to `(other)`, footer hint is shown.
- Malformed registry JSON → process exits non-zero, error message names the file.
- Transcript with no `cwd` → entry is skipped, no crash.

## Install / packaging

`install.sh` already copies `bin/*` and `skills/*` to the project's `.claude/`. The patch:

1. Add `_devkit_usage_lib.py` and `devkit-projects.py` to the bin copy step.
2. Add `skills/token-report/SKILL.md` to the skill copy step.
3. After install, run a smoke check: `python3 .claude/bin/devkit-projects.py report` should exit 0 (returns the `(other)`-only report on a fresh install).

The registry lives at `~/.claude/devkit-projects.json` (user-level, not project-level), so `install.sh` does not touch it. First `register` call creates it.

## Open questions

None. Design is locked at the outline level; implementation details (exact import names, helper function signatures) settled during the writing-plans pass.

## Out of scope (explicit)

- Editing `devkit-usage.py`'s public CLI contract (still positional `<session_id>` only).
- Statusline integration (could come later as a separate feature feeding off `_devkit_usage_lib`).
- USD cost calculation (would need per-model pricing — separate concern).
- A daemon or watcher process — the report is on-demand.

## Skill file layout — `/token-report`

```yaml
---
name: token-report
description: Print a per-repository Claude token-usage table covering 5h, 7d, 30d, and all-time windows for every registered company project directory. Use when the user says "where are my tokens going", "token spend by project", "/token-report", "which repo is burning tokens", "Claude usage breakdown", or before a budget review.
version: 1.0.0
author: agent-devkit
---
```

Body: one workflow paragraph (run the CLI, inline output) + one `register` hint if registry is empty + a pointer to the spec for details.
