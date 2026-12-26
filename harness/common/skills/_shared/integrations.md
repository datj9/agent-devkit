# Optional Integrations - Shared Reference

Notion, Testmo and the team inbox are **off by default**. A skill that would use
one checks first and, when it is off, skips that step with a one-line note (or
asks the user) - it never fails because an integration is missing.

## Is it on?

```bash
python3 .claude/lib/devkit_config.py enabled notion      # exit 0 = on
python3 .claude/lib/devkit_config.py enabled testmo
python3 .claude/lib/devkit_config.py enabled team_inbox
```

Turn one on in `.devkit/config.json` (or the global
`~/.config/agent-devkit/config.json`):

```json
{
  "integrations": {
    "notion": { "enabled": true, "product_backlog": "<database URL>", "team_members": "<database URL>", "team_requests": "<database URL>" },
    "testmo": { "enabled": true, "project": "<project name>" },
    "team_inbox": { "enabled": true }
  }
}
```

`team_inbox` (`/team`, `/request`, `/inbox`, `/claim`, `/dispatch`, the
`team-inbox` SessionStart hook) stores its data in Notion, so it also needs
`notion` on. Database URLs may also come from the `NOTION_*` variables named in
`setup/notion-mcp-setup.md`; ask the user when neither is set.

## When it is off

| Integration | Fallback |
|---|---|
| `notion` (PRDs, epics, comments) | Read/write the configured `tracker` through its MCP server (Jira, Linear, forge issues), else local markdown under `.devkit/` - `.devkit/prd/<slug>.md` for PRDs, `.devkit/prd/<slug>.review.md` for reviews and gap reports |
| `testmo` (test cases) | `.devkit/test-plans/<slug>.md`, one table per suite |
| `team_inbox` | Say "team inbox integration is off (integrations.team_inbox in .devkit/config.json)" and stop; no other side effects |

Print the note once, then continue with the fallback. The MCP server being
connected is not the same as the integration being on: do not write to Notion
or Testmo unless the config says so.
