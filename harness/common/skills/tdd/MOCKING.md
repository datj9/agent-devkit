# When to Mock

Mock at **system boundaries only**:

- External APIs (payment, bank integrations, email)
- Databases — sometimes; prefer a real test DB where practical
- Time / randomness
- File system — sometimes

Do **not** mock:

- Your own classes / modules
- Internal collaborators
- Anything you control

A test that mocks an internal collaborator is testing implementation, not behavior — it breaks on refactor and passes on real regressions.

## Designing for mockability

At system boundaries, make the seam easy to mock.

### 1. Dependency injection

Pass external dependencies in rather than constructing them inside:

```typescript
// Easy to mock
function processPayment(order, paymentClient) {
  return paymentClient.charge(order.total)
}

// Hard to mock — client is created internally
function processPayment(order) {
  const client = new StripeClient(process.env.STRIPE_KEY)
  return client.charge(order.total)
}
```

### 2. SDK-style interfaces over a generic fetcher

Specific functions per operation beat one conditional fetcher:

```typescript
// GOOD — each function independently mockable
const api = {
  getUser: (id) => fetch(`/users/${id}`),
  getOrders: (userId) => fetch(`/users/${userId}/orders`),
  createOrder: (data) => fetch('/orders', { method: 'POST', body: data }),
}

// BAD — mocking requires conditional logic inside the mock
const api = {
  fetch: (endpoint, options) => fetch(endpoint, options),
}
```

The SDK shape means each mock returns one specific payload, no branching in test setup, and it's obvious which endpoints a test exercises.

## Boundary note

In backends, external bank / partner integrations are the canonical boundary to mock. Validate inbound DTOs at the real boundary — don't mock the validator. In frontends, mock the network layer, not your own hooks or components.
