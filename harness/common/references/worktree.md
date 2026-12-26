---
description: Keeping the harness alive in git worktrees, including husky repos. Read before creating or repairing a git worktree.
---

# Worktree Hygiene

`.claude/` is gitignored (install.sh does this on purpose so the harness stays
engineer-local and survives branch switches). It is therefore **not part of any
tree**, and `git worktree add` alone produces a worktree with no harness.

**In most repos this is now automatic.** `install.sh` installs a `post-checkout`
git hook, and git runs it after `git worktree add` with the working directory set
to the new worktree — so the harness is copied in before any session opens there.
Nothing to remember.

If another tool already generated a `post-checkout` there (pre-commit does),
install.sh writes `devkit-post-checkout` beside it and calls it from the
**top** of the existing hook, marked `DEVKIT-CHAIN-V1`. Top, not bottom:
pre-commit's hook body ends in `exec`, so an appended line is dead code. If that
tool later regenerates the hook it drops the chain — re-run `install.sh`.

## When it isn't automatic

The hook is skipped when the hooks directory itself is **git-tracked**. `git
rev-parse --git-path hooks` honours `core.hooksPath`, and husky points it at
`.husky/` — writing there would create a committable diff that runs for every
teammate and in CI.

There, create worktrees through the helper:

```bash
.claude/bin/devkit-worktree.sh add .claude/worktrees/<name> -b <type>/<ticket>
```

Repair one that is already bare, or audit them all:

```bash
.claude/bin/devkit-worktree.sh sync <worktree-path>
.claude/bin/devkit-worktree.sh status
```

Re-running `install.sh` also sweeps existing bare worktrees.

## Why it matters

A worktree without `.claude/` silently loses:

- **Every hook** — secret scan, protected-push block, branch/commit-message
  validation, PR assignee/reviewer check, PR comment anti-spam guard. This is the
  real damage.
- **Skills and slash commands.**
- **The devkit statusline.** Claude Code falls back to whatever user-level
  statusLine exists, so the loss reads as a plainer bar rather than a broken
  harness — which is why it goes unnoticed.

A SessionStart hook reports bare worktrees whenever you open a checkout that does
have the harness. Silence it with `worktree_check.enabled: false` in
`.claude/devkit-plan.json`.

## Don't

- **Don't symlink `.claude/`** — Claude Code resolves hook paths against
  `$CLAUDE_PROJECT_DIR` (which points at the worktree root, not the main
  checkout), and hooks write logs under `.claude/.devkit/`, which you want
  isolated per worktree.
- **Don't copy `worktrees/` or `.devkit/`** — the first recurses worktree state
  into a worktree; the second is per-worktree state. Both the hook and the helper
  exclude them.
- **Don't set `core.hooksPath` for the devkit.** It redirects *all* hooks, so it
  would break husky's pre-commit chain — and `yarn install` re-runs
  `husky install` and takes it back. We write into the *effective* hooks
  directory, or skip.
- **Don't write into a tracked hooks directory** to force automation. Skipping
  with a warning is the correct outcome.
