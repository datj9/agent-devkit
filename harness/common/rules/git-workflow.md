# Git Workflow

## Branch Naming
Format: `<type>/<ticket-id>`
Default valid types: feat, cr, fix, bugfix, test, chore, docs, devops, release, refactor, hotfix

Default ticket prefixes (see [glossary.md](./glossary.md)):
- `EP-<n>` — PRD / epic
- `LT-<n>` — engineering tasks, bugs, sub-tasks, user stories
- `AI-<n>` — AI team tasks
- `DO-<n>` — devops tasks
- `PILLAR-<n>` — PILLAR product feedback/bugs (Notion "Feedback for PILLAR Systems" board)
- `IS-<n>` — GitLab issue `#<n>` in the repo (e.g. filed by `/report-gitlab-issue`)

Examples: `feat/EP-754`, `fix/LT-8451`, `chore/DO-152`, `feat/AI-269`.
Override branch types, ticket pattern, and examples in `.claude/devkit-plan.json` under `git_workflow`.

Branch from `git_workflow.default_base_branch` in `.claude/devkit-plan.json` (default: `develop`). Always pull the base first — never branch off a stale local base:
```
git checkout develop && git pull --ff-only origin develop
git checkout -b feat/EP-754
```

`hotfix/*` may only be created from `master` (or `main` where that is the production branch) — it's the ship-straight-to-production path. Branching off anything else is rejected by the `validate-branch-name` hook; use `fix`/`bugfix` there instead:
```
git checkout master && git pull --ff-only origin master
git checkout -b hotfix/LT-8451
```

For `release` branches, ask the user which base to use instead of defaulting — see `git_workflow.ask_base_branch_types`. See `skills/git-workflow/SKILL.md` for the full flow.

### Branches without a ticket

Some chores recur and never get a ticket of their own — a `/deps` package upgrade
is the standing case. Those branches skip the ticket id when they match
`git_workflow.ticketless_branch_pattern` in `.claude/devkit-plan.json` (default:
`chore/deps(-[a-z0-9._-]+)?`, so `chore/deps`, `chore/deps-qc`, `chore/deps-uat`):

```
git checkout develop && git pull --ff-only origin develop
git checkout -b chore/deps
```

This is a narrow exception, not a general opt-out. Everything else still needs a
ticket — don't widen the pattern to dodge one, and don't invent a ticket id to
satisfy the hook either. Set the key to `""` to require a ticket on every branch.
Commits and MR titles on these branches drop the `[<ticket>]` brackets (see below).

## Commit Messages
Format: `<type>(scope?): [<ticket-id>] <subject>`
- Present tense, not capitalized, no period, max 72 chars
- One isolated fix/feature per commit
- Ticket ID goes in **square brackets** right after the colon — same shape as the MR title, makes ticket easy to grep and click in GitLab

Keep the message short and concise:
- Subject states the change; body (optional) is a few lines on *why*, not a restated diff
- If the body needs more than ~5 lines, the detail belongs in the MR description or ticket

Examples:
```
feat(auth): [EP-754] add JWT refresh token endpoint
fix(loan): [LT-8451] handle null bank code in submission
fix: [AI-332] add nodejs to docker image for stdio mcp servers
chore: [DO-152] update ruff to 0.4.0
```

When a commit genuinely has no ticket (devkit-internal cleanup, repo bootstrap, dependency-only chore), drop the brackets — don't fabricate one:
```
chore: bump README version
docs: fix typo in glossary
```

Default valid types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert
Override commit types, ticket pattern, and examples in `.claude/devkit-plan.json` under `git_workflow`.

## Merge Requests
Title: `[<ticket-id>] <summary>` — example: `[EP-754] platform foundation auth bootstrap`

A ticketless branch (see *Branches without a ticket*) drops the brackets: `chore(deps): upgrade node dependencies`.

Keep the title and MR description short and concise:
- **Title**: one line, imperative — the summary states the change, not the whole design.
- **Description**: a few bullets — what changed and how to test. No wall of prose, no restating the diff line by line. Link the ticket; don't re-paste its contents.

Requirements:
- Assignee set at creation — the MR author (the owner who clicks Merge)
- At least 1 reviewer set at creation (enforced by the `validate-mr-create` hook); 2 assigned before merge
- At least 1 approval before merge
- Owner clicks Merge (not reviewer)
- Label: feat/fix/bugfix/test/chore/docs/devops/release
- Squash commits for features and bug fixes
- Do NOT delete source branch on merge

## Never push directly to protected branches

Protected: `master`, `main`, `uat`, `develop`, `qc`, `training`.

All changes go through an MR from a feature branch. Never run:

- `git push origin master` (or any protected branch name) — use an MR
- `git push --force` / `git push -f` / `git push --force-with-lease` — history rewrites require explicit user consent, not agent action
- `git push origin <feature>:master` — pushing a feature branch onto a protected destination is equivalent to bypassing review

These are blocked at the tool layer by `.claude/hooks/block-protected-push.sh`. If you see the block, open an MR instead — or ask the user to run the push themselves if they have a real emergency reason.
