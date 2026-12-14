# GitLab MCP Server Setup

Connect Claude Code to your GitLab instance for MR reviews, file access, and pipeline monitoring.

## Option 1: Official GitLab HTTP Endpoint (recommended)

```bash
claude mcp add --transport http GitLab https://gitlab.example.com/api/v4/mcp
```

Auth: OAuth 2.0 — browser opens automatically on first use. No token needed.

**Available tools:** `get_merge_request`, `get_merge_request_diffs`, `create_merge_request`, `create_issue`, `search`, `semantic_code_search`, and more.

## Option 2: @zereight/mcp-gitlab (full API coverage)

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

**Get a token:** GitLab → Settings → Access Tokens → Create with `api` scope.

## Option 3: kopfrechner/gitlab-mr-mcp (MR review only)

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

Lightweight — only MR diffs, details, inline comments, and project listing.

## Which to choose?

| Need | Recommendation |
|------|---------------|
| Just MR reviews + code review | Option 1 or 3 |
| Full GitLab integration (pipelines, deployments, issues) | Option 2 |
| No token management hassle | Option 1 (OAuth) |
