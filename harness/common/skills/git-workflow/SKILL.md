---
name: git-workflow
description: Guides branch creation (format `<type>/<ticket-id>` where ticket pattern comes from `.claude/devkit-plan.json` `git_workflow`, default `(EP|LT|AI|DO|PILLAR|IS)-<n>`), conventional-commit message authoring, and MR creation with the title shape `[<ticket>] <summary>`; can open the GitLab MR directly via the GitLab MCP. Use when the user says "create a branch", "start a new task", "commit this", "open an MR", "ship this", "let's work on EP-...", or starts work on a new ticket.
metadata:
  version: 1.7.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Git Workflow Guide

> Language rule: All PR titles, commit messages, and descriptions must be in English.
> GitLab access: Follow `skills/_shared/gitlab-access.md` for auth discovery, token handling, and memory persistence.
> Ticket format: Read `.claude/devkit-plan.json` `git_workflow` block first. It defines `branch_types`, `commit_types`, `ticket_pattern` (ERE regex), `ticket_examples`, `branch_examples`, `commit_examples`, `ticket_prefixes_doc`, `default_base_branch`, and `ask_base_branch_types`. Use those exact values in prompts and validation. Fall back to the built-in defaults (EP/LT/AI/DO, `default_base_branch: develop`, `ask_base_branch_types: [release]`) only when the config is missing.

## Step 1 — Determine Action

Ask what to do:
- A) Create a new branch
- B) Write a commit message
- C) Generate a PR/MR description
- D) Create a GitLab MR directly
- E) Full workflow (A → B → C → D)

## Step 2A — Create a Branch

Ask:
1. Ticket ID? (show examples from `git_workflow.ticket_examples`; default examples: EP-754, LT-8451, AI-269, DO-152)
2. Type of change? (show values from `git_workflow.branch_types`)

Construct `<type>/<ticket-id>`. Validate against `git_workflow.ticket_pattern` before running.

Determine the base branch:
- `hotfix` branches off `master` (or `main` where that is the production branch) — nothing else. The `validate-branch-name` hook rejects a hotfix created from any other base. If the work isn't shipping straight to production off master/main, use `fix`/`bugfix` instead.
- If the type is in `git_workflow.ask_base_branch_types` (default: `release`), ask the user which branch to base off. Don't assume.
- Otherwise use `git_workflow.default_base_branch` (default: `develop`) without asking.

**Always pull the base before branching.** Never branch off a stale local base — not even when the user just fetched or says their base is current.

```bash
git checkout <base>
git pull --ff-only origin <base>   # ALWAYS — never skip this
git checkout -b <type>/<ticket-id>
```

Show the `git pull` output so the user sees how many commits were fast-forwarded.

If `git pull --ff-only` fails, local `<base>` has diverged from `origin/<base>`. Stop and surface the error — do **not** auto-rebase, merge, or force past it. Tell the user to reconcile `<base>` manually, then re-run.

If branch name does not match `<type>/<ticket-id>`, stop and ask user to correct.

## Step 2B — Write a Commit Message

Ask:
1. What changed? (one sentence)
2. Scope? (optional)
3. Type? (show values from `git_workflow.commit_types`)
4. Ticket ID? (same ticket from branch — pre-fill from branch name when possible)

Construct: `<type>(scope?): [<ticket-id>] <subject>`
Rules: present tense, not capitalized, no period, max 72 chars. Ticket ID in square brackets right after the colon. Omit brackets only when the commit genuinely has no ticket.

Examples:
- `feat(auth): [EP-754] add JWT refresh token endpoint`
- `fix: [AI-332] add nodejs to docker image for stdio mcp servers`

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

## Step 2C — Generate a PR/MR Description

Ask:
1. Notion ticket ID?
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

## Step 2D — Create GitLab MR

Follow `skills/_shared/gitlab-access.md` to authenticate.

Resolve assignee + reviewers before creating — the `validate-mr-create` hook blocks MR
creation without both:
1. Assignee = the MR author (the owner who clicks Merge). Default to the authenticated
   user: `--assignee @me` with glab, or the id from `GET /user` for the API path.
2. Reviewers — ask the user if not already known (at least 1 to create; 2 assigned
   before merge). Unsure who? Check the team roster via `/team`.

```bash
# With glab (preferred):
glab mr create --title "[${TICKET_ID}] ${SUMMARY}" \
  --description "${BODY}" \
  --target-branch "${TARGET}" \
  --assignee "@me" \
  --reviewer "${REVIEWER1},${REVIEWER2}" \
  --label "${LABEL}"

# With API (resolve ids via GET /user and GET /users?username=<name>):
curl -s --request POST --header "PRIVATE-TOKEN: ${TOKEN}" \
  --header "Content-Type: application/json" \
  --data '{
    "source_branch": "'${SOURCE}'",
    "target_branch": "'${TARGET}'",
    "title": "['${TICKET_ID}'] '${SUMMARY}'",
    "description": "'"${BODY}"'",
    "assignee_ids": [${ASSIGNEE_ID}],
    "reviewer_ids": [${REVIEWER_IDS}],
    "labels": "'${LABEL}'"
  }' \
  "https://${GITLAB_HOST}/api/v4/projects/${PROJECT_PATH}/merge_requests"
```

After creation, print the MR URL.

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
- [ ] MR created with assignee, reviewer and label; URL printed.

## Step 3 — Final Reminder

Always end with:

Before submitting:
1. Ensure 2 reviewers are assigned (creation requires at least 1 + assignee)
2. Set the appropriate label
3. Run /quick-review for automated convention check
4. Run /quick-audit if touching auth, PII, or financial data
