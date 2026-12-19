---
name: tdd
description: Red-green-refactor test-driven development with tracer-bullet vertical slicing. Enforces one test → one implementation cycles, behavior-over-implementation tests, deep modules, and refactor only while GREEN. Use when user says "TDD this", "red-green-refactor", "write tests first", "drive this with tests", or is implementing a new behavior (endpoint, component, calculator, validator) in node-api / web-app / django-api / agent-service / mcp-server / ai-backoffice and wants test-first discipline rather than test-after.
metadata:
  version: 1.3.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Test-Driven Development

Red → Green → Refactor, one vertical slice at a time. Tests verify **behavior through public interfaces**, never implementation details.

Use `.claude/rules/glossary.md` for codebase names (node-api / web-app / django-api / agent-service / mcp-server / ai-backoffice), environments (qc / uat / training / prod), and ticket prefixes (EP- / LT- / AI- / DO-). Respect `.claude/rules/testing.md` for framework, location, and coverage (≥80%).

## Reference files

- [TESTS.md](TESTS.md) — good vs bad test examples
- [MOCKING.md](MOCKING.md) — when (and only when) to mock; system boundaries only
- [REFACTORING.md](REFACTORING.md) — what to look for after GREEN

For interface design and deep-module vocabulary, Call the Skill tool with "codebase-design".

## Anti-pattern: horizontal slicing

**NEVER write all tests first, then all implementation.** Bulk-written tests describe imagined behavior, test data shapes instead of user-visible outcomes, and pass while real behavior breaks.

```
WRONG (horizontal):
  RED:   test1, test2, test3, test4
  GREEN: impl1, impl2, impl3, impl4

RIGHT (vertical / tracer-bullet):
  RED→GREEN: test1 → impl1
  RED→GREEN: test2 → impl2
  ...
```

Each test responds to what the previous cycle taught you.

## Workflow

### 1. Plan (with the user)

Before any code is written:

- [ ] Confirm public interface shape (params, return type, errors raised)
- [ ] List the behaviors to test — by **what the system does**, not internal steps
- [ ] Rank: which behaviors are critical paths? Complex logic? Edge cases?
- [ ] Identify candidates for deep modules — small interface, deep implementation (Call the Skill tool with "codebase-design")
- [ ] Apply interface design: accept dependencies, return results, small surface
- [ ] Use glossary vocabulary in test names ("submits loan with null bank code", not "calls service.foo")
- [ ] Pin the slice's **Contract** and one **Worked example** before the first RED
      test — the two implementer-ready fields from
      [SPEC-FORMAT.md](../_shared/SPEC-FORMAT.md). The worked example becomes your
      tracer-bullet test's expected value; the contract is its signature.
- [ ] Get user approval

Ask: *"What should the public interface look like, and which behaviors matter most?"* You can't test everything — focus on critical paths and complex logic.

### 2. Tracer bullet

ONE test for ONE behavior end-to-end: `RED` (write test → fails) then `GREEN` (minimal code → passes). Proves the path through schema → API → UI → tests works.

### 3. Incremental loop

For each remaining behavior, repeat `RED → GREEN`. One test at a time; only enough code to pass the current test; don't anticipate future tests; name tests by observable behavior.

### 4. Refactor (only while GREEN)

After tests pass, scan for [refactor candidates](REFACTORING.md):

- [ ] Extract duplication
- [ ] Deepen modules — move complexity behind a smaller interface
- [ ] Apply SOLID where natural, not preemptively
- [ ] Re-run the test suite after **each** refactor step

**Never refactor while RED.** Reach GREEN first.

## Per-cycle checklist

```
[ ] Test describes behavior, not implementation
[ ] Test uses public interface only (no private method probes, no DB queries to verify)
[ ] Test would survive an internal refactor
[ ] Implementation is minimal for this test
[ ] No speculative features added
[ ] Mocks limited to system boundaries (see MOCKING.md)
```

## Composition

- `/feature` orchestrates plan → code → test → review → security. Inside its **code** and **test** steps, drive the work with this skill rather than batching tests at the end.
- `/bugfix` consumes `.devkit/diagnose.md` and adds a regression test before the fix — that regression test is the RED in cycle 1.
- After all cycles pass, run `/review` to catch missed edge cases or test smells before committing.

## Coverage gate

Per `.claude/rules/testing.md`, the minimum is **80% lines, functions, branches**. Run the project's coverage command (`jest --coverage`, `pytest --cov`, etc.) before declaring done.

## Common Rationalizations

| Excuse | Reality |
|---|---|
| "Writing the test after is faster" | A test written after describes the code you wrote; use `/test-driven-development` and say so. |
| "I'll write all the tests up front" | Horizontal slicing — the tests describe imagined behavior. One test, one implementation. |
| "Mocking the repository makes it pass" | Mocks stop at system boundaries (MOCKING.md); a mocked collaborator hides the bug. |
| "It passed first time, move on" | A test never seen failing proves nothing. Watch it go RED. |

## Red Flags

- Production code written before a failing test was run.
- Several new tests added in one cycle.
- Assertions on private calls, DB rows, or call counts instead of outcomes.
- `.only`, `xit`, `skip`, or `@pytest.mark.skip` left in the diff.

## Verification

- [ ] Every planned behavior has a test that was observed failing, then passing.
- [ ] Full suite green after the last refactor step.
- [ ] Coverage ≥ 80% from the project's own command, with the number quoted.
