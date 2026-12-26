---
name: report-issue
description: Files an issue in the configured tracker (GitHub, GitLab or Bitbucket issues, Jira, Linear, Notion, or a local markdown file) when the agent hits a real blocker in the project it is working on - a bug, broken CI, missing dependency, or a decision it cannot make safely. Classifies the issue (label + severity) from session evidence, and when classification or ownership is genuinely unclear it tags an engineer to decide instead of guessing. Always drafts and gets confirmation before filing. Use when the user says "file an issue", "report this", "raise a ticket", "log this blocker", "open an issue for this", or when you are stuck and need a human decision recorded.
metadata:
  version: 2.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Report Issue

File a classified issue for a real problem in the current project, in the tracker
`.devkit/config.json` names (`tracker`; default: the forge's own issues). When you
cannot classify or decide confidently, **tag an engineer** - never invent a
severity, owner, or root cause you are not sure of.

> Forge access: follow `skills/_shared/forge-access.md`. Tracker routing:
>
> | `tracker` | How it is filed |
> |---|---|
> | unset, `github-issues`, `gitlab-issues`, `bitbucket-issues` | `.claude/bin/devkit-forge create-issue` (forge adapter) |
> | `jira`, `linear`, `notion` | that tool's MCP server or CLI; if none is connected, ask the user |
> | `none` | `devkit-forge create-issue` writes `.devkit/issues/<stamp>-<slug>.md` |

## Guardrails (read first)

- **Filing publishes outside the session - confirm before posting.** Show the full draft and
  wait for the user's OK. An issue is outward-facing; do not create it silently.
- **Never file a duplicate.** Search the tracker first for the title keywords
  (forge issue search, the tracker's MCP search, or `.devkit/issues/` for `none`),
  open and closed if the error is recurring. If a matching issue exists, add one
  comment there - or just report the URL - instead of opening a new one. File at
  most ONE issue per blocker per session; a failed create is verified against the
  issue list before any retry.
- **Don't assume - tag instead.** Can't confidently pick a label, severity, or
  owner? Say so in the body and `@`-mention an engineer. A tagged "needs triage"
  issue beats a confidently-wrong one.
- **Never leak secrets or PII.** Step 4 scrubs the draft mechanically, but you are
  still responsible for not pasting tokens, keys, customer data, or full internal
  stack traces in the first place. Quote only the minimal error text needed.

## Step 1 - Capture from session evidence

Build the issue from what actually happened - do not fabricate symptoms.

- **Project**: `.claude/bin/devkit-forge remote` -> forge, host, repo.
- **Title**: one specific line ("`yarn codegen` fails on enum drift in the api package", not "build broken").
- **Body**: what you were doing · expected vs actual · the minimal error output ·
  involved `file:line` · how to reproduce · what you already ruled out.

## Step 2 - Classify

Pick **one** label by the dominant signal, plus a severity:

| Signal | Label |
|---|---|
| Crash, wrong output, regression | `bug` |
| CI, pipeline, deploy, infra | `devops` |
| Dependency, tooling, config drift | `chore` |
| Auth, PII, secret, vuln (also run `/audit` thinking) | `security` |
| Missing or wrong docs | `docs` |
| **Requirement / design decision needed** | `question` -> **tag an engineer (Step 3)** |

Severity: `blocker` (work stopped) · `high` · `medium` · `low`.

If two labels fit equally, or you are unsure of severity, treat it as unclear and
go to Step 3 - do not pick the more convenient one.

## Step 3 - Tag an engineer when unclear

Find a candidate owner for what the issue touches, in order:

1. `CODEOWNERS` entry for the involved path.
2. Recent authors: `git log -n 5 --format='%an <%ae>' -- <file>`.
3. Project members on the forge or tracker (its member list / MCP user search).

Resolve to a tracker `@handle`. If you cannot map an author to a handle
confidently, **ask the user** who to tag - do not guess a username. In the body,
state plainly what you could not decide and ask that person to confirm
label / severity / next step, and `@`-mention them in the body so they get notified.

## Step 4 - Scrub, draft, confirm, file

**Write the body to a tempfile - never inline it on the command line.** Session
error text routinely contains backticks, `$(...)`, and quotes a shell re-parses;
inlining risks command injection and mangled issues. The file is also what the scrub
grep operates on.

```bash
BODY_FILE="$(mktemp -t devkit-issue.XXXXXX.md)"   # write the drafted body into it
# Scrub for secrets/PII before showing the draft; if any line matches, redact + re-check.
grep -nEi 'glpat-[A-Za-z0-9_-]+|gh[pousr]_[A-Za-z0-9]{20,}|ATBB[A-Za-z0-9]+|PRIVATE-TOKEN|Authorization:|Bearer +[A-Za-z0-9._-]+|AKIA[0-9A-Z]{16}|password[=:]|secret[=:]|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' "$BODY_FILE"
```

Show the full draft (title, labels, severity, assignee/tag, body), get an explicit OK,
then file - reading the body from the file:

```bash
.claude/bin/devkit-forge create-issue --title "${TITLE}" --body-file "$BODY_FILE" \
  --label "${LABEL}" --label "${SEVERITY}"
rm -f "$BODY_FILE"
```

For `jira` / `linear` / `notion` the command exits 2 and names the tracker: file it
through that tool's MCP server instead, with the same title, labels and body.
Bitbucket issues have no free-form labels; put label and severity in the body.

## Step 5 - Report

Print the issue URL (or local file path) the command returns. If an engineer was tagged, say who and what decision
you asked them for, so the user can follow up.

## Out of scope

Files an issue; does not fix it. To debug -> `/diagnose`; to break a PRD into tickets ->
`/to-issues`; to post review findings on a PR -> `/post-review`.
