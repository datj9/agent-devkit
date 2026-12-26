---
name: post-review
description: Posts code-review findings to a pull request (MR on GitLab) on GitHub, GitLab or Bitbucket as inline comments anchored to the exact line that needs changing, falling back to one general note only when a finding has no single line. Severity drives placement and prefix (CRITICAL/HIGH/MEDIUM inline, LOW as [Suggestion]). Use when the user says "post the review", "comment on the PR", "comment on the MR", "put these on the lines", "post review comments", or after /review produces findings on a PR URL.
metadata:
  version: 2.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Post Review

Turn review findings into inline PR comments (MR discussions on GitLab) anchored to
the line each finding is about. Composes with `/review` - feed it that skill's findings.

> Forge access: follow `skills/_shared/forge-access.md`. The forge (GitHub, GitLab,
> Bitbucket Cloud) is read from the PR URL; credentials are `gh`, `glab` or the
> `BITBUCKET_*` variables.

## Workflow - two steps, one command

Do NOT hand-build API calls, positions, or diff anchors. The batch script does
every error-prone step deterministically: URL parsing, diff-anchor computation
(added vs context lines), dedupe against existing threads, volume capping,
severity prefixes, and position verification.

### Step 1 - Write the findings file

Collect findings from `/review` output (or the user) into one JSON array:

```json
[
  {"file": "src/loan/submit.ts", "line": 91, "severity": "HIGH",
   "body": "Null bank code crashes submission. Fix: guard before lookup. (coding-style.md)"},
  {"severity": "MEDIUM", "body": "No tests cover the error path (testing.md)"}
]
```

- `severity`: `CRITICAL` | `HIGH` | `MEDIUM` | `LOW` (LOW posts as `[Suggestion]`)
- `file` + `line`: together or omitted (omitted -> goes to the one summary note)
- `line` numbers must come from the **PR branch** (`git show "origin/<branch>:<file>"`),
  not your local working tree
- `body`: what to change and why, with the rule/control reference

### Step 2 - Dry-run, then post

Run these as **two separate commands**, not chained. The dry run is read-only
only when it stands alone; `--dry-run && <real post>` is one posting command and
the anti-spam hook treats it as such.

```bash
# 1. shows the plan, posts nothing
python3 "${CLAUDE_PLUGIN_ROOT}/skills/post-review/scripts/post-review.py" \
  "$PR_URL" findings.json --dry-run
```

```bash
# 2. posts, after you have read the plan
python3 "${CLAUDE_PLUGIN_ROOT}/skills/post-review/scripts/post-review.py" \
  "$PR_URL" findings.json
```

The script prints a per-finding report (`OK` / `SKIP` / `NOPOS` / `FAIL`).
Exit 0 = clean; exit 2 = nothing was written - either your findings file is
invalid (it lists every problem) or a precondition read failed (check the
forge credentials in `skills/_shared/forge-access.md`); fix it and rerun, duplicates are skipped automatically and
a changed findings file is not a duplicate. Exit 1 = some posts failed - report
them to the user, do NOT retry blindly.

Findings whose `file:line` is not in the PR diff are automatically folded into
the summary note - never force an inline post for them.

## Anti-spam guardrails (non-negotiable)

The script and the `block-pr-comment-spam` hook enforce these; do not work
around either:

1. **Read before write** - the script skips findings already on the PR, so
   re-running posts only what is missing. Never repost after an ambiguous
   failure without re-reading the threads.
2. **Volume cap** - at most 15 inline threads per run. Past that, MEDIUM/LOW go
   to the summary note first, and if more than 15 CRITICAL/HIGH remain only the
   worst 15 stay inline. The rest are consolidated into ONE summary note.
3. **No probe comments, no deletes** - never create a comment "to test" and
   delete it; creation notifies every participant and deletion does not unsend.
   Verify with read-only GETs; fix a wrong comment by editing it in place.
4. **Never bypass the hook yourself** - `DEVKIT_PR_SPAM_SKIP=1` is for the
   user to approve, not for you to reach for.

## Verify (after posting)

```bash
.claude/bin/devkit-forge threads "$PR_URL" \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print(sum(1 for t in d if t['comments'][0]['anchored']),'inline threads')"
```

Report a table to the user: each finding -> inline (`file:line`), summary note,
skipped duplicate, or failed.

## Manual posting (edge cases only)

Posting a single comment outside the batch flow (or debugging an anchor)? See
[MANUAL-POSTING.md](./MANUAL-POSTING.md) - the `post-inline.sh` helper and the
per-forge anchoring rules it handles for you.

## Out of scope

This skill posts comments; it does not produce findings. Run `/review` first to
generate them. It does not create or merge the PR - see `/git-workflow`.
