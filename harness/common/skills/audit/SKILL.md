---
name: audit
description: Runs an ISO 27001 security audit (controls A.9 access control, A.10 cryptography, A.12.4 logging, A.14.2 secure development) and a dependency CVE scan against the project's package manager, then writes a per-control PASS/FAIL report to .devkit/security-audit.md and optionally posts findings to a GitLab PR comment. Use when the user says "audit", "ISO 27001", "compliance check", "scan dependencies", or before merging to master/uat/training. For multi-phase vulnerability hunting with findings.json, use /security-audit instead.
disable-model-invocation: true
metadata:
  version: 3.1.1
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Audit Workflow

Run ISO 27001 security checks and package vulnerability scan.

> GitLab access: Follow `skills/_shared/forge-access.md` for auth.
> Scope + checklist resolution: `skills/_shared/review-scope.md`.
> Severity, coverage, and verdict rules: `references/code-review-standard.md`.
> CI security artifacts: `skills/_shared/ci-security-report.md`.

## Step 1 — Determine Scope

Check input:
- If a PR URL (any forge): fetch the PR metadata with `.claude/bin/devkit-forge meta <url>`, then its diff
- If no URL: use local diff or scan entire project

Resolve the file list deterministically — steps A–C of
`skills/_shared/review-scope.md`, with the security-only rule pack:

```bash
ocr delegate rule --format json --rule .opencodereview/security-rule.json <path>...
```

That pack overrides the project layer entirely, so the audit sees only security
checks — no style or naming noise competing for attention.

Initialize state:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" init audit <ticket-or-mr-id>
```

## Step 2 — Security Agent

Dispatch Security agent:
- Runs both ISO 27001 controls AND package vulnerability scan
- Prompt: "Audit the code changes. Run both ISO 27001 checks and dependency scan. Write to .devkit/security-audit.md."
- Pass the resolved file list and the security rule text; require every file to
  end as reviewed or skipped-with-reason
- For a PR whose CI publishes one, also pull the `vulnerability_scan` artifacts per
  `skills/_shared/ci-security-report.md`. The job is green by construction, and
  its secret + misconfiguration findings appear in no forge security tab — a dependency
  scan that reads only the package manager's audit will miss them

Wait for `## AUDIT COMPLETE`. Advance state.

## Step 3 — Complete

Print the audit summary: per-control PASS/FAIL, findings with `file:line` +
control + severity, the coverage line, and the verdict.
If PR URL was provided, offer to post audit as PR comment.

```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" complete
```
