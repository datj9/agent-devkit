---
name: git-workflow
description: Guides branch creation (`<type>/<ticket-id>` or `<type>/<slug>`; ticket prefixes from `ticket_prefixes` in `.devkit/config.json`, any `[A-Z][A-Z0-9]+-<n>` by default), conventional-commit message authoring, and pull request creation (MR on GitLab) with the title shape `[<ticket>] <summary>` on GitHub, GitLab or Bitbucket. Use when the user says "create a branch", "start a new task", "commit this", "open a PR", "open an MR", "ship this", "let's work on PROJ-...", or starts work on a new ticket.
metadata:
  version: 2.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Git Workflow Guide

> Language rule: All PR titles, commit messages, and descriptions must be in English.
> Forge access: follow `skills/_shared/forge-access.md` (GitHub, GitLab or Bitbucket Cloud, detected from `.devkit/config.json` or the origin remote).
> Ticket format: `ticket_prefixes` in `.devkit/config.json` (unset = any `[A-Z][A-Z0-9]+-<n>` id, or no ticket). Read `.claude/devkit-plan.json` `git_workflow` for `branch_types`, `commit_types`, `branch_examples`, `commit_examples`, `default_base_branch`, `ask_base_branch_types`, and an optional explicit `ticket_pattern`. Use those exact values in prompts and validation; with no config, defaults are `default_base_branch: main`, `ask_base_branch_types: [release]`.

## Step 1 — Determine Action

Ask what to do:
- A) Create a new branch
- B) Write a commit message
- C) Generate a PR description
- D) Create the PR directly
- E) Full workflow (A → B → C → D)

## Step 2A — Create a Branch

Ask:
1. Ticket ID? (optional unless `ticket_prefixes` is set; e.g. `PROJ-123`). No ticket -> a short lowercase slug (`login-timeout`).
2. Type of change? (show values from `git_workflow.branch_types`)

Construct `<type>/<ticket-id>` or `<type>/<slug>`. The `validate-branch-name` hook checks it.

Determine the base branch:
- `hotfix` branches off `master` (or `main` where that is the production branch) — nothing else. The `validate-branch-name` hook rejects a hotfix created from any other base. If the work isn't shipping straight to production off master/main, use `fix`/`bugfix` instead.
- If the type is in `git_workflow.ask_base_branch_types` (default: `release`), ask the user which branch to base off. Don't assume.
- Otherwise use `git_workflow.default_base_branch` (default: `main`) without asking.

**Always pull the base before branching.** Never branch off a stale local base — not even when the user just fetched or says their base is current.

```bash
git checkout <base>
git pull --ff-only origin <base>   # ALWAYS — never skip this
git checkout -b <type>/<ticket-id>
```

Show the `git pull` output so the user sees how many commits were fast-forwarded.

If `git pull --ff-only` fails, local `<base>` has diverged from `origin/<base>`. Stop and surface the error — do **not** auto-rebase, merge, or force past it. Tell the user to reconcile `<base>` manually, then re-run.

If the branch name does not match `<type>/<ticket-id>` or `<type>/<slug>`, stop and ask the user to correct it.

## Step 2B — Write a Commit Message

Ask:
1. What changed? (one sentence)
2. Scope? (optional)
3. Type? (show values from `git_workflow.commit_types`)
4. Ticket ID? (same ticket from branch — pre-fill from branch name when possible)

Construct: `<type>(scope?): [<ticket-id>] <subject>`
Rules: present tense, not capitalized, no period, max 72 chars. Ticket ID in square brackets right after the colon. Omit brackets only when the commit genuinely has no ticket.

Examples:
- `feat(auth): [PROJ-123] add JWT refresh token endpoint`
- `fix: handle empty config file`

### Format changed files before committing

Before staging, detect and run the project's formatter on changed files:

1. Check `package.json` scripts for format/lint commands (e.g. `format`, `lint:fix`, `prettier`)
2. Check for config files: `.prettierrc*`, `biome.json`, `pyproject.toml` (ruff), `.eslintrc*`
3. Run the appropriate formatter on changed files only:

