# Coding Style

> Naming rules live in [meaningful-names.md](./meaningful-names.md). Design principles (SOLID, KISS, YAGNI, DRY) live in [design-principles.md](../references/design-principles.md). This file covers structure: immutability, file size, error handling.

Before adding an abstraction, class hierarchy, or extension point, open
[design-principles.md](../references/design-principles.md) and [paradigms.md](../references/paradigms.md).

## Immutability (CRITICAL)
Always create new objects, never mutate existing ones.
Wrong: modify an object field in place.
Correct: return a new copy with the changed field.

## File Organization
- 200-400 lines typical, 800 max
- Organize by feature/domain, not by technical type (not /models, /views)

## Comments

**Default to no comment.** Clear, short code needs none — a good name and a small
body already say what a comment would. Write one only when it carries information
the code genuinely cannot, then keep it to the fewest lines that do the job
(usually one, rarely more than two).

A comment earns its place when it records:
- **Why**, where the *why* is non-obvious — a constraint, a consequence, or a
  rejected alternative a reader would otherwise undo.
- A **non-local dependency** — behaviour coupled to something in another file
  that the reader can't see from here.
- A **deliberate oddity** — a workaround, an ordering requirement, a spec/legacy
  quirk that looks like a mistake.

Never write a comment that:
- Restates the code, or repeats the function/parameter/variable name.
- Narrates the obvious (`// loop over users`, `// return the result`).
- Re-describes a signature the types already state.
- Is commented-out code — delete it, git has the history.

### Length must be proportionate

A comment longer than the code it introduces is a smell. If the explanation is
genuinely that long, the detail belongs in the PR description or the ticket, not
above a one-line branch.

❌ Five lines of prose for a seven-line function:
```
/**
 * A presigned upload must target the bucket the document is served from:
 * public types are read back as static CDN URLs off the public bucket
 * (see getDownloadSignedUrl), so writing them to the private bucket leaves
 * that URL permanently 404.
 */
```

✅ Same information, one line — keep only the part the code can't say:
```
// Public types are served from the public bucket; uploading elsewhere 404s.
```

✅ And when the code is already clear, no comment at all:
```
if (documentType.isFilePublic === true) { … }
```

### Applies to generated code too

These rules bind AI-generated and human-written code equally. When generating or
reviewing a change, re-read every comment added and delete the ones that don't
meet the bar above — verbose scaffolding comments are a common AI failure mode.

## Error Handling
- Handle errors explicitly at every level
- Never silently swallow errors — at minimum log them
- UI code: user-friendly messages
- Server code: detailed context in logs

## Lint Suppressions
- Every `eslint-disable`, `noqa`, `# type: ignore` or `@ts-expect-error` names the exact rule and a reason, on the narrowest scope (one line, never a whole file without cause)
- Never add a file or folder to a lint ignore list to make it pass; ignored files skip the lint hook entirely

## Runtime Tuning and Shared Infrastructure
- Network timeouts, retries and TTLs come from config/env with a default, not a code constant; size timeouts for the callee's cold start
- Keys on shared Redis, queues or caches (dedupe, lock, cache) carry the env stage: `<service>:<stage>:<purpose>:<id>`

## Input Validation
- Validate all user input at system boundaries
- Schema-based: Yup for TypeScript, Pydantic for Python
- Fail fast with clear error messages

## Code Quality Checklist
- [ ] Functions < 50 lines
- [ ] Files < 800 lines
- [ ] No deep nesting (> 4 levels)
- [ ] Every error handled explicitly
- [ ] No hardcoded values — use constants or config; timeouts, retries and TTLs from config
- [ ] Every lint suppression names its rule and a reason
- [ ] No mutation of existing objects
- [ ] Every comment earns its place — none restate the code, none longer than the code they introduce
