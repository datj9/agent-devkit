---
name: deps
description: Audits and upgrades project dependencies across npm/yarn and uv/poetry/pip - scans outdated packages plus CVEs, upgrades minor and patch versions only, verifies each with the repo's own tests, and holds majors for manual review. Use when the user says "upgrade dependencies", "update packages", "bump deps", "are my packages out of date", "check outdated", "patch the CVEs".
disable-model-invocation: true
metadata:
  version: 1.2.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Deps Workflow

Scan outdated packages and CVEs, upgrade minor/patch only, verify each against the
repo's own tests, and hold majors. Polyglot: detects the package manager per
lockfile at runtime, runs each matched ecosystem independently.

> Lockfile detection + upgrade/revert/verify commands: `UPGRADE-MATRIX.md`.
> Verify cadence + multi-target sync: `VERIFY-MODES.md`.
> Worked runs (single target, multi-target sync, bisect): `EXAMPLES.md`.
> Report schema for `.devkit/deps-report.md`: `REPORT-FORMAT.md`.
> Branch, commit, and PR creation: `/git-workflow` (do not inline that flow).
> Security baseline pass: `/audit` (this skill runs only the CVE-scan commands).
> CI Trivy artifacts, an extra CVE source: `skills/_shared/ci-security-report.md`.

Takes an optional ticket argument, e.g. `/deps PROJ-152`. Without one the run uses
the ticketless branch `chore/deps` and drops the `[<ticket>]` brackets.

## Step 0 - Preconditions

- Ticket argument optional. Given -> branch `chore/<ticket>`, commits and PR title
  carry `[<ticket>]`. Absent -> branch `chore/deps`, brackets dropped. Never
  fabricate a ticket, and never ask for one the user has said does not exist.
- Upgrading several base branches in one pass -> suffix the branch per target
  (`chore/deps-staging`, `chore/deps-release`), each cut off its own base so every PR
  carries only the bumps. Independent vs synced targets: `VERIFY-MODES.md`.
- `git status` not clean -> stop; tell the user to stash or commit first.
- Read the base branch from `.claude/devkit-plan.json` -> `git_workflow.default_base_branch`
  (falls back to `develop`). Read it, do not assume.

## Step 1 - Detect ecosystems

Resolve managers by lockfile at repo root per `UPGRADE-MATRIX.md` (priority order).
A repo may match more than one (polyglot) - handle each independently. If none
match, print "no supported package manager detected" and exit 0.

## Step 2 - Scan

Per matched ecosystem, run the outdated command and the CVE-audit command from
`UPGRADE-MATRIX.md`. `npm outdated` exits 1 when updates exist - treat the JSON
body, not the exit code, as the signal. Classify each CVE as "fixable in-range"
vs "major required" from `fixAvailable`/`range` (node) or the pip-audit fix
version (python) - never eyeball. Build one table row per package: package,
ecosystem, current, latest-in-range, latest, CVEs + fixAvailable, bump type.

## Step 3 - Propose

Print the table. State the default policy: **minor + patch only**; majors held as
"manual - breaking"; a HIGH/CRITICAL CVE fixable only by a major is held as
"manual - security (CVE-<id>)" and never auto-applied. Ask the user to confirm
the scope or name specific packages. Pick the exact in-range target version per
package so `package.json` and the report agree.

Confirm the **verify mode** too (`VERIFY-MODES.md`: `per-package` default,
`batched`, `final-only`), quoting the cost: one verify pass times the package
count. Never switch mode once the loop is running.

## Step 4 - Upgrade loop

Create the branch off the base branch (see `/git-workflow`) — `chore/<ticket>`
with a ticket, `chore/deps` without. Both pass `validate-branch-name`; the
ticketless form is allowed by `git_workflow.ticketless_branch_pattern`. Then,
per the chosen verify mode (one package at a time under `per-package`):

1. Upgrade major-capped via the matrix command (exact target for node,
   next-major cap for python).
2. Verify with the repo's non-mutating commands per `UPGRADE-MATRIX.md`, never a
   target that runs `ruff --fix` or `format`. Run any codegen step it lists first:
   missing gitignored generated sources fail the suite like an upgrade breakage.
3. Run `git status --porcelain`. Any change outside `package.json`/`yarn.lock`
   (node) or `pyproject.toml`/`uv.lock` (uv) -> abort that upgrade as "verify
   mutated tree" and revert it.
4. Keep + commit `chore(deps): [<ticket>] bump <pkg> to <ver>` — drop the
   brackets when there is no ticket (add `(CVE-<id>)` when security-driven) — or
   revert per-file per the matrix and mark HELD with the first failing line
   captured.

Each kept upgrade is its own commit on the chore branch, never on a protected
branch. Never `git reset --hard` or `git checkout .` - revert is per-file.

Under `batched` / `final-only` these four steps apply to the group, and a failure
is bisected per `VERIFY-MODES.md` before anything is marked HELD. Whatever the
mode, re-verify the branch tip at the end - that combined state is what ships.

## Step 5 - Report

Write `.devkit/deps-report.md` per `REPORT-FORMAT.md`. Print the kept / held /
manual summary, the verify mode used, plus remaining HIGH/CRITICAL CVE count.
Next step: run `/git-workflow` to open the PR.
