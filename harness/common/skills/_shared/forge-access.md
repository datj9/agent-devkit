# Forge Access - Shared Reference

Use this whenever a skill reads from or writes to the code host ("forge"): PR
metadata and diffs (MRs on GitLab), review comments, issues, CI variables.
GitHub, GitLab and Bitbucket Cloud are supported through one adapter.

## Step 1 - Which forge?

```bash
.claude/bin/devkit-forge remote      # prints: <forge> <host> <owner/repo>
```

The forge comes from `.devkit/config.json` (`forge`, `forge_host`), else from the
`origin` remote host: github.com -> GitHub, bitbucket.org -> Bitbucket, a host
containing `gitlab` -> GitLab. Anything else (self-hosted with a neutral name)
exits 2 and asks for `"forge"` in `.devkit/config.json` - ask the user, never
guess. A PR URL always names its own forge, so PR commands need no config.

## Step 2 - Credentials

| Forge | Needs | Check |
|---|---|---|
| GitHub (incl. Enterprise) | `gh` authenticated | `gh auth status` |
| GitLab (gitlab.com or self-managed) | `glab` authenticated | `glab auth status` |
| Bitbucket Cloud | `BITBUCKET_TOKEN`, or `BITBUCKET_USERNAME` + `BITBUCKET_APP_PASSWORD` | `devkit-forge meta <pr-url>` |

A forge MCP server (GitHub MCP, GitLab MCP) is fine for **reads**. For writes,
prefer the adapter: it carries the duplicate safety below. Setup per forge:
`setup/forge-github.md`, `setup/forge-gitlab.md`, `setup/forge-bitbucket.md`.
If nothing is authenticated, ask the user which of these they want to set up.

## Common operations

| Need | Command |
|---|---|
| PR metadata (branches, head/base SHA, title) | `devkit-forge meta "$PR_URL"` |
| Comment threads (id, path, line, body, resolved) | `devkit-forge threads "$PR_URL"` |
| General PR comment | `devkit-forge comment "$PR_URL" "$BODY"` |
| Inline comment on a diff line | `skills/post-review/scripts/post-inline.sh "$PR_URL" FILE LINE "$BODY"` |
| Batch of review findings | `skills/post-review/scripts/post-review.py "$PR_URL" findings.json` |
| Reply + resolve / reopen | `skills/reverify/scripts/reply-resolve.sh "$PR_URL" THREAD_ID "$BODY" resolve` |
| File an issue (follows `tracker`) | `devkit-forge create-issue --title T --body-file F` |
| CI variable (create or update) | `printf '%s' "$VALUE" \| devkit-forge ci-var set KEY --scope ENV [--masked]` |
| Diff / file at a branch | `git fetch origin && git diff origin/<target>...origin/<source>` / `git show origin/<branch>:<path>` |

`devkit-forge` lives in `.claude/bin/` (`.codex/bin/`, `.agents/bin/` on other targets).

### Opening a PR

Use the forge's own CLI, with an assignee and at least one reviewer (the
`validate-pr-create` hook enforces both):

| Forge | Command |
|---|---|
| GitHub | `gh pr create --title T --body-file F --base TARGET --assignee @me --reviewer u1,u2` |
| GitLab | `glab mr create --title T --description "$(cat F)" --target-branch TARGET --assignee @me --reviewer u1,u2` |
| Bitbucket | `POST /2.0/repositories/<ws>/<repo>/pullrequests` with `reviewers: [{"uuid": ...}]` (curl with `BITBUCKET_*` auth); Bitbucket has no assignee - the author owns it |

Never report a PR as opened on the strength of the create call's exit code: read
it back (`devkit-forge meta <url>`) and confirm the reviewers.

## Writing to a PR: the write-once rule

Comments and replies are **not idempotent** - post twice and the author gets two
identical comments to clean up by hand. The traps, all of which have bitten:

1. **Verifying by parsing the response.** A CLI can write progress chatter to
   stderr, and a rejected call can print a perfectly parseable error body on
   stdout. Trust the **exit code** first and on its own; a failed thread read that
   looks like "no existing comments" turns the dedupe off and duplicates the run.
2. **Retrying a failed write blindly.** A write can land and *then* report
   failure. Before any retry, **re-read** the threads and check whether the body is
   already there.
3. **Posting first, cleaning up after.** A comment notifies every participant the
   moment it exists; deleting it does not unsend that. Resolve the anchor from the
   diff before writing, and never post a "test" comment.
4. **Assuming a state toggle is free to repeat.** Resolve / reopen converges the
   state but is not side-effect free: GitLab writes an undeletable activity note on
   every call. Read the flag, and write it only when it must change. A reply can
   also reopen a resolved thread (GitLab), so do not reply "verified fixed" on a
   thread the author already resolved.

The adapter (`lib/forge/ops.py`) and the helpers above implement all four; prefer
them over hand-rolled API calls. If you must write by hand, follow the same order:
read, skip if present, write once, re-read before any retry.

### Thread resolution per forge

| Forge | Thread | Resolve |
|---|---|---|
| GitHub | review thread (GraphQL node id `PRRT_...`) | `resolveReviewThread` / `unresolveReviewThread` |
| GitLab | MR discussion id | `PUT .../discussions/<id>?resolved=true|false` |
| Bitbucket Cloud | top-level comment id (replies hang off it) | `POST` / `DELETE .../comments/<id>/resolve`; general PR comments and inline ones both resolve, replies do not |
