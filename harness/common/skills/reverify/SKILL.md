---
name: reverify
description: Re-verifies a pull request (MR on GitLab) on GitHub, GitLab or Bitbucket after the author pushed fix commits - confirms each prior review finding is actually fixed, runs a delta review of only the new commits for issues the fixes introduced, then replies "Verified fixed" and resolves the comment threads (still-open findings get a reply explaining why and stay unresolved). Use when the user says "reverify the PR", "reverify the MR", "re-review", "check the fixes", "did they fix the findings", "verify the review comments are resolved", or pastes a PR URL after a prior /review.
metadata:
  version: 2.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Reverify

Close the review loop: after `/review` findings were posted and the author pushed fixes,
verify each finding is actually fixed, delta-review the new commits, and resolve threads.

> Forge access: follow `skills/_shared/forge-access.md`. The forge (GitHub, GitLab,
> Bitbucket Cloud) is read from the PR URL; every call below goes through
> `.claude/bin/devkit-forge`, never a forge-specific CLI by hand.

## Step 1 - Gather inputs

1. Keep the PR URL as `PR_URL`.
2. Fetch PR metadata once:
   ```bash
   .claude/bin/devkit-forge meta "$PR_URL" \
     | python3 -c "import sys,json;m=json.load(sys.stdin);print(m['source_branch'],m['head_sha'])"
   ```
   `SOURCE_BRANCH` = `source_branch`, `CURRENT_HEAD_SHA` = `head_sha`.

## Step 2 - Load prior findings (sources in order, stop at first non-empty)

1. **Review threads** (posted via `/post-review`):
   ```bash
   .claude/bin/devkit-forge threads "$PR_URL"
   ```
   Filter to threads - **resolved or not** - whose first comment body starts with
   `**[CRITICAL]**`, `**[HIGH]**`, `**[MEDIUM]**`, or `**[Suggestion]**`. Each yields
   the thread `id`, the first comment's `path` and `line`, its body, and `resolved` - that
   flag decides where each confirmation goes in Step 6, and an author who resolved
   everything is the normal case after a fix push.
2. **Local `.devkit/review.md`** (reviewer agent output): parse `file:line - issue. Fix: action.` lines.
3. **Ask the user** to paste the findings.

Print which source was used and the finding count.

## Step 3 - Determine previously-reviewed head SHA

- Primary: the head SHA recorded when the review was posted (the `/review` report or
  `.devkit/review.md` names it) -> `PREV_HEAD_SHA`.
- Fallback: ask the user for the SHA that was reviewed, or derive it from
  `git log origin/${SOURCE_BRANCH}` against the review date.
- If `PREV_HEAD_SHA == CURRENT_HEAD_SHA`: nothing was pushed since the review -
  report that and stop.

## Step 4 - Verify each finding against the current branch

For every finding, fetch the current file from the PR source branch:
```bash
git fetch origin "${SOURCE_BRANCH}" && git show "origin/${SOURCE_BRANCH}:${FILE_PATH}"
```
Locate the issue by **symbol/context, not the stale line number** - lines shift after
fixes. Judge whether the specific issue (the "Fix:" action) is addressed.
Mark each finding **FIXED** (note where) or **STILL-OPEN** (note why).

## Step 5 - Delta review (new issues introduced by the fixes)

Get the delta diff only - not the whole PR:
```bash
git fetch origin && git diff "${PREV_HEAD_SHA}..${CURRENT_HEAD_SHA}"
```

Run `/review` scoped to this delta diff only. Collect new findings as
`(file_path, line, severity, body)`.

If the repo's CI publishes a vulnerability scan, re-pull it for the new head
(`skills/_shared/ci-security-report.md`) and diff the finding set against the
previous run - a fix push that bumps a lockfile can add CVEs, and the job stays
green either way.

## Step 6 - Reply + resolve threads

Where a confirmation goes depends on the thread's **current resolved state** - a reply
can reopen a resolved thread (GitLab), and every re-resolve writes an activity entry
nobody can delete (`_shared/forge-access.md`).

| Verdict | Thread state | Action |
|---|---|---|
| FIXED | already resolved by the author | **No per-thread reply.** Confirm it in the Step 8 summary note. |
| FIXED | still unresolved | Reply + `resolve` - your reply is what closes it. |
| STILL-OPEN | either | Reply + `reopen`. |

```bash
# FIXED on a thread nobody resolved
"${CLAUDE_PLUGIN_ROOT}/skills/reverify/scripts/reply-resolve.sh" \
  "$PR_URL" "$THREAD_ID" "Verified fixed in ${CURRENT_HEAD_SHA}" resolve

# STILL-OPEN - must end unresolved, whoever resolved it
"${CLAUDE_PLUGIN_ROOT}/skills/reverify/scripts/reply-resolve.sh" \
  "$PR_URL" "$THREAD_ID" "Still open: <reason>. <what is needed>" reopen
```
The helper is write-once on both axes (`_shared/forge-access.md`): it skips a reply
whose exact body is already there, and it reads the resolved flag before asserting it,
so a re-run makes zero writes. `keep` replies without touching the flag - use it only
when you deliberately want the thread's state left exactly as-is.

Findings sourced from `.devkit/review.md` have no thread - post one general note
summarizing their verification status instead (`.claude/bin/devkit-forge comment "$PR_URL" "$BODY"`).

**Resolved != fixed.** The author may have resolved threads themselves, so judge each
finding from the code (Step 4), never from the resolved flag. The flag decides *where
the confirmation goes*, never *whether the finding is fixed*.

**Anti-spam:** one reply per thread per run, and none at all on a thread already
resolved and verified fixed. Never assert a resolve flag the thread already carries -
the helper reads first; by hand, read the thread and check `resolved` before any flag write.
The `block-pr-comment-spam` hook cannot see thread state, so it is no safety net here.
If the helper skips or the hook denies, the reply already landed: move on, never
rephrase-and-repost.

## Step 7 - Post new delta findings

Run `/post-review` on the Step 5 findings - it anchors them inline with the
correct severity prefixes and verifies each anchor.

## Step 8 - Report

Print a table: each prior finding -> FIXED + resolved / FIXED (author-resolved,
verified - no re-resolve) / STILL-OPEN (replied + reopened), plus the count of new
delta findings posted. Verdict: **ALL RESOLVED** / **N STILL OPEN** /
**NEW ISSUES INTRODUCED**.

Post the same table as one general note on the PR - it is where the author-resolved
confirmations from Step 6 live, so it is not optional when any finding took that path.

## Out of scope

This skill verifies and closes findings; it does not produce the original ones - run
`/review` first. It does not merge the PR - see `/git-workflow`.
