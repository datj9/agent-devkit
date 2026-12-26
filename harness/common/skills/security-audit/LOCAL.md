# Local adaptations

This file overrides / extends Cloudflare's source-first workflow for your own
product repos.

## Skill map (do not conflate)

| Skill | Job |
| --- | --- |
| `/audit` | security baseline category PASS/FAIL + dependency CVE scan -> `.devkit/security-audit.md` |
| `/quick-audit` | Informal OWASP self-check while coding |
| `/security-audit` | Multi-phase vuln hunt with coverage ledger + adversarial verification |

## Live / deployed probe exception

Cloudflare's `upstream/WORKFLOW.md` forbids probing deployed endpoints. Periodic
security work may **require** authorized live probes against owned non-production
hosts (dev/test environments, API curls with tokens the user supplies).

Rules for that exception:

1. Target must be an owned, non-production environment the user authorizes for
   this run. Never probe production unless the user names an explicit production
   scope in writing for that run.
2. Prefer harmless PoC payloads; no credential theft, data dumps, DoS, or
   persistence.
3. A live-proven defect may be `confirmed` even when an OS sandbox is absent,
   if request/response evidence + source path are captured and sanitized.
4. Without authorization for a live host, stay source-only and keep the lead
   as `needs_validation` with the exact unresolved fact.

## Preferred companions by stack

Load these from `upstream/` based on the target:

- HTTP / GraphQL APIs -> `WEB-PROTOCOL-AND-AUTH.md`,
  `DATA-ISOLATION-AND-LIFECYCLE.md`, `PROTOCOLS-RPC-AND-MESSAGING.md`
- LLM / agent surfaces -> `AI-AND-LLM.md`
- Browser frontends -> `CLIENT-SIDE.md`
- Serverless / container deploys -> `CLOUD-AND-DEPLOYMENT.md`
- Always consider `SUPPLY-CHAIN-AND-RELEASE.md` for CI/release changes

## Authorization proofs

- BOLA/BFLA proofs need a **real object ID belonging to identity A**, probed
  as identity B -- random UUIDs only prove ID validation.
- Decode token claims for identity; never paste raw tokens into retained reports.
- Prefer the codebase's existing access guards over inventing a parallel check.

## Output location

Default outside the target tree:

```text
~/security-audit-skill/<repo-name>/run-<N>/
```

Never write shared run artifacts into a tracked source tree unless the
user picks a gitignored path and the parent verifies the ignore.
