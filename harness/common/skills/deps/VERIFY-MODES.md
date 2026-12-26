# Verify Modes

How thoroughly `/deps` Step 4 verifies each upgrade, and how a multi-target run
keeps release branches in step with the primary base.

## The three modes

Verification is the expensive half of `/deps`. On node-api one pass is
`yarn codegen && yarn test && yarn lint` ≈ 3-7 minutes, so 59 packages verified
individually is 3-7 hours. Pick the mode with the user in Step 3, before the loop
starts — never switch silently mid-run.

| Mode | What runs | Cost (59 pkgs, node-api) | Attribution on failure |
|---|---|---|---|
| `per-package` (default) | Full verify after every package | ~3-7 h | Exact — the failing package is named |
| `batched` | Full verify once per group | 3-7 min per group | Group-level, then bisect |
| `final-only` | Full verify once, after all upgrades | one pass (8 min measured) | None — bisect the whole set |

**`per-package`** is the default and the only mode that produces per-package
evidence. Use it when the set is small, when any bump is security-driven, or when
the branch targets `master`/`prod`.

**`batched`** groups packages that share an upstream (`@aws-sdk/*`, `@babel/*`,
`@graphql-codegen/*`) or a role (all `@types/*`). On a group failure, split the
group in half and re-verify each half until the culprit is isolated, then mark
only that package HELD and keep the rest. Still one commit per package.

**`final-only`** applies every upgrade, then verifies once. Use it when the same
version set has already been verified per-package on another branch — the
release-branch sync below is exactly this case. Do not use it for a first-time
upgrade of an unverified set.

## Bisecting a batched or final-only failure

1. Revert per-file with the matrix's "Revert one pkg" command for the
   ecosystem (manifest + lockfile, then reinstall).
2. Split the set in half. Re-apply and verify each half on its own.
3. Recurse into every half that fails — there can be more than one culprit. A
   clean half is kept as-is.
4. Both halves green but the whole set red means an interaction: re-apply one
   half, then add the other half's packages one at a time until it goes red.
5. Mark each isolated package HELD with its first failing line; keep the others.

Never leave a failed batch committed "to fix later" — a red branch is not a
deps report.

## Multi-target runs

When one pass must land on several base branches (e.g. `develop`, `staging`, `release`),
suffix the branch per target (`chore/deps`, `chore/deps-staging`, `chore/deps-release`),
each cut off its own base.

Two shapes, and they are not interchangeable:

- **Independent upgrade** — each branch is scanned and upgraded on its own. Use
  when the branches have genuinely diverged in dependencies.
- **Sync to the primary base** — the primary base (usually `develop`) runs the
  full `per-package` loop; the release branches then apply *the same resolved
  version set* and verify `final-only`. The primary run already proved each
  version works on its own (version evidence); the target run proves the set
  works on that branch's tree (tree evidence). Each needs only its own pass. Say
  so in the PR description rather than implying per-package rigour.

### Sync excludes base-only tooling

A sync copies **dependency versions**, never the whole `package.json`. The
primary base routinely carries dev tooling tied to work that has not been
promoted — a lint helper, a codemod, scripts pointing at a directory that exists
only there. Copying the file wholesale ships scripts that fail on first run.

Diff the two `package.json` files, and for every entry present only on the
primary base, confirm the paths it references exist on the target before
including it. Anything that does not is excluded and named in the PR
description, so the omission reads as a decision rather than an oversight.

### Verify each target against its own suite

A release branch has its own source tree and its own baseline test count. Verify
on that branch — never assume a green primary base means a green target, and
record each branch's own numbers in its PR.
