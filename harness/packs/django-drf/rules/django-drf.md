---
paths:
  - "**/*.py"
---

# Django + Django REST Framework pack

Optional stack pack (`./install.sh python --pack django-drf`).

## Models and data
- Django ORM always - never raw SQL built by string concatenation.
- New models holding PII or financial data use django-simple-history:
  `history = HistoricalRecords()`.
- Passwords: `make_password()` / `check_password()`, never plain text.
- A migration accompanies every field change.

## API
- Endpoints under `/api/v1/`, documented with `@extend_schema` (drf-spectacular).
- Every view sets `permission_classes` explicitly - `[IsAuthenticated]` unless the
  endpoint is deliberately public, with a comment saying so.
- Querysets are filtered by the requesting user's scope; check object-level
  authorization, not just authentication.
- Rate limiting with django-ratelimit on public endpoints.

## Settings and deployment
- Read settings through the project's settings accessor (e.g. `get_settings()`),
  not `os.getenv()` scattered through the code.
- `CsrfViewMiddleware` enabled globally; `DEBUG=False` and an explicit
  `ALLOWED_HOSTS` (never `['*']`) in production.

## Tests
- pytest + pytest-django; database tests carry `@pytest.mark.django_db`.
- When fixtures depend on each other, load them in dependency order in one
  fixture (for example `ai_models -> mcp_servers -> skills -> tools -> agents -> resources`)
  and keep that order documented next to the fixture.

## Audit trail
```python
from simple_history.models import HistoricalRecords

class LoanApplication(models.Model):
    history = HistoricalRecords()
```
Log all auth events: timestamp, user ID, action, IP address.
