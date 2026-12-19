# Spec: make agent-devkit platform-agnostic

Approved by owner 2026-12-19. Goal: agent-devkit must not assume any one code host,
tracker, docs tool, ticket scheme, environment set or tech stack.

## 1. Config + auto-detect
- New config file `.devkit/config.json` (per repo) merged over a global one
  (`~/.config/agent-devkit/config.json`). Per-repo wins.
- Keys (all optional):
  - `forge`: `github` | `gitlab` | `bitbucket`. Unset -> auto-detect from
    `git remote get-url origin` host (github.com -> github, bitbucket.org -> bitbucket,
    hostname containing "gitlab" -> gitlab; else ask / clear error).
  - `forge_host`: self-hosted host (GitLab / GitHub Enterprise / Bitbucket Data Center
    may be out of scope -- Bitbucket Cloud required, DC optional).
  - `tracker`: `github-issues` | `gitlab-issues` | `bitbucket-issues` | `jira` |
    `linear` | `notion` | `none`.
  - `ticket_prefixes`: list of strings. Default empty.
  - `environments`: list. Default empty (no env-specific behaviour).
  - `protected_branches`: list. Default `["main", "master"]`.
  - `integrations`: `{ "notion": {...}, "testmo": {...}, "team_inbox": {...} }` -- all off by default.
- One shared loader (Python, plus a thin shell helper for hooks) -- reuse it everywhere;
  no per-script config parsing. Document the schema in README.

## 2. Forge adapter
- One module (e.g. `harness/common/lib/forge/`) with a common interface and three backends:
  - GitHub via `gh` CLI / REST.
  - GitLab via `glab` or REST `/api/v4` (existing logic moves here).
  - Bitbucket Cloud via REST 2.0 (auth: `BITBUCKET_USERNAME` + `BITBUCKET_APP_PASSWORD`
    or `BITBUCKET_TOKEN`).
- Operations (full parity on all three): post review summary, post inline comment on a
  diff line, list threads, reply to thread, resolve thread (where the forge supports it;
  document the Bitbucket equivalent), create issue (respecting `tracker`), read/write CI
  variables (GitHub Actions secrets/variables, GitLab CI variables, Bitbucket Pipelines
  variables), get PR/MR metadata + diff.
- Existing scripts (post-review, reply-resolve, ci_variables, report-issue, wizard
  template) call the adapter instead of hardcoding GitLab.
- Unit tests per backend with HTTP/CLI mocked. No live network in tests.

## 3. Neutral naming
- Rename skills, no aliases: `post-gitlab-review` -> `post-review`,
  `report-gitlab-issue` -> `report-issue`, `reverify-mr` -> `reverify`. Update manifest,
  install.sh, README, tests, cross-references.
- Prose: "PR" as the neutral term with "(MR on GitLab)" where it helps. No skill text
  should assume GitLab.
- Hooks (`validate-mr-create`, `block-mr-comment-spam`, `block-protected-push`,
  `validate-commit-msg`): match `gh pr create`, `glab mr create`, and Bitbucket
  equivalents (REST/curl or `bb` CLI if used). Rename hook files to neutral names
  (e.g. `validate-pr-create`, `block-pr-comment-spam`) and update registrations.
- `setup/gitlab-mcp-setup.md` -> keep as one of `setup/forge-github.md`,
  `setup/forge-gitlab.md`, `setup/forge-bitbucket.md`.

## 4. Optional integrations (off by default)
- Notion, Testmo, team inbox (`team-inbox` hook, claim/dispatch/inbox/request/team
  skills): only active when configured in `integrations`. When unset, skills that would
  use them ask the user or skip that step with a one-line note -- never fail.
- prd-authoring / prd-review / to-issues: write to the configured `tracker`/docs target,
  or to a local markdown file when none.

## 5. Neutral defaults
- Commit-msg / branch hooks: no hardcoded `EP/LT/AI/DO`. Accept any `[A-Z][A-Z0-9]+-\d+`
  ticket or no ticket; if `ticket_prefixes` is set, enforce those.
- No hardcoded `qc/uat/training/prod`; read `environments`.
- Glossary updated to describe the config, not one team's conventions.

## 6. Stack rule packs -> optional packs
- Move stack-specific rule content (antd `@ui/*` wrappers, Hasura, Yup, DRF, MCP `en_*`
  tools, and remaining saturn/jupiter/regulus/ganymed/alcor/phobos references) out of
  `harness/typescript`, `harness/python`, `opencodereview/rule.json`, `agents/reviewer.md`,
  `references/*` into `harness/packs/<stack>/` (e.g. `react-antd`, `hasura`, `django-drf`).
- Packs are not installed by default; `install.sh --pack <name>` adds them.
- Base language rules keep only stack-neutral principles. Remove internal codenames
  entirely.

## Acceptance
- `grep -rniIE "saturn|jupiter|regulus|ganymed|alcor|phobos|daphnis|polaris"` outside
  `harness/packs/` returns nothing.
- No skill, hook or rule outside packs assumes GitLab; GitHub, GitLab and Bitbucket all
  work through the adapter.
- A repo with no `.devkit/config.json` and a github.com remote works end to end with
  default settings.
- Test suite green except the known pre-existing `test_lint_changed_fails_open_without_npx`.
  New code has tests (adapter backends, config loader, hook matching for all 3 forges).
