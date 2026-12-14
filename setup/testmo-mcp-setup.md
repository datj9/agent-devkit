# Testmo MCP Setup

## One-Time Setup (per developer)

### 1. Install Testmo MCP Server

```bash
pip install mcp-testmo
```

Or clone the most complete community server:
```bash
git clone https://github.com/strelec00/testmo-mcp.git
cd testmo-mcp
pip install -r requirements.txt
```

### 2. Add to Claude Code

```bash
claude mcp add testmo -- python -m testmo_mcp
```

### 3. Configure Environment Variables

```bash
export TESTMO_URL=https://your-org.testmo.net
export TESTMO_API_KEY=<your-api-key>
```

### 4. Generate API Key

1. Log in to Testmo (https://your-org.testmo.net)
2. Click your avatar (top-right) → Profile
3. Find "API access" → click "change" link
4. Add a new API key — **copy it immediately, it is only shown once**

### 5. Verify Connection

Start Claude Code and test:
```
List Testmo projects
```

If it returns your projects, setup is complete.

## Troubleshooting

**"Connection refused"**: Check TESTMO_URL is correct and includes `https://`.

**"401 Unauthorized"**: API key is invalid or expired. Generate a new one.

**"Cases API not available"**: The Cases API is in BETA. Contact Testmo support if not enabled for your instance.
