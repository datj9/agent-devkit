---
name: post-gitlab-review
description: Posts code-review findings to a GitLab MR as inline discussion threads anchored to the exact line that needs changing, falling back to a general note only when a finding has no single line. Severity drives placement and prefix (CRITICAL/HIGH/MEDIUM inline, LOW as [Suggestion]). Use when the user says "post the review", "comment on the MR", "put these on the lines", "post review comments", or after /review produces findings on an MR URL.
metadata:
  version: 1.3.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Post GitLab Review

Turn review findings into inline MR discussion threads anchored to the line each
finding is about. Composes with `/review` — feed it that skill's findings.

> GitLab access: follow `skills/_shared/gitlab-access.md` for auth discovery and
> token/MCP handling. This skill assumes `glab` CLI is authenticated.

## Workflow — two steps, one command

Do NOT hand-build API calls, positions, or diff anchors. The batch script does
every error-prone step deterministically: URL parsing, diff-anchor computation
(added vs context lines), dedupe against existing threads, volume capping,
severity prefixes, and position verification.

### Step 1 — Write the findings file

Collect findings from `/review` output (or the user) into one JSON array:

```json
[
  {"file": "src/loan/submit.ts", "line": 91, "severity": "HIGH",
   "body": "Null bank code crashes submission. Fix: guard before lookup. (coding-style.md)"},
  {"severity": "MEDIUM", "body": "No tests cover the error path (testing.md)"}
]
```

- `severity`: `CRITICAL` | `HIGH` | `MEDIUM` | `LOW` (LOW posts as `[Suggestion]`)
- `file` + `line`: together or omitted (omitted → goes to the one summary note)
- `line` numbers must come from the **MR branch** (`git show "origin/<branch>:<file>"`),
  not your local working tree
- `body`: what to change and why, with the rule/control reference

### Step 2 — Dry-run, then post

Run these as **two separate commands**, not chained. The dry run is read-only
only when it stands alone; `--dry-run && <real post>` is one posting command and
the anti-spam hook treats it as such.

```bash
# 1. shows the plan, posts nothing
python3 "${CLAUDE_PLUGIN_ROOT}/skills/post-gitlab-review/scripts/post-review.py" \
  "$MR_URL" findings.json --dry-run
```

```bash
# 2. posts, after you have read the plan
python3 "${CLAUDE_PLUGIN_ROOT}/skills/post-gitlab-review/scripts/post-review.py" \
  "$MR_URL" findings.json
```

The script prints a per-finding report (`OK` / `SKIP` / `NOPOS` / `FAIL`).
Exit 0 = clean; exit 2 = nothing was written — either your findings file is
invalid (it lists every problem) or a precondition read failed (check
`glab auth status`); fix it and rerun, duplicates are skipped automatically and
a changed findings file is not a duplicate. Exit 1 = some posts failed — report
them to the user, do NOT retry blindly.

Findings whose `file:line` is not in the MR diff are automatically folded into
the summary note — never force an inline post for them.

## Anti-spam guardrails (non-negotiable)

The script and the `block-mr-comment-spam` hook enforce these; do not work
around either:

1. **Read before write** — the script skips findings already on the MR, so
   re-running posts only what is missing. Never repost after an ambiguous
   failure without re-reading the threads.
2. **Volume cap** — at most 15 inline threads per run. Past that, MEDIUM/LOW go
   to the summary note first, and if more than 15 CRITICAL/HIGH remain only the
   worst 15 stay inline. The rest are consolidated into ONE summary note.
3. **No probe comments, no deletes** — never create a comment "to test" and
   delete it; creation notifies every participant and deletion does not unsend.
   Verify with read-only GETs; fix a wrong comment by editing it in place.
4. **Never bypass the hook yourself** — `DEVKIT_MR_SPAM_SKIP=1` is for the
   user to approve, not for you to reach for.

## Verify (after posting)

```bash
glab api "projects/${PROJECT_PATH}/merge_requests/${MR_IID}/discussions?per_page=100" \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print(sum(1 for x in d if x['notes'][0].get('position')),'inline threads')"
```

Report a table to the user: each finding → inline (`file:line`), summary note,
skipped duplicate, or failed.

## Manual posting (edge cases only)

Posting a single comment outside the batch flow (or debugging an anchor)? See
[MANUAL-POSTING.md](./MANUAL-POSTING.md) — nested-JSON position rule, context
old_line pitfall, and the `post-inline.sh` helper.

## Out of scope

This skill posts comments; it does not produce findings. Run `/review` first to
generate them. It does not create or merge the MR — see `/git-workflow`.
