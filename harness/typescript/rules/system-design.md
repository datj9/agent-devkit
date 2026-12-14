# System Design & Resilience

> Extends common/references/design-principles.md for Node.js backend services (serverless or long-running).

## 1. Distributed Systems Principles

- **Statelessness:** Handlers/lambdas must remain entirely stateless. Use managed databases or caches for state.
- **Idempotency:** Designing endpoints that mutate state (POST, PUT, DELETE) to be idempotent prevents duplicate side-effects during retries.
- **Event-Driven Architecture:** Favor asynchronous pub/sub patterns for cross-domain communication over synchronous HTTP calls.

## 2. Resilience Patterns

- **Circuit Breaker:** Wrap external third-party API calls in a circuit breaker to prevent cascading failures.
- **Retries with Exponential Backoff:** Implement bounded retries for transient network errors.
- **Dead Letter Queues (DLQ):** Route unprocessable messages/events to a DLQ for manual inspection and replay.

## 3. Data Integrity

- **Transactions:** Use database transactions when updating multiple aggregate roots.
- **Eventual Consistency:** Accept eventual consistency across domain boundaries. Document expected replication lags.
