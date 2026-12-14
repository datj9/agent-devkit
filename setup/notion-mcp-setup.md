# Notion MCP Setup

## One-Time Setup (per developer)

### 1. Add Notion MCP Server to Claude Code

```bash
claude mcp add notion --url https://mcp.notion.com/mcp
```

### 2. Authenticate

```bash
claude mcp login notion
```

This opens a browser to authorize Claude Code to access your Notion workspace.

### 3. Verify Connection

Start Claude Code and test:
```
Search Notion for "test"
```

If it returns results from your workspace, setup is complete.

## Notion Workspace Setup (one-time, by team lead)

Create these databases in a shared Notion workspace:

### PRDs Database
| Property | Type |
|----------|------|
| Title | Title |
| Status | Select: Draft, Ready for Review, Approved, Implemented, Archived |
| Priority | Select: P0, P1, P2 |
| Author | Person |
| Target Date | Date |
| Countries | Multi-select: ID, SA |
| Product Area | Select: Loan Origination, Processing, Partner, AI, Back Office |
| Related PRDs | Relation → PRDs |
| Implementation Plan | Relation → Implementation Plans |

### Implementation Plans Database
| Property | Type |
|----------|------|
| Title | Title |
| Status | Select: Planning, In Progress, Review, Done |
| PRD | Relation → PRDs |
| Projects | Multi-select: your codebase names (e.g. web, api) |
| Priority | Select: P0, P1, P2 |
| Owner | Person |
| Start Date | Date |
| Target Date | Date |

### Tasks Database
| Property | Type |
|----------|------|
| Title | Title |
| Status | Select: To Do, In Progress, In Review, Done |
| Project | Select: your codebase names (e.g. web, api) |
| Priority | Select: P0, P1, P2 |
| Effort | Select: XS, S, M, L |
| Assignee | Person |
| PRD | Relation → PRDs |
| Plan | Relation → Implementation Plans |
| Blocked By | Relation → Tasks |
| Phase | Select: Phase 1, Phase 2, Phase 3, ... |

### Team Members Database (roster)

Source of truth for who's on the team, their role, and their projects.
Engineers self-register with `/team register` (reads their local identity).

| Property | Type |
|----------|------|
| Name | Title |
| Role | Select: backend, frontend, solution-architect, ai, devops, qa |
| Projects | Multi-select: your codebase names (e.g. web, api) |
| Notion Person | Person (or Email text if Person sync unavailable) |
| Status | Select: Active, Away, Left |
| Last Seen | Date |

After creating it, record the database ID here:

```
Team Members database ID: <fill-me-in>
```

### Agent Requests Database (team context bus)

Used by `/request`, `/inbox`, `/claim` to share working context between
engineers' agents. See `harness/common/skills/_shared/team-context.md` for
routing rules and lifecycle.

| Property | Type |
|----------|------|
| Title | Title |
| Type | Select: API Change, Code Review, Tech Decision, Other |
| Status | Select: Open, Claimed, In Progress, Done, Declined |
| From | Text |
| Assignee | Text |
| Target Role | Select: backend, frontend, solution-architect, ai, devops, qa |
| Project | Select: your codebase names (e.g. web, api) |
| Ticket | Text |
| Link | URL |
| Claimed By | Text |
| Created | Date |
| Resolved | Date |

After creating it, record the database ID here so skills can find it:

```
Agent Requests database ID: <fill-me-in>
```

### Tasks Database — team-context additions

Add two properties to the existing Tasks database (additive, nothing else
changes):

| Property | Type |
|----------|------|
| Agent Status | Select: Agent Working, Agent Done, Needs Human |
| Working Branch | Text |

### Knowledge Base Database
| Property | Type |
|----------|------|
| Title | Title |
| Category | Select: Architecture, Constraints, Patterns, Decisions, Incidents |
| Projects | Multi-select: your codebase names (e.g. web, api) |
| Last Updated | Date |
| Author | Person |

## Troubleshooting

**"Notion MCP not connected"**: Run `claude mcp add notion --url https://mcp.notion.com/mcp` again.

**"Authentication expired"**: Run `claude mcp login notion` to re-authenticate.

**Hosted MCP login keeps failing (OAuth loop, 401, corporate browser issues)**:
Use the local OAuth fallback — it exchanges an auth code yourself and writes the
token straight into the project `.mcp.json`:

```bash
~/agent-devkit/setup/local-notion/setup.sh
```

One-time prerequisites (own OAuth integration + `.env` with client id/secret)
are in `setup/local-notion/README.md`. Restart Claude Code after it writes the
token. **Never commit `.env` or `.mcp.json`.**

**"Database not found"**: Ensure the database is shared with the Notion integration. Go to database → Share → Invite the integration.