```bash
# Detect changed files
CHANGED=$(git diff --name-only --diff-filter=ACMR)

# TypeScript/JavaScript projects (check in order):
# - package.json "format" script → npx prettier --write $CHANGED
# - biome.json → npx biome format --write $CHANGED
# - .prettierrc* → npx prettier --write $CHANGED
# - eslint → npx eslint --fix $CHANGED

# Python projects (check in order):
# - pyproject.toml with [tool.ruff] → ruff format $CHANGED && ruff check --fix $CHANGED
# - .flake8 or setup.cfg → autopep8 --in-place $CHANGED
# - black config → black $CHANGED
```

4. If no formatter is detected, skip with a warning: "No formatter found — skipping auto-format."

Show to user for confirmation, then:
```
git add <files>
git commit -m "<message>"
```

## Step 2C — Generate a PR Description

Ask:
1. Ticket ID (if any)?
2. Summary of changes?
3. What was tested?

Generate:

**Title:** [<ticket-id>] <summary>

**Body:**
## What changed
<summary>

## How to test
<numbered steps>

## Checklist
- [ ] Self-tested locally
- [ ] At least 2 reviewers assigned
- [ ] Label set
- [ ] Squash commits decision made
- [ ] Source branch NOT deleted on merge

## Step 2D — Create the PR

Follow `skills/_shared/forge-access.md` to authenticate; `.claude/bin/devkit-forge remote` names the forge.

Resolve assignee + reviewers before creating — the `validate-pr-create` hook blocks PR
creation without both:
1. Assignee = the PR author (the owner who clicks Merge). Default to the authenticated
   user (`--assignee @me`). Bitbucket has no assignee: the author owns the PR.
2. Reviewers — ask the user if not already known (at least 1 to create; 2 assigned
   before merge). Unsure who? Check CODEOWNERS or recent authors of the touched files.

Write the body to a file first (`BODY_FILE`), then use the forge's command from the
"Opening a PR" table in `skills/_shared/forge-access.md`:

```bash
# GitHub
gh pr create --title "[${TICKET_ID}] ${SUMMARY}" --body-file "$BODY_FILE" \
  --base "${TARGET}" --assignee @me --reviewer "${REVIEWER1},${REVIEWER2}" --label "${LABEL}"

# GitLab (MR)
glab mr create --title "[${TICKET_ID}] ${SUMMARY}" --description "$(cat "$BODY_FILE")" \
  --target-branch "${TARGET}" --assignee @me --reviewer "${REVIEWER1},${REVIEWER2}" --label "${LABEL}"

# Bitbucket Cloud: POST /2.0/repositories/<ws>/<repo>/pullrequests with
# "reviewers": [{"uuid": "{...}"}] - see setup/forge-bitbucket.md
```

After creation, read the PR back (`.claude/bin/devkit-forge meta <url>`), confirm the
reviewers, and print the PR URL.

## Common Rationalizations

| Excuse | Reality |
|---|---|
| "The user just fetched, skip the pull" | Always `git pull --ff-only` the base first. |
| "`pull --ff-only` failed, a quick rebase fixes it" | Stop and surface it; the engineer reconciles the base. |
| "No ticket handy, use a placeholder" | Never invent a ticket; ticketless only where `ticketless_branch_pattern` allows. |
| "The hook rejected it, use `--no-verify`" | Fix the branch or message. Hooks are never bypassed. |

## Red Flags

- `--no-verify`, `push --force`, or a push to a protected branch.
- A branch created without showing the `git pull` output.
- A commit subject over 72 chars, capitalized, or ending in a period.

## Verification

- [ ] Branch matches `<type>/<ticket-id>`, cut from a freshly pulled base.
- [ ] Commit messages match `<type>(scope?): [<ticket>] <subject>`.
- [ ] PR created with assignee, reviewer and label; URL printed.

## Step 3 — Final Reminder

Always end with:

Before submitting:
1. Ensure 2 reviewers are assigned (creation requires at least 1 + assignee)
2. Set the appropriate label
3. Run /quick-review for automated convention check
4. Run /quick-audit if touching auth, PII, or financial data
