# Python Coding Style

> Extends [common/rules/coding-style.md](../../common/rules/coding-style.md) for regulus (Django), alcor (LangChain), phobos (MCP), ai-backoffice. Type safety lives in [type-safety.md](./type-safety.md) — read both.

## Formatting & Linting
Ruff is the single tool for both linting and formatting:
```bash
ruff check . && ruff format --check .
```
Both must pass with zero errors. Auto-fix: `ruff check --fix . && ruff format .`

## Settings Access
- Correct: `settings = get_settings(); value = settings.MY_VAR`
- Wrong: `value = os.getenv('MY_VAR')`

## Pydantic Schemas (alcor)
- ALL fields required — no `default=None` on structured output schemas
- Use `Literal` not `Enum`: `status: Literal['active', 'inactive']`
- See [type-safety.md](./type-safety.md) for full Pydantic v2 guidance (strict mode, Annotated[Field], validators, settings)

## Django Patterns (regulus)
- New models with PII/financial data must use django-simple-history:
  `history = HistoricalRecords()`
- API endpoints under `/api/v1/` — document with `@extend_schema`

## Fixture Order (regulus)
Always: `ai_models → mcp_servers → skills → tools → agents → resources`

## alcor (LangChain/LangGraph)
- New agent types: `@register_builder("type")` — never modify `builder.py`
- All Pydantic fields required, no `default=None`
- `Literal` instead of `Enum` — see [type-safety.md](./type-safety.md)

## phobos (MCP servers)
- Tool functions prefixed with `en_`: `en_get_loan_status`
- Register with `@mcp.tool()` in server file
- JWT + middleware two-layer auth on all tools
