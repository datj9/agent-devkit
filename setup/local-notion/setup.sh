#!/usr/bin/env bash
# Local Notion OAuth setup — one command.
# Prints the authorize URL, waits for you to paste the redirect URL,
# then exchanges the code and writes the token into ../.mcp.json.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  echo "✗ .env not found. Create it with:" >&2
  echo "    NOTION_CLIENT_ID=..." >&2
  echo "    NOTION_CLIENT_SECRET=..." >&2
  echo "    NOTION_REDIRECT_URI=http://localhost:8123/notion/callback" >&2
  exit 1
fi

# If a code/URL was passed as an arg, go straight to exchange.
if [[ $# -ge 1 ]]; then
  exec node oauth.js "$1"
fi

# Otherwise run interactive: oauth.js prints the URL and waits for paste.
exec node oauth.js
