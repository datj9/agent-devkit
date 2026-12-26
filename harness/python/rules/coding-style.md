# Python Coding Style

> Extends [common/rules/coding-style.md](../../common/rules/coding-style.md) for Python. Type safety lives in [type-safety.md](./type-safety.md) — read both.
> Stack-specific conventions (Django + DRF, LangChain agents, MCP servers) live in
> optional packs: `./install.sh python --pack <name>`.

## Formatting & Linting
Ruff is the single tool for both linting and formatting:
```bash
ruff check . && ruff format --check .
```
Both must pass with zero errors. Auto-fix: `ruff check --fix . && ruff format .`

## Settings Access
- Read configuration through one settings accessor (e.g. a cached `get_settings()`
  returning a Pydantic settings object), not `os.getenv()` scattered through the code.

## Pydantic Schemas
- Structured-output schemas: required fields are required — no `default=None` to dodge validation
- Prefer `Literal` over `Enum` for small closed sets: `status: Literal['active', 'inactive']`
- See [type-safety.md](./type-safety.md) for full Pydantic v2 guidance (strict mode, Annotated[Field], validators, settings)
