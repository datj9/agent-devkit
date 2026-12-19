---
paths:
  - "**/*.py"
---

# Python AI agents + MCP servers pack

Optional stack pack (`./install.sh python --pack python-ai`). For LangChain /
LangGraph agent services and Python MCP tool servers.

## Agents (LangChain / LangGraph)
- New agent types register through the builder registry
  (`@register_builder("type")`) - never edit the central builder module.
- Structured-output Pydantic schemas: ALL fields required (no `default=None`), and
  `Literal` instead of `Enum`: `status: Literal['active', 'inactive']`.
- Sanitize user input before it reaches an LLM prompt; validate every tool input
  with Pydantic before execution.
- LLM API keys come from settings - never hardcoded.

## MCP tool servers
- Tool functions carry the server's agreed prefix (for example `en_`:
  `en_get_loan_status`) and register with `@mcp.tool()` in the server file.
- Two-layer auth on every tool: JWT validation plus middleware.
- Never log full request bodies - redact PII fields.
- All external HTTP calls use HTTPS.
- Tools are a public API surface: convention findings here are `high`, not `medium`.
