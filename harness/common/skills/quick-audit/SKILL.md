---
name: quick-audit
description: Quick OWASP self-check on the code you're actively writing — not the formal security baseline audit and not the multi-phase vuln hunt. Use when the user says "does this look secure", "quick security check on this endpoint", "any security issues here" while still coding. For the security baseline + CVE scan use `/audit`; for coverage-led vulnerability hunting use `/security-audit`.
metadata:
  version: 1.0.1
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# Quick Security Self-Check

An informal OWASP pass over code you just wrote — run this before committing,
not as a substitute for `/audit`'s formal security baseline controls and dependency
scan.

## Backend / API

- **Injection:** parameterized queries only, never string-concatenated SQL.
- **Authentication & authorization:** every endpoint verifies identity and
  ownership of the resource being accessed (no BOLA — don't trust a
  client-supplied resource ID without checking it belongs to the caller).
- **Data exposure:** return only the fields the client needs; PII and secrets
  never land in logs or stack traces.
- **Rate limiting:** public endpoints have a limit.

## Frontend

- **XSS:** no unsanitized user input rendered as HTML; flag any use of a raw
  HTML-rendering prop.
- **Client-side secrets:** no API keys or credentials in the client bundle.
- **Dependencies:** no newly-added package that isn't vetted.

## Output

For each finding: severity (`[CRITICAL]` / `[HIGH]` / `[MEDIUM]` / `[LOW]`),
what the vulnerability is, where it is (`file:line`), and the fix.

If the change touches auth, PII, or financial logic, tell the user to run
`/audit` before merging — this skill doesn't check security baseline controls or scan
dependencies for CVEs.
