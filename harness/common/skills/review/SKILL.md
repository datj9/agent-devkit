---
name: review
description: 'Reviews code changes against team conventions and security baseline controls, with automatic security escalation if the diff touches authentication, authorization, PII, financial logic, or external API code. Output: CRITICAL / HIGH / MEDIUM findings with file:line references and a PASS/FAIL verdict. Works on a local diff, current branch, or a GitLab PR URL. Use when the user says "review", "code review", "check this PR", "look at my changes", "is this safe to ship", or pastes a GitLab PR URL.'
metadata:
  version: 3.2.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Review Workflow

Review code changes with deterministic scope and automatic security escalation.

> Forge access: Follow `skills/_shared/forge-access.md` for auth.
> Scope + checklist resolution: `skills/_shared/review-scope.md`.
> CI security artifacts: `skills/_shared/ci-security-report.md`.
> The process standard this implements: `references/code-review-standard.md`.

## Step 1 — Determine Scope

Check input:
- If a PR URL is provided (GitHub, GitLab MR or Bitbucket): `.claude/bin/devkit-forge meta <url>` for the metadata (target branch!), then the diff
- If no URL: use local git diff (staged + unstaged, or branch diff)

Then resolve the file list deterministically — follow steps A–C of
`skills/_shared/review-scope.md`. Carry forward into Step 2:
- `reviewable_files` and `total_files`
- the ref metadata (`mode`, `merge_base`)
- the per-file rule groups
- whether the deterministic or fallback path was taken

Initialize state:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" init review <ticket-or-mr-id>
```

## Step 2 — Reviewer

Dispatch the Reviewer agent:
- Prompt includes: the diff source (local or PR), target branch, the resolved
  file list, and the rule group text for each batch
- For PR: "Review PR <id> (<source> → <target>). Diff: `git diff origin/<target>...origin/<source>` after a fetch, or the forge's PR diff."
- For local: "Review local changes. Run git diff."
- Instruct it to account for every file (steps E–F of `review-scope.md`) and to
  use the severity/category sets from `references/code-review-standard.md`

Wait for `## REVIEW COMPLETE`. Advance state.

## Step 3 — Security Check (auto-trigger)

Build `SCOPE_DIFF` for the Step 1 scope per Step G of `review-scope.md`, then:
```bash
grep -iE "(auth|login|password|jwt|token|pii|encrypt|secret|permission|role)" <<<"$SCOPE_DIFF" | head -5
```

If no base resolves, or the diff is empty while Step 1 found reviewable files,
run the Security agent — never skip on an empty diff.

If matches found, auto-dispatch the Security agent:
- Print: "Auth/PII changes detected — running security audit automatically."

Skip security only when a non-empty diff was scanned and had no matches:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" skip security "no auth/PII changes detected"
```

## Step 3.5 — CI security report (PR reviews only)

Skip for a local diff. For a PR whose CI publishes one, pull the `vulnerability_scan` artifacts per
`skills/_shared/ci-security-report.md` — **a `success` job status is not a
result**, the job runs Trivy with `--exit-code 0` and `allow_failure: true`.

Read `trivy-report.table.txt` as well as the JSON: secret and misconfiguration
findings appear in no other artifact, and in no forge security tab. Triage into the
severity/category sets per `references/ci-security-triage.md`, separating findings
this PR introduced from ones already on the target branch.

Report `file:line` and the rule id for a secret — never the matched value.

If the pipeline ran no `vulnerability_scan` job, or its artifacts have expired,
say that in the output. Do not report it as a clean scan.

## Step 4 — Complete

Print, in this order:
1. Findings grouped by severity, each with `file:line`, category, and — for
   security findings — the security category. CI security-report findings are
   listed here too, marked introduced or pre-existing.
2. The coverage line: `Coverage: <n>/<total> files reviewed (<pct>%), <n> skipped`
   plus a reason per skipped file.
3. The verdict per `references/code-review-standard.md`: FAIL on any critical/high or
   coverage below 100%, otherwise PASS (with findings, if any).
4. The scope line if the fallback path was used.

If PR URL was provided, offer to post the review with `/post-review`.

## Common Rationalizations

| Excuse | Reality |
|---|---|
| "The diff is small, skimming is enough" | Every in-scope file ends `reviewed` or `skipped` with a reason; coverage below 100% is a FAIL. |
| "The pipeline is green, so the security scan is clean" | `vulnerability_scan` runs with `--exit-code 0`; only the artifacts say what it found. |
| "No auth keyword matched, so skip security" | The grep is a trigger, not proof — a diff touching PII fields or money logic still escalates. |
| "That finding was already on master, drop it" | Report it as pre-existing; dropping it hides a known risk. |

## Red Flags

- A verdict printed without the coverage line.
- Severity words outside the taxonomy ("minor", "nit", "should be fine").
- Findings that cite a file but no line, or a line from outside the diff.
- A secret's matched value anywhere in the output.

## Verification

- [ ] Coverage line printed, and reviewed + skipped equals the total.
- [ ] Every finding has `file:line`, a severity, a category, and the security category if `security` (and the control id when a compliance pack is installed).
- [ ] Verdict follows the standard: FAIL on any `critical`/`high` or coverage < 100%.
- [ ] PR review: CI security report read, or reported as missing/expired.
