# Python Security

> Extends common/rules/security.md for regulus, alcor, and phobos.

## Django-Specific (regulus)
- Django ORM always — never raw SQL string concatenation
- CsrfViewMiddleware enabled globally
- django-simple-history on ALL models with PII or financial data
- Passwords: use make_password()/check_password() — never store plain text
- DEBUG=False in production — enforced at startup
- ALLOWED_HOSTS explicitly set — never ['*'] in production

## API Security (regulus)
- All endpoints require auth unless explicitly public
- DRF permission classes: `permission_classes = [IsAuthenticated]`
- JWT: verify signature — never decode without verification
- Rate limiting with django-ratelimit on public endpoints

## AI Agents (alcor)
- Sanitize user input before passing to LLM prompts
- Validate all tool inputs with Pydantic before execution
- LLM API keys from get_settings() — never hardcoded

## MCP Tools (phobos)
- Two-layer auth: JWT validation + middleware on every tool
- Never log full request bodies — redact PII fields
- All external HTTP calls must use HTTPS

## Audit Trail
```python
from simple_history.models import HistoricalRecords
class LoanApplication(models.Model):
    history = HistoricalRecords()
```
Log all auth events: timestamp, user ID, action, IP address.
