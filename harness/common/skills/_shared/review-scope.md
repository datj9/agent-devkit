# Deterministic Review Scope

How `/review` and `/audit` decide **which files to review** and **which checklist
applies to each**, without the model guessing. The standard this implements:
`references/code-review-standard.md`.

Scope and rules come from `ocr` in **delegation mode** — `ocr` enumerates and
resolves, the session agent reads and judges. `ocr` never calls an LLM here, so
no private source leaves the machine. Never run `ocr review`, `ocr scan`, or
`ocr config provider` against a private repo.

## Step A — Availability check

```bash
ocr --version 2>/dev/null || echo "OCR_MISSING"
git --version
```

- `ocr` present → deterministic path (Step B). It documents git >= 2.41 as a
  prerequisite but works on 2.40.1; only treat git as the problem if `ocr` errors.
- `ocr` missing → **fallback path**: plain `git diff` scope. The review still runs,
  but its output must carry the line
  `Scope: fallback (git diff) — ocr unavailable, deterministic scope not guaranteed`
  and offer the install command once:
  `npm install -g @alibaba-group/open-code-review`.

Never install it silently, and never `sudo`.

## Step B — Preview: what gets reviewed

```bash
# Branch / PR review — target branch comes from the PR metadata, not assumed
ocr delegate preview --format json --from <target-branch> --to HEAD \
  --background "<ticket id + PR title + one-line intent>"

# Uncommitted work
ocr delegate preview --format json --background "<what the change is for>"

# Single commit
ocr delegate preview --format json -c <sha>
```

Read from the JSON: `mode`, `merge_base`, `reviewable_files`, and the excluded
list with each file's reason. Always pass `--background` — it is what lets the
review catch "built correctly, but not what the ticket asked for".

Record `total_files` now. Coverage is reported against this number.

## Step C — Resolve the checklist per file

```bash
ocr delegate rule --format json <path>...   # for /review
ocr delegate rule --format json --rule .opencodereview/security-rule.json <path>...   # for /audit
```

Output is grouped by rule content — files sharing a checklist come back as one
group, so review them as a batch. The rule text is the checklist; it comes from
the repo's committed `.opencodereview/rule.json` (installed by the devkit), so
it is the same for every engineer on this repo.

For large changes, fetch rules per batch as you go rather than in one call.

## Step D — Get the diff

Use the ref metadata from Step B:

| Mode | Command |
|---|---|
| range | `git diff <merge_base>..<to> -- <path>` |
| commit | `git show <sha> -- <path>` |
| workspace, tracked | `git diff HEAD -- <path>` |
| workspace, untracked | read the file directly — all of it is new code |

## Step E — Review and account for every file

Keep a checklist keyed by `(path, status)` — workspace mode can list the same
path twice (staged deletion + untracked recreation). Each entry ends as
`reviewed` or `skipped` with a concrete reason. Do not stop at the first
critical finding.

Findings use the severity and category sets in `references/code-review-standard.md`.
Discard likely false positives silently rather than reporting them hedged.

## Step F — Report coverage

Every review output ends with:

```
Coverage: <reviewed>/<total> files reviewed (<pct>%), <skipped> skipped
```

Coverage below 100% with unexplained skips is a FAIL, regardless of findings.

## Step G — Whole-scope diff for the security trigger

`/review` greps one diff of the whole scope (`SCOPE_DIFF`) to decide whether to
escalate to the Security agent. Build it from the scope Step B resolved:

| Scope | `SCOPE_DIFF` |
|---|---|
| range (`ocr` path) | `git diff "<merge_base>"...HEAD`, `merge_base` from Step B |
| commit | `git show <sha>` |
| PR or branch, fallback path | `git diff "$(git merge-base "origin/<target-branch>" HEAD)"...HEAD` |
| PR not checked out locally | the PR diff from the forge (`git fetch origin <source>` then diff, or the forge API) |
| workspace | `git diff HEAD`, plus the full contents of untracked files (`git ls-files --others --exclude-standard`) |

`git diff ""...HEAD` exits 0 with empty output, so an empty base looks like a
clean diff. An unresolved base or an empty `SCOPE_DIFF` is not "no auth/PII".

## Inspecting the standard

```bash
ocr rules check <path>              # which layer and pattern won for this file
ocr delegate preview --format json  # what would be reviewed, no tokens spent
```

Rule packs are edited in the devkit (`harness/common/opencodereview/rule.json`
plus the per-language packs) and reinstalled — not hand-edited in a repo's
`.opencodereview/`, which `install.sh` overwrites.
