# Examples

Worked runs of `/deps`. Workflow itself: `SKILL.md`.

## Single target, per-package

`/deps DO-152` in node-api. Step 0: ticket present, tree clean, base = `develop`.
Step 1 detects `yarn.lock` -> node/yarn Berry. Step 2 shows `axios 1.6.2 -> 1.7.9
(minor)`, `lodash 4.17.20 -> 4.17.21 (patch, CVE-2021-23337 high, fixAvailable
in-range)`, `jest 29 -> 30 (major)`. Step 3 proposes axios + lodash, holds jest.
Step 4: branch `chore/DO-152` off develop; `yarn up 'lodash@4.17.21'` -> `yarn
test` green -> `git status --porcelain` shows only package.json + yarn.lock ->
commit `chore(deps): [DO-152] bump lodash to 4.17.21 (CVE-2021-23337)`. Repeat
for axios. Step 5 `.devkit/deps-report.md`: KEPT [axios 1.7.9, lodash 4.17.21],
MANUAL-MAJOR [jest 30], remaining CVEs 0. Next: `/git-workflow`.

Bare `/deps` in the same repo runs identically on branch `chore/deps`, committing
`chore(deps): bump lodash to 4.17.21 (CVE-2021-23337)` and opening the MR as
`chore(deps): upgrade node dependencies`.

## Multi-target sync (develop + qc + uat)

`/deps` in node-api, then "open MR to develop, qc, uat". develop is CVE-clean; qc
and uat both still resolve a vulnerable transitive pinned away on develop.

- **develop** — scan finds 59 in-range bumps. Mode `per-package`: 55 KEPT (one
  commit each), 4 HELD. Branch `chore/deps`, MR `chore(deps): upgrade node
  dependencies`.
- **qc / uat** — the user wants them level with develop, not independently
  upgraded. Branch `chore/deps-qc` off `qc`, `chore/deps-uat` off `uat`. Each
  gets the CVE pin as its own commit, then the same 55 resolved versions applied
  as one commit and verified `final-only` — the versions already carry
  per-package evidence from the develop run.
- **Excluded from the sync** — develop also carried a dev dependency plus two
  scripts pointing at a directory that exists only on develop. Copying
  `package.json` wholesale would have shipped scripts that fail on first run, so
  they are left out and named in the MR description.
- **Verified per branch** — develop 405 suites, qc 385, uat 384, each matching
  its own baseline. A green develop is not evidence for qc.

## Bisecting a batched failure

Group `@aws-sdk/*` (4 packages) fails `yarn test` as a batch. Revert per-file,
then split: packages 1-2 verify green, packages 3-4 verify red. Split 3-4: 3
alone is red, 4 alone is green. Package 3 is HELD with its first failing line;
1, 2 and 4 are kept as normal per-package commits, and the tip is re-verified
with all three together. The group is never left committed red.
