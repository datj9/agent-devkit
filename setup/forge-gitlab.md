# Forge setup: GitLab

agent-devkit talks to GitLab (gitlab.com or self-managed) through `glab`, wrapped by
the forge adapter (`.claude/bin/devkit-forge`). A GitLab repo is detected from an
`origin` host containing `gitlab`; for a self-managed host with a neutral name set
it explicitly:

```json
{ "forge": "gitlab", "forge_host": "git.example.com" }
```

## Required: glab

```bash
brew install glab            # or see https://gitlab.com/gitlab-org/cli
glab auth login --hostname git.example.com
glab auth status
```

The adapter always passes `--hostname` from the PR URL or config, so calls work
from any directory (bare `glab` reads the host from the cwd's remote and fails
with a misleading `Unauthenticated.` outside the repo).

## GitLab specifics the adapter handles

- **Inline positions** must be nested JSON with `base_sha`, `start_sha`,
  `head_sha`; flat form keys are silently ignored. A context line also needs
  `old_line`, and `start_sha` differs from `base_sha` once the target branch moves.
- **Resolve flag**: every `PUT ?resolved=` writes an undeletable activity note,
  and a reply reopens a resolved thread - the adapter reads before it writes.
- **MR creation with reviewers via `glab api`**: pass `-F 'reviewer_ids=[<id>]'`
  (JSON array). `-f 'reviewer_ids[]=<id>'` is sent as one literal key that GitLab
  ignores, so the MR is created with no reviewer and the call exits 0. Prefer
  `glab mr create --reviewer u1,u2` and read the reviewers back.
- **CI variables** are project variables keyed by `environment_scope` (`*` = all).

## Optional: GitLab MCP server (reads)

An MCP server is convenient for browsing MRs, files and pipelines. Writes should
still go through the adapter for its duplicate safety.

### Option 1: Official GitLab HTTP endpoint (recommended)

```bash
claude mcp add --transport http GitLab https://gitlab.example.com/api/v4/mcp
```

Auth: OAuth 2.0 - browser opens automatically on first use. No token needed.

**Available tools:** `get_merge_request`, `get_merge_request_diffs`, `create_merge_request`, `create_issue`, `search`, `semantic_code_search`, and more.

### Option 2: @zereight/mcp-gitlab (full API coverage)

Add to your project's `.claude/mcp-configs/mcp-servers.json`:

```json
{
  "mcpServers": {
    "gitlab": {
      "command": "npx",
      "args": ["-y", "@zereight/mcp-gitlab"],
      "env": {
        "GITLAB_PERSONAL_ACCESS_TOKEN": "<your-token>",
        "GITLAB_API_URL": "https://gitlab.example.com/api/v4"
      }
    }
  }
}
```

100+ tools: MRs, files, pipelines, deployments, issues, milestones, wiki, and more.

**Get a token:** GitLab -> Settings -> Access Tokens -> Create with `api` scope.

### Option 3: kopfrechner/gitlab-mr-mcp (MR review only)

```json
{
  "mcpServers": {
    "gitlab-mr": {
      "command": "npx",
      "args": ["-y", "@kopfrechner/gitlab-mr-mcp"],
      "env": {
        "GITLAB_TOKEN": "<your-token>",
        "GITLAB_API_URL": "https://gitlab.example.com/api/v4"
      }
    }
  }
}
```

Lightweight - only MR diffs, details, inline comments, and project listing.

### Which to choose?

| Need | Recommendation |
|------|---------------|
| Just MR reviews + code review | Option 1 or 3 |
| Full GitLab integration (pipelines, deployments, issues) | Option 2 |
| No token management hassle | Option 1 (OAuth) |
