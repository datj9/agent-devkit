# Git Workflow

Project conventions come from `.devkit/config.json` (`ticket_prefixes`,
`protected_branches`, `forge`) and the `git_workflow` block in
`.claude/devkit-plan.json` (branch and commit types, examples, base branch).

## Branch Naming
Format: `<type>/<ticket-id>`, or `<type>/<slug>` when there is no ticket
Default valid types: feat, cr, fix, bugfix, test, chore, docs, devops, release, refactor, hotfix

Ticket ids (see [glossary.md](./glossary.md)): an uppercase prefix, a dash and a number.
- `ticket_prefixes` unset: any `[A-Z][A-Z0-9]+-<n>` id, or a lowercase slug with no ticket.
- `ticket_prefixes` set (e.g. `["PROJ", "OPS"]`): a ticket with one of those prefixes is required.

Examples: `feat/PROJ-123`, `fix/login-timeout`.

Branch from `git_workflow.default_base_branch` in `.claude/devkit-plan.json` (default: `main`). Always pull the base first — never branch off a stale local base:
```
git checkout main && git pull --ff-only origin main
git checkout -b feat/PROJ-123
```

`hotfix/*` may only be created from `master` or `main` — it's the ship-straight-to-production path. Branching off anything else is rejected by the `validate-branch-name` hook; use `fix`/`bugfix` there instead:
```
git checkout main && git pull --ff-only origin main
git checkout -b hotfix/PROJ-456
```

For `release` branches, ask the user which base to use instead of defaulting — see `git_workflow.ask_base_branch_types`. See `skills/git-workflow/SKILL.md` for the full flow.

### Branches without a ticket when tickets are required

Some chores recur and never get a ticket of their own — a `/deps` package upgrade
is the standing case. When `ticket_prefixes` (or an explicit
`git_workflow.ticket_pattern`) makes tickets mandatory, those branches may still
skip the ticket when they match `git_workflow.ticketless_branch_pattern` (default:
`chore/deps(-[a-z0-9._-]+)?`, so `chore/deps`, `chore/deps-2026.09`).

This is a narrow exception, not a general opt-out. Don't widen the pattern to dodge
a ticket, and don't invent a ticket id to satisfy the hook either. Set the key to
`""` to require a ticket on every branch.

## Commit Messages
Format: `<type>(scope?): [<ticket-id>] <subject>`
- Present tense, not capitalized, no period, max 72 chars
- One isolated fix/feature per commit
- Ticket ID goes in **square brackets** right after the colon — same shape as the PR title, easy to grep and to link from the tracker
- With `ticket_prefixes` set, a bracketed id must use one of them (enforced by `validate-commit-msg`)

Keep the message short and concise:
- Subject states the change; body (optional) is a few lines on *why*, not a restated diff
- If the body needs more than ~5 lines, the detail belongs in the PR description or ticket

Examples:
```
feat(auth): [PROJ-123] add JWT refresh token endpoint
fix(loan): [PROJ-456] handle null bank code in submission
chore: update ruff to 0.4.0
```

When a commit genuinely has no ticket, drop the brackets — don't fabricate one.

Default valid types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert
Override commit types and examples in `.claude/devkit-plan.json` under `git_workflow`.

## Pull Requests (merge requests on GitLab)
Title: `[<ticket-id>] <summary>` — example: `[PROJ-123] auth bootstrap`. No ticket: drop the brackets.

Keep the title and PR description short and concise:
- **Title**: one line, imperative — the summary states the change, not the whole design.
- **Description**: a few bullets — what changed and how to test. No wall of prose, no restating the diff line by line. Link the ticket; don't re-paste its contents.

Requirements:
- Assignee set at creation — the PR author (the owner who clicks Merge); Bitbucket has no assignee, the author owns it
- At least 1 reviewer set at creation (enforced by the `validate-pr-create` hook for `gh pr create`, `glab mr create` and Bitbucket API calls); 2 assigned before merge
- At least 1 approval before merge
- Owner clicks Merge (not reviewer)
- Label: feat/fix/bugfix/test/chore/docs/devops/release (where the forge has labels)
- Squash commits for features and bug fixes
- Do NOT delete source branch on merge

## Never push directly to protected branches

Protected: `protected_branches` in `.devkit/config.json` (default `main`, `master`).

All changes go through a PR from a feature branch. Never run:

- `git push origin main` (or any protected branch name) — use a PR
- `git push --force` / `git push -f` / `git push --force-with-lease` — history rewrites require explicit user consent, not agent action
- `git push origin <feature>:main` — pushing a feature branch onto a protected destination is equivalent to bypassing review

These are blocked at the tool layer by `.claude/hooks/block-protected-push.sh`. If you see the block, open a PR instead — or ask the user to run the push themselves if they have a real emergency reason.
