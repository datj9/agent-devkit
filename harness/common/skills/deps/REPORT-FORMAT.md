# Report Format

Output schema for `.devkit/deps-report.md`, written by `/deps` Step 5.

## Header block

```
# Dependency report — <repo>

- Ticket: <ticket>, or `none (ticketless upgrade)`
- Branch: chore/<ticket>, or chore/deps when ticketless
- Base branch: <base>
- node (yarn/npm): <kept> kept, <held> held, <manual> manual
- python (uv/poetry/pip): <kept> kept, <held> held, <manual> manual
- Verify mode: `per-package` | `batched` | `final-only`
- Remaining HIGH/CRITICAL CVEs: <count>
```

One counts line per ecosystem the run touched. Omit ecosystems with no matched
lockfile.

The verify-mode line is not optional. A `batched` or `final-only` PASS is weaker
evidence than a `per-package` one - the report has to say which it is, the same
way a review says when it fell back to a plain `git diff` scope. When the run
synced a version set already verified on another branch, name that branch.

## Table

| Column | Meaning |
|---|---|
| package | Package name |
| ecosystem | `node` or `python` |
| from | Version before the run |
| to | Target version (in-range for KEPT/HELD; next-major-or-later for MANUAL rows) |
| bump | `patch`, `minor`, or `major` |
| CVE | CVE id addressed, or `—` if none |
| status | `KEPT`, `HELD`, `MANUAL-MAJOR`, or `MANUAL-SECURITY` |
| note | Commit SHA (KEPT), first failing line (HELD), or a short reason |

### Status values

- `KEPT` — upgraded, verified, committed. `note` = the commit SHA.
- `HELD` — upgrade attempted, verify failed, reverted. `note` = the first
  failing line captured from the verify command.
- `MANUAL-MAJOR` — a major bump held under default policy (minor/patch only).
  `note` = short reason, e.g. `breaking`.
- `MANUAL-SECURITY` — a HIGH/CRITICAL CVE fixable only by a major bump; needs
  user confirmation, never auto-applied. `note` = the CVE id.

## Example

```
| package | ecosystem | from | to | bump | CVE | status | note |
|---|---|---|---|---|---|---|---|
| lodash | node | 4.17.20 | 4.17.21 | patch | CVE-2021-23337 | KEPT | a1b2c3d |
| jest | node | 29.7.0 | 30.0.0 | major | — | MANUAL-MAJOR | breaking |
```
