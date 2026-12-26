# TypeScript Testing

> Extends common/rules/testing.md for TypeScript.

## Framework
- Jest (or the runner the repo already uses) for unit and integration tests
- React Testing Library for component tests (not Enzyme)

## Test File Location
- Follow the repo's runner config: check `testMatch` / `include` before adding a
  test, since a test outside those globs never runs.

## Patterns

```typescript
// Unit test
describe('calculateInterestRate', () => {
  it('returns correct rate for standard loan', () => {
    const result = calculateInterestRate({ principal: 100_000, rate: 0.05, years: 10 })
    expect(result).toBe(50_000)
  })

  it('throws ValidationError when principal is negative', () => {
    expect(() => calculateInterestRate({ principal: -1, rate: 0.05, years: 10 }))
      .toThrow(ValidationError)
  })
})

// Component test
import { render, screen, fireEvent } from '@testing-library/react'

it('shows error when email is empty on submit', () => {
  render(<LoginForm />)
  fireEvent.click(screen.getByRole('button', { name: /submit/i }))
  expect(screen.getByText(/email is required/i)).toBeInTheDocument()
})
```

## Coverage
```bash
jest --coverage
# Minimum: 80% lines, functions, branches
```
