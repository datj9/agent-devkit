---
name: debugging
description: Fast first-look triage for an error, test failure, or broken build — three questions and 2-3 hypotheses before touching code. Use when the user says "why is this failing", "quick look at this error", "what's wrong here" for something that looks like a fast fix. Escalate to `/diagnose` (the six-phase loop) when the bug resists a quick hypothesis, is flaky, or needs a written root-cause report for `/bugfix`.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Quick Debug Triage

A fast first pass for bugs that look shallow. If two rounds of hypothesis
testing don't land, stop and run `/diagnose` instead — its six-phase loop
builds a proper feedback loop and writes `.devkit/diagnose.md` for `/bugfix`
to consume. Don't keep guessing past that point.

## 1. Reproduce

- What's the exact error message or unexpected behavior?
- Which environment: local, CI, or a deployed environment?
- Which layer is failing — UI not rendering, API erroring, data wrong?

## 2. Hypothesize

List 2-3 plausible causes based on the stack trace or behavior before changing
anything. Don't edit code to "see what happens."

## 3. Eliminate

Test each hypothesis in order. Add targeted logging at state boundaries to
confirm or rule one out.

## 4. Fix

Once the root cause is confirmed:
- Write a failing test that reproduces the bug (see `skills/tdd`).
- Apply the minimal fix.
- Verify the test passes.

If you're still guessing after step 3, hand off to `/diagnose`.
