# Security — Baseline Controls

## Mandatory Checks Before Every Commit
- [ ] No hardcoded secrets (API keys, passwords, tokens, private keys)
- [ ] All user inputs validated at system boundaries
- [ ] SQL: parameterized queries only — no string concatenation
- [ ] Every endpoint has auth/authz verified
- [ ] Error messages do not leak: stack traces, paths, PII, DB details
- [ ] Sensitive data not written to logs
- [ ] Rate limiting considered for public-facing endpoints

## Baseline Control Mapping

| OWASP Risk | Requirement |
|------------|-------------|
| Injection | Parameterized queries; never string-concat SQL |
| Broken Auth | JWT/session validation on all protected routes |
| Sensitive Data | Encrypt PII at rest and in transit (HTTPS always) |
| Access Control | Principle of least privilege on all resources |
| Logging | Audit trail for all data modification events |

If your organisation tracks a compliance framework (e.g. SOC 2), install the matching optional pack (`--pack <name>`) and cite the control id alongside each finding.

## Audit Trail
Log for every data modification: timestamp, user ID, action, resource ID.
Logs must be retained and not deletable by the application.

## Secret Management
- NEVER hardcode secrets in source code
- Inject secrets from a secret manager (GCP Secret Manager, AWS Secrets Manager) as secret references; never as plain values in deploy config or plain env vars, where any `describe` or env listing shows them
- Validate required secrets at startup
- Never print a secret value in a command or its output (env dumps, service `describe`, connection strings); print names only
- Rotate any exposed secret immediately
- Add .env to .gitignore before first commit
