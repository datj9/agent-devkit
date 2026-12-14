# local-notion

Local Notion OAuth helper + Agent Requests web UI. Runs the OAuth
code-exchange flow on localhost and writes the resulting `access_token` into
`../.mcp.json` under the `Notion` MCP server entry. The same token then powers
a local web UI over the Agent Requests database.

## Files

- `oauth.js` — zero-dependency OAuth flow (localhost auto-capture, exchanges code, writes token).
- `setup.sh` — one-command wrapper around `oauth.js`.
- `server.js` — zero-dependency web UI server for the Agent Requests database.
- `serve.sh` — one-command wrapper around `server.js`.
- `public/index.html` — the UI (single file, no build step).
- `.env` — your OAuth credentials + database id (**not committed** — keep out of git).

## One-time prerequisites

1. Create a **public** OAuth integration at <https://www.notion.so/my-integrations>.
2. Register the redirect URI exactly: `http://localhost:8123/notion/callback`.
3. Create `.env` in this directory:

   ```
   NOTION_CLIENT_ID=...
   NOTION_CLIENT_SECRET=...
   NOTION_REDIRECT_URI=http://localhost:8123/notion/callback
   NOTION_AGENT_REQUESTS_DB_ID=...
   ```

   `NOTION_AGENT_REQUESTS_DB_ID` is the Agent Requests database id from
   `setup/notion-mcp-setup.md` (only needed for the web UI).

## Setup / refresh the token

```bash
cd local-notion
./setup.sh
```

This starts a transient listener on `localhost:8123` and prints an authorize
URL. Steps:

1. Open the URL in a browser → grant access.
2. Notion redirects to `http://localhost:8123/notion/callback` — the script
   captures the code automatically and shows a success page. **No copy-paste.**
3. Token is exchanged and written into `../.mcp.json` (`mcpServers.Notion`).
4. **Restart Claude Code** to load the new token.

If port 8123 is busy, the script falls back to the old manual flow: paste the
full redirected URL at the prompt.

### Non-interactive

If you already have a code or redirect URL:

```bash
./setup.sh "http://localhost:8123/notion/callback?code=...&state="
```

## Agent Requests web UI

```bash
./serve.sh
# → http://localhost:8124
```

Lists every request in the Agent Requests database (status, type, from,
assignee/role, project, ticket, link) with client-side filter, search, and
sort. Row actions write back to Notion:

- **Claim** (when Open) — sets `Claimed By` + `Status=Claimed`; refuses if
  someone claimed it first (claim-race guard).
- **Done** (when claimed by you) — sets `Status=Done` + `Resolved`, posts an
  outcome comment.
- **Decline** (when claimed by you) — requires a reason; sets
  `Status=Declined` + `Resolved`, posts the reason as a comment.

Identity (your name/role on actions) comes from `~/.claude/devkit-identity.json`
— run the identity wizard if you haven't.

**Security**: both servers bind `127.0.0.1` only. The Notion token is read
server-side from `../.mcp.json` and is never sent to the browser.

## Notes

- The auth `code` is **single-use** and expires fast (~10 min).
- First run backs up the original config to `../.mcp.json.bak`.
- Only the `Notion` entry is touched. Other Notion entries (e.g. `PersonalNotion`) are left alone.
  To target a different server, edit `TARGET_SERVER` in `oauth.js`.
- `.mcp.json` stores the token in plaintext — keep it out of any commit.
