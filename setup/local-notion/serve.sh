#!/usr/bin/env bash
# Local Agent Requests web UI — one command.
# Serves http://localhost:8124 listing the Agent Requests Notion database,
# with claim / done / decline actions that write back to Notion.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  echo "✗ .env not found. Create it with:" >&2
  echo "    NOTION_CLIENT_ID=..." >&2
  echo "    NOTION_CLIENT_SECRET=..." >&2
  echo "    NOTION_REDIRECT_URI=http://localhost:8123/notion/callback" >&2
  echo "    NOTION_AGENT_REQUESTS_DB_ID=..." >&2
  exit 1
fi

if [[ ! -f ../.mcp.json ]]; then
  echo "✗ ../.mcp.json not found. Run ./setup.sh first to authorize Notion." >&2
  exit 1
fi

exec node server.js
