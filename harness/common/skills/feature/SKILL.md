---
name: feature
description: Takes a raw idea or epic to a reviewed PR by orchestrating a full delivery pipeline (plan → spec gate → code → test → review → security audit) with specialized agents in sequence, writing artifacts to .devkit/. Use when the user says "build feature X", "add capability Z", "ship a new endpoint/page/module", or hands off a PRD / EP-... epic to execute end-to-end; for an already-specced ticket use /implement.
disable-model-invocation: true
metadata:
  version: 2.4.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Feature Workflow

End-to-end feature development with agent orchestration.

## Step 1 — Initialize

Ask for:
1. Ticket ID (e.g., PROJ-754 for the driving PRD, PROJ-8451 for an engineering task, PROJ-269 for AI work, PROJ-152 for devops — see glossary.md) or feature description
2. Coder mode: "Should I write the code, or will you? (auto/engineer)"
   - Check memory `devkit-coder-mode` for default. If set, offer as default.

Initialize state:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" init feature <ticket-id> --coder <mode>
```

Parse the JSON response. Save coder mode to memory if first time.

## Step 2 — Planner

Dispatch the Planner agent:
- Agent type: planner (from agents/planner.md)
- Prompt: "You are the Planner agent. Read the ticket description: <description>. Follow your agent instructions. Write the plan to .devkit/plan.md."

Wait for `## PLAN COMPLETE` in response.
Then advance state:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" advance
```

## Step 2.5 — Spec Gate

Block thin specs before any code is written. Dispatch the Spec Reviewer agent:
- Agent type: spec-reviewer (from agents/spec-reviewer.md)
- Prompt: "You are the Spec Reviewer agent. Check .devkit/plan.md against the spec checklist. Follow your agent instructions."

- If it prints `## SPEC NEEDS WORK`: re-dispatch the **Planner** with the listed
  missing fields to amend `.devkit/plan.md`, then re-run the gate. Do not advance
  to the Coder until `## SPEC OK`. (In `engineer` coder mode, surface the gaps to
  the user and let them fix the plan before continuing.)
- On `## SPEC OK`, advance state:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" advance
```

## Step 3 — Coder or Engineer Pause

**If coder_mode == auto:**
Dispatch the Coder agent:
- Agent type: coder (from agents/coder.md)
- Prompt: "You are the Coder agent. Read .devkit/plan.md and implement it. Follow your agent instructions."

Wait for `## CODE COMPLETE`.

**If coder_mode == engineer:**
Print: "Your turn to code. The plan is in .devkit/plan.md. Say 'done' when ready to continue."
Wait for user to say "done".

Then advance state:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" advance
```

## Step 4 — Tester

Dispatch the Tester agent:
- Agent type: tester (from agents/tester.md)
- Prompt: "You are the Tester agent. Read .devkit/plan.md and the git diff. Write tests. Follow your agent instructions."

Wait for `## TESTS COMPLETE`. Advance state.

## Steps 5 + 6 — Reviewer and Security (parallel)

The two are independent — dispatch both agents in **one message** so they run concurrently:
- Agent type: reviewer (from agents/reviewer.md)
  - Prompt: "You are the Reviewer agent. Review the git diff. Write review to .devkit/review.md. Follow your agent instructions."
- Agent type: security (from agents/security.md)
  - Prompt: "You are the Security agent. Audit the git diff. Write report to .devkit/security-audit.md. Follow your agent instructions."

Wait for both `## REVIEW COMPLETE` and `## AUDIT COMPLETE`, then advance state twice (review, then security).

If either verdict is NEEDS FIXES or FAIL, print the findings and ask:
"Review/security found issues. Fix them now, or finish anyway?"

## Step 7 — Complete

```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" complete
```

Print summary:
- Steps completed / skipped
- Review verdict
- Security verdict
- Suggest: "Run /git-workflow to create branch and PR."

## Common Rationalizations

| Excuse | Reality |
|---|---|
| "The spec is clear enough, skip the gate" | The gate exists because a weak coder fills gaps wrong. No Coder before `## SPEC OK`. |
| "Review found issues, fix them after security" | Ask the engineer; never continue past NEEDS FIXES silently. |
| "Nothing sensitive changed, skip security" | Skips go through `devkit-state.sh skip` with a reason, never by omission. |

## Red Flags

- A step that did not run, with no `devkit-state.sh skip` reason.
- A summary verdict that is not in `.devkit/review.md` or `.devkit/security-audit.md`.
- The Coder reading files the plan does not list.

## Verification

- [ ] `.devkit/plan.md` passed the spec gate.
- [ ] `.devkit/review.md` and `.devkit/security-audit.md` exist and carry verdicts.
- [ ] Every skipped step has a recorded reason, listed in the summary.

## Skipping Steps

If engineer says "skip" at any step:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" skip <step-name> "<reason>"
```
Print the warning from the JSON response. Continue to next step.

## Pausing

If engineer says "pause" or context monitor triggers:
```bash
"${CLAUDE_PLUGIN_ROOT}/bin/devkit-state.sh" checkpoint "<reason>"
```
Print: "Workflow paused. Run /resume to continue."
