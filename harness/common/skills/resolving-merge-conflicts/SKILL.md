---
name: resolving-merge-conflicts
description: Finishes an in-progress git merge or rebase conflict by resolving each hunk to preserve both sides' intent, then runs the repo's own checks before completing the merge. Use when the user says "merge conflict", "rebase conflict", "resolve conflicts", "CONFLICT (content)", or "fix the merge".
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

Finish an in-progress merge or rebase by intent, never by shortcut.

## Steps

1. **See the current state.** `git status`, `git log --merge`, and list the
   conflicted files.
2. **Find the primary source for each side.** Read the commit messages, the
   linked ticket ids (e.g. `PROJ-123`), `devkit-forge meta <pr-url>` for the
   branch's PR if one exists, or the ticket in the configured tracker. Understand why each
   change was made before touching a hunk.
3. **Resolve each hunk.** Preserve both intents where they can coexist. Where
   they conflict, keep the change that matches the merge's stated goal and
   note the trade-off in your summary to the user. Never invent new
   behavior, and never resolve a hunk you can't trace to an intent — see
   edge cases below.
4. **Run the repo's own checks.** Discover them from `package.json` /
   `pyproject.toml` — typically lint, typecheck, then the related tests
   (`yarn lint`, `yarn tsc --noEmit`, `yarn test:related`, `ruff check`,
   `pyright`, `pytest`). Fix anything the merge broke.
5. **Finish it.** Stage everything, then `git commit --no-edit` (merge) or
   `git rebase --continue` (rebase), repeating until every commit in the
   rebase has been replayed.

## Lockfiles and generated files

- **Lockfiles** (`yarn.lock`, `uv.lock`, `poetry.lock`) — never hand-merge.
  Take one side, then regenerate with the package manager
  (`yarn install`, `uv lock`, `poetry lock`).
- **Generated files** (`src/generatedTypes/*` in node-api) — regenerate with
  `yarn codegen` rather than resolving the diff by hand.

## Never

Never `git merge --abort` or `git rebase --abort` to escape a hard conflict —
always resolve. Never `git push --force*`: if a rebased, already-pushed
branch needs a force-push, stop and give the user the exact command to run
themselves.

## Edge cases

- **No merge/rebase in progress** — say so and stop; there is nothing to
  resolve.
- **A hunk's intent can't be traced** (no commit message, ticket, or PR
  explains it) — quote both sides to the user and ask which to keep.
- **Binary conflict** — always ask; never guess which binary to keep.

## Worked example

Rebasing `feat/PROJ-9001` onto `develop` conflicts in
`src/services/dione/loan.ts`: ours adds `bankCode` validation [PROJ-9001],
theirs renames `validateLoan` to `assertLoanInput` [PROJ-8990]. Resolution: keep
the rename, move the `bankCode` check into `assertLoanInput`, run `yarn tsc
--noEmit && yarn test:related`, `git add`, `git rebase --continue`.
