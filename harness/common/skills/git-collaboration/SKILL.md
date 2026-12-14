---
name: git-collaboration
description: Etiquette for the MR review lifecycle — responding to review comments, keeping a branch current, and resolving conflicts collaboratively. Use when the user says "how should I respond to this review comment", "rebase onto master", "resolve this conflict", or "the reviewer left comments". For creating a branch, writing a commit, or opening the MR itself, use `/git-workflow` instead.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Git & MR Collaboration Etiquette

Covers what happens *after* an MR is open — not branch/commit/MR creation
(that's `/git-workflow`) and not the review content itself (that's `/review`).

## 1. Responding to Review Comments

- Address every comment — either with a fix commit or a reply explaining why
  not, before re-requesting review.
- Reply on the thread itself so the reviewer sees the resolution in context,
  not buried in a general MR comment.
- Don't resolve a thread you didn't actually address.

## 2. Keeping a Branch Current

- Rebase onto the base branch (not merge) to keep history linear, unless the
  team's convention for this repo says otherwise.
- Re-pull the base with `--ff-only` before rebasing — never rebase onto a
  stale local base.
- After a force-push from rebase, tell reviewers so they know to re-diff
  rather than re-review from scratch.

## 3. Resolving Conflicts

- Resolve conflicts locally, never in the GitLab web editor for anything
  beyond a trivial one-line change — the web editor bypasses local hooks and
  pre-commit checks.
- After resolving, re-run the test suite before pushing — a clean merge
  doesn't guarantee correct behavior.
- If a conflict touches logic (not just adjacent lines), flag it for a second
  look rather than resolving silently.

## 4. Repository Security

- Never commit secrets (API keys, passwords, `.env` files) while resolving
  conflicts or amending commits.
- If a secret was committed, rotate it immediately — rewriting history alone
  is not sufficient once it's been pushed.
