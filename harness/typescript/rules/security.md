# TypeScript Security

> Extends common/rules/security.md for TypeScript (Node.js and React).

## XSS Prevention (frontend)
- Never render user-provided HTML without sanitizing first (DOMPurify)
- Never construct URLs from user input without validation
- React's unsafe HTML rendering prop must never receive unsanitized content

## CSRF (backend)
- Include CSRF tokens on all state-changing requests
- Verify Origin or Referer headers server-side

## Input Validation (backend)
- Schema validation (Zod, Yup, ...) for ALL DTOs at the API boundary
- Server-side validation is mandatory regardless of client validation
- Reject requests with unexpected fields (`.strict()` / `noUnknown()`)

## API Security (backend)
- JWT: validate with signature verification — never skip signature check
- Never expose stack traces or internal errors to API clients
- HTTPS in all environments
- 401 for unauthenticated, 403 for unauthorized

## Dependency Security
- Run `npm audit --audit-level=high` before merging to main
- No HIGH or CRITICAL vulnerabilities in dependencies

## OWASP API Top 10 Guidelines
- **Broken Object Level Authorization (BOLA):** Always verify the logged-in user owns the requested resource ID.
- **Broken Authentication:** Use short-lived access tokens and properly invalidate sessions.
- **Excessive Data Exposure:** Return only the data fields required by the client; never dump full database records.
- **Lack of Resources & Rate Limiting:** Apply rate limits to all public endpoints and throttle heavy requests.
- **Security Misconfiguration:** Remove default server headers (e.g., `X-Powered-By`), enforce CORS strictly, and rely on API gateways for boundary security.
