# Python Security

> Extends common/rules/security.md for Python. Framework-specific controls (Django,
> DRF, MCP servers) live in optional packs: `./install.sh python --pack <name>`.

## Data access
- Use the ORM or parameterized queries — never SQL built by string concatenation
- Passwords: a vetted hasher (the framework's, or `argon2` / `bcrypt`) — never plain text
- Debug mode off and allowed hosts explicit in production — enforced at startup

## API Security
- All endpoints require auth unless explicitly public
- JWT: verify signature — never decode without verification
- Rate limiting on public endpoints

## AI / LLM code
- Sanitize user input before passing it to LLM prompts
- Validate all tool inputs with Pydantic before execution
- LLM API keys from settings — never hardcoded

## Logging
- Never log full request bodies — redact PII fields
- All external HTTP calls must use HTTPS
- Log all auth events: timestamp, user ID, action, IP address
