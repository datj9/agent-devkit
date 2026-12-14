# Python Testing

> Extends common/rules/testing.md for regulus, alcor, and phobos.

## Framework
- pytest, pytest-django, pytest-cov

## Test Markers (required on every test)
- `@pytest.mark.unit` — no database or network I/O
- `@pytest.mark.integration` — hits database, external service, or filesystem

## Test File Location
Mirror source: `src/api/loan.py` → `tests/api/test_loan.py`

## Patterns

```python
@pytest.mark.unit
def test_calculate_interest_returns_correct_value():
    result = calculate_interest(principal=100_000, rate=0.05, years=10)
    assert result == 50_000.0


@pytest.mark.integration
@pytest.mark.django_db
def test_loan_endpoint_returns_401_for_unauthenticated(api_client):
    response = api_client.get('/api/v1/loans/')
    assert response.status_code == 401


@pytest.mark.integration
@pytest.mark.django_db
def test_loan_endpoint_returns_200_for_authenticated(api_client, user):
    api_client.force_authenticate(user=user)
    response = api_client.get('/api/v1/loans/')
    assert response.status_code == 200
```

## Fixture Order (regulus)
```python
@pytest.fixture
def full_fixture_set(db):
    for fixture in ['ai_models', 'mcp_servers', 'skills', 'tools', 'agents', 'resources']:
        call_command('loaddata', fixture)
```

## Coverage
```bash
pytest --cov=. --cov-report=term-missing
pytest --cov=. --cov-fail-under=80
```
