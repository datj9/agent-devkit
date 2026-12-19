# Forge setup: GitHub

agent-devkit talks to GitHub (github.com or GitHub Enterprise) through the `gh`
CLI, wrapped by the forge adapter (`.claude/bin/devkit-forge`). A repo whose
`origin` is on github.com needs no config at all. For GitHub Enterprise:

```json
{ "forge": "github", "forge_host": "github.example.com" }
```

## Required: gh

```bash
brew install gh              # or see https://cli.github.com
gh auth login                # add --hostname github.example.com for Enterprise
gh auth status
```

Scopes: `repo` (PRs, comments, issues), `workflow` is not needed. Managing
Actions variables and secrets needs admin or maintain rights on the repo.

## GitHub specifics the adapter handles

- **Inline comments** anchor with `path` + `line` + `side: RIGHT` on the PR head
  commit. A line outside the diff is rejected (HTTP 422) before anything lands.
- **Review threads** (list, reply, resolve/reopen) exist only in GraphQL; the
  adapter uses `gh api graphql`. Thread ids are node ids (`PRRT_...`) as printed
  by `devkit-forge threads <pr-url>`.
- **General PR comments** are issue comments; the batch poster dedupes against
  both review threads and issue comments.
- **CI variables**: scope `*` = repository Actions variable, any other scope =
  the environment with that name. `--masked` writes an Actions **secret** with
  `gh secret set` (encrypted client-side, value on stdin). Secrets are
  write-only, so `/ci-variables` verifies them by existence, not value.

## Optional: GitHub MCP server (reads)

The GitHub MCP server is convenient for browsing PRs, issues and code. Writes
should still go through the adapter for its duplicate safety.
