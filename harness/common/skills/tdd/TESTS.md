# Good and Bad Tests

## Good tests — integration-style, behavior-driven

Test through real public interfaces, not mocks of internal collaborators.

```typescript
// jupiter — observable user behavior
test('user can checkout with valid cart', async () => {
  const cart = createCart()
  cart.add(product)
  const result = await checkout(cart, paymentMethod)
  expect(result.status).toBe('confirmed')
})
```

Characteristics:

- Verifies behavior callers care about
- Touches only the public API
- Survives internal refactors
- Names describe **what**, not **how**
- One logical assertion per test

## Bad tests — coupled to implementation

```typescript
// BAD — asserts on internal calls
test('checkout calls paymentService.process', async () => {
  const mockPayment = jest.mock(paymentService)
  await checkout(cart, payment)
  expect(mockPayment.process).toHaveBeenCalledWith(cart.total)
})
```

Red flags:

- Mocking internal collaborators
- Probing private methods
- Asserting on call counts / order
- Test breaks when refactoring without behavior change
- Name describes HOW (`callsServiceFoo`) not WHAT (`rejectsNullBankCode`)
- Verifying through a side channel (DB query) instead of the interface

```typescript
// BAD — bypasses the interface to verify
test('createUser saves to database', async () => {
  await createUser({ name: 'Alice' })
  const row = await db.query('SELECT * FROM users WHERE name = ?', ['Alice'])
  expect(row).toBeDefined()
})

// GOOD — verifies through the same interface
test('createUser makes user retrievable', async () => {
  const user = await createUser({ name: 'Alice' })
  const retrieved = await getUser(user.id)
  expect(retrieved.name).toBe('Alice')
})
```

## Naming convention

Test names should read like a behavior spec:

- `submits KPR application with null bank code → rejected with ValidationError`
- `LoginForm shows email required error when submitted empty` (frontend)
- `calculateInterestRate throws on negative principal`
- `refresh token rotates on every /auth/refresh call` (backend)

Avoid `it('works')`, `it('returns true')`, `it('calls X')`.
