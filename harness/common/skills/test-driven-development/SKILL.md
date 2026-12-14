---
name: test-driven-development
description: Lightweight test-after checklist for adding coverage to code that already exists — not the strict red-green-refactor loop. Use when the user says "add tests for this", "write tests for the existing code", or wants coverage without full TDD discipline. For test-first development on new behavior, use `/tdd` (tracer-bullet, RED before code, Test Intent Records) instead.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Test-After Coverage

Adding tests to code that already works, without the strict test-first
discipline of `/tdd`. Use `/tdd` instead when building new behavior — writing
tests after the fact for code that doesn't exist yet just means guessing at
the interface twice.

## Before Writing a Test

For each test, know:
- **Contract**: what observable behavior or side effect it proves.
- **Fault**: what regression it would actually catch — a test that can't fail
  on a plausible bug isn't testing anything.
- **Layer**: the smallest honest unit — function, component, or integration
  boundary.

## Loop

1. Run the project's lint/type checks and look at nearby tests for the
   existing pattern (framework, assertion style, mocking convention).
2. Write the test against current behavior — happy path, then edge cases
   (null/empty, error state, boundary values).
3. Run it. If it fails, the code has a bug — decide whether to fix the code or
   the test expectation; don't write a test that just encodes broken behavior.
4. Refactor only while green.

## Framework Notes

- **React (Jest + React Testing Library):** query by accessible role/text
  (`getByRole`, `getByText`), not test IDs or DOM classes. Test what the user
  sees, not internal state.
- **Node.js (Jest):** mock external APIs, database boundaries, and third-party
  services at the boundary; assert the arguments passed to mocks, not just
  that they were called.

Cover: happy path, empty/null input, error state, boundary values.
