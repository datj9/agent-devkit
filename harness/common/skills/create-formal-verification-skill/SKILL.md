---
name: create-formal-verification-skill
description: Finds the code where a bug costs the most and tests reach the least, formally verifies one property of it with the cheapest fitting tool (TLA+, an SMT-backed verifier, a proof assistant), and leaves a project-local skill that rechecks it.
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: cursor/plugins@37a77f7
---

# Create a formal verification skill

A test checks the cases someone thought to write. Formal verification checks
every case in a stated scope: every order of steps in a model, every input up
to a bound, or every input. This skill finds where that matters most,
verifies one property there, and leaves a project-local skill that lets the
next agent check a change against it. Write that skill for an agent who reads
it cold, mid-change. The user must be able to trust the result and act on it
without learning the verification language.

> Adapted from pstack (MIT, see `LICENSE.pstack`). Provenance: `UPSTREAM.md`.

## Choose the target from the code

Answer from the codebase; ask the user only what you cannot observe. If the
user named an area or a bug, start there.

A good target is a promise the code makes, where a break harms users and tests
rarely reach the breaking case: concurrency, retries, state machines,
idempotency, parsers, money arithmetic, unsafe code. Choose the strongest such
target, not the easiest to verify.

## Let the question choose the tool

Pick the tool that answers the question at the lowest cost.

- "Can events happen in a bad order?" -> a model checker over a small model of
  the design. TLA+ is the default in any language.
- "Does the code itself behave for every input?" (memory safety, overflow, a
  data-structure invariant) -> a verifier that runs on the code.
- No verifier for this language -> say so, and property-test the real code with
  generated inputs, not a hand model of the function.
- Must hold at every size, a bound is not enough -> may need a proof.

Prefer a tool the repo's developers can install and run; tell the user why
you chose it.

## What makes it good

Read [QUALITY-BAR.md](QUALITY-BAR.md) before modeling. In short: true to
the code, seen failing on a broken variant, findings never weakened away,
honest about bounds, readable without the tool, cheap to rerun, and pinned
to a sync commit.

## Generate the verify skill

Write it to the repo's project skill dir (`.claude/skills/` for Claude Code,
`.agents/skills/` for Codex and dsh) with frontmatter naming the area and when
to use it; without frontmatter it never registers. From the skill alone, the
next agent must be able to tell whether a change touches the verified code,
run the check, tell a real bug from a modeling error, and update the model
when a change is intended. Include the coverage record and sync commit, and
tell the next agent to move the sync commit only after confirming the model
describes the code at the new commit. Real commands, paths, nouns; no
placeholders.

## Prove it before you hand off

Follow the generated skill once, as the next agent would, on a scratch change
that breaks the property in the real code. It must catch the break. Drop the
scratch change and confirm the check is back where it started: passing, or
failing only on the findings you will report. If it misses the break or a step
does not run, fix the skill or the model, not the scratch change.

## Hand off

Tell the user what you verified, the tool and why, the bounds, what the check
found in plain words, how to run it, and what it does not cover. Suggest a
second target only if you found a close one. When covered code changes without
a recheck, rerun this skill on that area to bring the model back in line.

## Common Rationalizations

| Excuse | Why it is wrong |
| --- | --- |
| "The model passes, ship it" | A pass you never saw fail proves nothing. Break it first. |
| "Tweak the invariant so it holds" | That hides the bug the run found. Report the counterexample. |
| "Easier target first" | The value is in the hardest promise; an easy proof buys little. |

## Verification

- [ ] Each property was shown failing on a broken variant of the real code.
- [ ] Generated skill records covered files and a sync commit.
- [ ] Handoff states bounds, assumptions, and what is not covered.
