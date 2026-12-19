---
name: no-comments
description: Runs a Comment Sicko pass over the diff that deletes comments, flags the code they excuse, fixes what it accepts, and offers to encode claimed constraints as types, tests or lints.
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: cursor/plugins@37a77f7
---

# No comments

Spawn Comment Sicko, then act on what it finds. Defer to its fresh view: it
has not seen the reasoning that produced the comments, which is the point.

> Adapted from pstack (MIT, see `LICENSE.pstack`). Provenance and local
> changes: `UPSTREAM.md`.

## Scope

Use the files or diff the user named. Otherwise use the current diff against
the base branch (default `main`, else `master`), including the working tree.

## Steps

1. **Spawn the hunter.** Start one subagent (Agent/Task tool, general-purpose)
   whose brief is the full text of [COMMENT-SICKO.md](COMMENT-SICKO.md) plus
   the scope. Do not restate or soften its rules. A tool without subagents
   runs it as a separate pass with that file as the only brief.
2. **Audit its report and diff.** Reject:
   - edits to application code, or anything outside the scope;
   - deletions of comments its exception list protects;
   - `MUST KILL` flags whose stated reason is false;
   - flags that treat deliberately kept code as guilty.

   Reshape flags on surprises in our own code stay actionable; do not restore
   those comments. A keep survives only with proof that it explains something
   we cannot change. Check for scoped lint or TypeScript suppressions it
   missed: a suppression that hides a correctness or safety rule is a
   `MUST KILL`. Before accepting a thin `IMPORTANT` / `do not remove` kill or
   keep, trace its symbol (callers, `git log -L`, `git blame`, the linked
   issue). An ambiguous kill stays killed; a refuted or still-ambiguous keep
   is deleted. Revert and rerun one rejected report with the failure named;
   if the rerun is also rejected, report it open and fail `/no-comments`.
3. **Fix trivial flags directly**: delete the dead path, drop the unused
   parameter, call the real API. If any accepted flag needs a new shape, call
   the Skill tool with "codebase-design" once for the whole accepted set and
   the code around it. Stop at the sketch; step 4 implements.
4. **Fix the root cause, smallest change in scope.** Remove every workaround
   the flags named. If the root cause sits outside the scope, land the
   smallest in-scope fix and report the rest open. Never bolt on a guard that
   hides the symptom.
5. **Constraint comments** (`do not remove`, `do not change wording`, `talk to
   X before changing`): leave keeps about things we cannot change. For the
   rest, offer the cheapest in-scope encoding (a type, a runtime assert, a
   test, a CI lint) and wait for the user to approve. Unattended runs need
   approval given up front. Approved: encode it, then delete the comment. Not
   approved: delete it and report the constraint as unenforced.
6. **Run the project's checks** (lint, typecheck, tests) on the result.
7. **Report**: deletion count, restored comments, reruns, the design sketch,
   fixes, encodings offered and landed, unenforced constraints, open work.

## Out of scope

- Not `/code-simplification` (behavior-preserving complexity cuts) and not
  `/review` (the MR gate). Run those separately if you need them.
- Never writes or rewrites docs, READMEs, or doc comments that define a public
  API contract.

## Common Rationalizations

| Excuse | Why it is wrong |
| --- | --- |
| "This comment is helpful context" | If the code needs prose to be understood, the code is the bug. Flag the symbol. |
| "It says IMPORTANT, better keep it" | The tag is a claim, not proof. Trace it; only a proven external constraint stays. |
| "Shorter comment is a compromise" | Polishing a workaround into a shorter excuse keeps the workaround. Delete it. |

## Red Flags

- Application code changed in step 1, or files outside the scope touched.
- A `MUST KILL` flag with no exact symbol named.
- Comments restored without a cited external constraint.

## Verification

- [ ] Every remaining comment matches an exception in COMMENT-SICKO.md.
- [ ] Project checks pass on the final diff.
- [ ] Report lists every unenforced constraint and every open root cause.
