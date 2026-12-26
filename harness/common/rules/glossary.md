# Glossary

The exact words to use when writing code, commits, PRs, PRDs, audits, reviews, and any other artifact. Consistent terms keep docs greppable and stop drift. Project-specific conventions (forge, tracker, ticket ids, environments, branches) are not hardcoded here: they come from `.devkit/config.json` (see the devkit README, "Configuration").

## Canonical terms

| Use | Don't use | Notes |
|---|---|---|
| **PR** (pull request) | change request, diff (as a noun for the review unit) | The neutral term on every forge. On GitLab write "MR" when quoting GitLab UI or API, or "PR (MR on GitLab)" where it helps. |
| **forge** | code host, git server | GitHub, GitLab or Bitbucket - whichever `forge` in `.devkit/config.json` (or the origin remote) names. |
| **tracker** | ticket system, board | Where issues live: `tracker` in `.devkit/config.json` (forge issues, Jira, Linear, Notion, or local markdown). |
| default branch | master / main (when you mean "the default branch") | Name the actual branch when it matters; `protected_branches` in `.devkit/config.json` lists the ones that need a PR. |
| environment names from `environments` | invented environment names | Use the names the repo configures (e.g. `dev`, `staging`, `production`). With no `environments` configured, say "the target environment" and ask. |
| codebase names (e.g. **web**, **api**) | Web, API-Service, etc. | Codebase names match their directory names - lowercase. Capitalize only at sentence start. |
| **engineer** | developer, dev, programmer | Role term. |
| **MCP** | Model Context Protocol (in prose), tool server | Acronym only - don't expand inline. |
| **PR description** | PR body, summary, change log | The freeform text on a pull request. |

## Ticket ids

A ticket id is an uppercase prefix, a dash and a number: `[A-Z][A-Z0-9]+-<n>` (e.g. `PROJ-123`).

- `ticket_prefixes` unset in `.devkit/config.json`: any such id is accepted, and work without a ticket is fine.
- `ticket_prefixes` set (e.g. `["PROJ", "OPS"]`): only those prefixes are valid, and branch names must carry one. Any other prefix is invented - flag it.

Branch examples: `feat/PROJ-123`, `fix/login-timeout`.

Commit examples: `feat(auth): [PROJ-123] add JWT refresh endpoint`, `fix: handle empty config file`.

PR title examples: `[PROJ-123] auth bootstrap`, `fix: null bank code crash`.

## Auth & user terminology

| Use | Don't use |
|---|---|
| **authentication** (the act of proving identity) | "auth" when you mean authentication specifically |
| **authorization** (the act of granting access) | "auth" when you mean authorization specifically |
| **JWT** | jwt, Jwt, JSON Web Token (in prose) |
| **SSO** | sso, single sign-on (in prose) |
| **access platform** (the enum of which app a user can enter) | accessPlatform (when prose), platform-access |

`auth` is fine as a code identifier (`auth/`, `authMiddleware`, `useAuth()`) — don't use it in prose where the distinction between authentication and authorization matters.

## Workflow / role terminology

| Use | Don't use |
|---|---|
| **devkit** | tooling, harness (when you mean specifically this repo), the kit |
| **harness** | rules system, configuration | Refers to the `.claude/` directory contents (rules + hooks + agents + skills) loaded into every session. |
| **skill** | command, slash command (when discussing the `.md` file itself) |
| **slash command** | command, invocation | The `/audit`, `/review` etc. that triggers a skill. |
| **hook** | pre-commit, plugin, callback | A script under `.claude/hooks/` fired by Claude Code on a tool event. |
| **rule** | instruction, guide, doc (when discussing files under `.claude/rules/`) |

## When this glossary conflicts with quoted material

Don't rewrite quotes, error messages, log lines, third-party docs, or external content. The glossary governs what *we* write — not what we faithfully reproduce from elsewhere.

## When you spot drift

If you see a doc, comment, commit message, or skill using a non-canonical term, fix it in the same edit if you're already touching the file. Don't open a separate cleanup PR for prose — the next person to touch the file will fix it too. Glossary drift compounds slowly; correcting it opportunistically is enough.
