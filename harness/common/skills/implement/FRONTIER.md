# Task-graph mode

For a spec whose tickets form a **task graph** — blocking relationships, not a
linear list — there is always a **frontier**: the set of tickets that are open
and have every blocker closed. Work the frontier in parallel rather than one
ticket at a time.

## Steps

1. **Read the graph.** Load the spec and every ticket; note each ticket's
   blockers (`Blocked by: #a, #b` or the tracker's native blocking link).
2. **Compute the frontier.** Open, unclaimed, all blockers closed.
3. **Dispatch one implementer subagent per frontier ticket.** Each works in
   its own git worktree, on its own branch:
   ```bash
   .claude/bin/devkit-worktree.sh add .claude/worktrees/<ticket> -b <type>/<ticket>
   ```
   Give the subagent only pointers — the ticket, the spec, prior commits —
   not duplicated prose. It follows the single-ticket flow in `SKILL.md`
   (spec gate already passed at the spec level, so it goes straight to build
   → review → commit inside its worktree).
4. **Merge finished branches** into the integration branch as each subagent
   completes. Run the repo's typecheck/test commands after each merge.
5. **Recompute the frontier.** Merging a ticket may close blockers for
   others — kick off new implementer subagents for the newly-open frontier.
6. **Repeat** until every ticket in the graph is merged.
7. **One PR at the end, only if asked.** If the user asked for a PR, call
   the Skill tool with "git-workflow" once, for the integration branch as a
   whole — never one PR per ticket. Otherwise stop once every ticket is
   merged and tell the user to run `/git-workflow` when they're ready.
8. **Clean up.** Remove each worktree with `git worktree remove
   .claude/worktrees/<ticket>` once its branch is merged. Never `rm -rf` a
   worktree directory — that leaves git's internal bookkeeping stale.

## Edge cases

- A subagent finds its ticket already done by a prior merge (overlapping
  slices) — mark closed, don't re-implement, recompute the frontier.
- A merge conflicts — hand it to `resolving-merge-conflicts` rather than
  resolving ad hoc inside the graph loop.
- The frontier is empty but tickets remain open — a cycle in the blocking
  graph. Stop and surface it to the user; don't guess which blocker to break.
