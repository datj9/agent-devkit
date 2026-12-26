---
description: The agent-run review process (deterministic scope, rule packs, every changed file reviewed or skipped with a reason, severity taxonomy, verdict) plus PR author and reviewer checklists. Read before reviewing code or opening a PR.
---

# Code Review Standard

> The *process* standard for every review: what an **agent-run** review
> must do to count as a review at all, plus the human PR etiquette (reviewer
> count, labels, approval) in [PR requirements and checklists](#mr-requirements-and-checklists).

A review is only a standard if two engineers running it on the same PR get the
same scope, the same checklist, and the same severity labels. Prose rules in
`.claude/rules/` do not guarantee that — the model decides each time which files
to open and which rules to recall. This standard closes both gaps.

## The four requirements

1. **Deterministic scope.** The set of reviewed files is computed by a tool, not
   chosen by the model. Same diff → same file list, every run, every engineer.
2. **Versioned rule packs.** Which checklist applies to a file is resolved by
   path glob from `.opencodereview/rule.json`, committed in the repo. Changing
   the standard is a PR, not a prompt.
3. **Coverage accounting.** Every in-scope file ends the review either
   `reviewed` or `skipped` with a written reason. A review that silently omits
   files is not evidence of anything.
4. **Fixed severity taxonomy.** Findings carry a severity and a category from
   the closed sets below — never free-form adjectives.

## Tooling: open-code-review in delegation mode

Scope and rule resolution come from [`ocr`](https://github.com/alibaba/open-code-review)
(Apache-2.0, Alibaba), run in **delegation mode**:

```bash
ocr delegate preview --format json --from <target> --to HEAD
ocr delegate rule --format json <path>...
```

Delegation mode is **mandatory**. In delegation mode `ocr` never calls an LLM —
it only enumerates files and resolves rules; the agent already in the session
performs the reading and judgement. Consequences that make it the only
acceptable mode here:

- **No private source reaches a third-party model endpoint.** Default mode ships
  changed files to whatever LLM URL is configured; that is a new data processor
  and needs approval we do not have (Data Protection).
- **No second API key** to provision, rotate, or leak in CI.
- Review quality stays at the session model's level instead of whatever endpoint
  someone configured once.

Never run `ocr review` / `ocr scan` (the LLM-backed modes) against a private
repo, and never run `ocr config provider` — that command exists to point the
tool at an external endpoint, which is exactly what this standard forbids. If
`ocr` is absent, the review falls back to a plain `git diff` scope and **must
say so in its output** — a fallback review does not satisfy requirement 1.

`ocr` documents Git >= 2.41 as a prerequisite. Delegation mode has been verified
working on 2.40.1; if a git-related error appears, upgrading git is the first
thing to try.

## Severity

Severity answers "does this block the merge", nothing else.

| Severity | Meaning | Gate |
|---|---|---|
| `critical` | Exploitable, data-destroying, or already broken in prod. Secrets in source, injection, missing authentication on a protected route, data loss. | Blocks merge |
| `high` | Wrong behavior on a realistic input, or a security control that is present but defeatable. Unhandled error path, missing authorization check, unvalidated boundary input. | Blocks merge |
| `medium` | Correct today, costly later. Convention violations (`any`, bad names, comments that restate code), missing tests, performance traps. | Fix or justify in the PR |
| `low` | Style nits and optional suggestions. | Author's discretion |

**Escalation rule.** A `medium` finding becomes `high` when it sits in a public
API — a REST view, a GraphQL schema or resolver, an MCP tool, an
exported function, or a schema model (Zod/Yup/Pydantic) at a trust boundary. Wrong contracts
there break callers who never see this PR.

## Category

`bug`, `security`, `performance`, `maintainability`, `test`, `style`,
`documentation`, `other`. One per finding. `security` findings additionally
carry the security category from [security.md](../rules/security.md) (and the control id when a compliance pack is installed).

## CI security reports

A PR review also reads the `vulnerability_scan` artifacts — the job is green by
construction (`--exit-code 0`, `allow_failure: true`), so its status proves
nothing and its findings are otherwise unread. They carry the same severity and
category sets as any other finding. Rule:
[ci-security-triage.md](./ci-security-triage.md); commands:
[skills/_shared/ci-security-report.md](../skills/_shared/ci-security-report.md).

Only findings the PR **introduced** count toward the verdict. Pre-existing ones
are reported separately so they get a ticket rather than blocking this author.
When no such job ran, or its artifacts have expired, the review says so — that
is not a clean scan.

## Verdict

- **FAIL** — one or more `critical` or `high` findings, or coverage < 100%.
- **PASS with findings** — only `medium` / `low`, all files accounted for.
- **PASS** — no findings, all files accounted for.

Every review prints the coverage line, findings-only reviews included:

```
Coverage: 12/12 files reviewed (100%), 0 skipped
```

## Where this is enforced today

| Surface | Status |
|---|---|
| `/review`, `/audit` in an engineer's session | Enforced — scope, rule packs, coverage, verdict |
| `/feature`, `/bugfix` (they compose `/review`) | Enforced by composition |
| `/post-review`, `/reverify` | Enforced — they consume `/review` output |
| CI (any forge) | **Not enforced.** Delegation mode needs an agent in the job, which CI does not run yet. |

The CI gap is deliberate, not an oversight. `ocr`'s own CI templates use its
default LLM-backed mode with an `OCR_LLM_URL` secret — the exact thing this
standard forbids — so adopting them would trade the security property for the
gate. Until a CI-side agent exists, CI keeps the checks it already has (lint,
tests, secret scan) and the review gate stays at PR approval.

## What this standard does not do

It does not replace judgement. The rule pack tells the agent *what to look for
in this file*; it does not tell it what the change was supposed to achieve. Pass
the ticket / PR description as background so the review can catch "implemented
correctly, but not what was asked".

## PR requirements and checklists

Run `/review` and fix every `critical` finding before requesting human review.

- At least 2 reviewers per PR, at least 1 approval before merge
- All CI checks passing
- Self-tested locally by the author
- Exactly one label: feat, fix, bugfix, test, chore, docs, devops, release

**Author checklist**
- [ ] All logic passes basic and edge cases
- [ ] Self-tested before PR creation
- [ ] Coding conventions followed (see [coding-style.md](../rules/coding-style.md), [meaningful-names.md](../rules/meaningful-names.md))
- [ ] No secrets or sensitive data in code
- [ ] Tests written (TDD followed), coverage >= 80%

**Reviewer checklist**
- [ ] Edge cases and error paths checked
- [ ] Naming per [meaningful-names.md](../rules/meaningful-names.md): no `tmp`/`val`/`data`/`x` etc., booleans prefixed with `is`/`has`/`should`, collections plural
- [ ] Comments earn their place ([coding-style.md](../rules/coding-style.md#comments)) — flag any that restate the code, narrate the obvious, or run longer than the code they introduce. Suggest deletion, not rewording.
- [ ] Security concerns checked
- [ ] Test coverage confirmed
