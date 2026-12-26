---
name: security-audit
description: Runs Cloudflare's multi-phase vulnerability audit (recon → coverage-led hunting → adversarial validation → findings.json → independent re-verify → report) with live-probe rules for owned hosts. Use when the user says "security audit this codebase", "find vulnerabilities", "pen-test the repo", "full security review", "hunt for IDOR/BFLA", or asks for findings.json / REPORT.md artifacts. Not the security baseline gate — use /audit for that.
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: cloudflare/security-audit-skill@c1c8a8c
---

# Security Audit (vuln hunt)

Multi-phase vulnerability discovery with independently verified,
machine-readable findings. Vendored Cloudflare workflow lives in `upstream/`;
Local deltas live in `LOCAL.md`.

> Not `/audit` (security baseline + CVE scan) and not `/quick-audit` (informal OWASP).
> Provenance: `UPSTREAM.md`. License: `LICENSE.cloudflare`.
> Inside `upstream/`, references to "`SKILL.md`" mean `upstream/WORKFLOW.md`.

## Modes

Both modes apply only after the user invokes `/security-audit`.

- **Guidance** - the user invoked it with a security question or focused
  triage. Use relevant `upstream/` companions only. Do **not** create run dirs
  or write audit artifacts.
- **Full audit** - the user asked for a codebase audit / pen-test / report.
  Run all six phases from `upstream/WORKFLOW.md` and write the shared run files.

If the request could be either mode, ask one focused question first.

## Full-audit steps

1. Read `LOCAL.md`, then `upstream/WORKFLOW.md` (setup, write isolation, safety).
2. Resolve skill dir, target root, source ref, and output dir
   (`~/security-audit-skill/<repo>/run-<N>` unless the user names a gitignored path).
3. **Recon** — `upstream/RECONNAISSANCE.md` → `architecture.md` +
   `coverage-ledger.json`. Validate with
   `node upstream/validate-coverage-ledger.cjs <ledger>`.
4. **Hunt** — `upstream/HUNTING.md` + `ATTACK-CLASSES.md` + companions listed
   in `LOCAL.md`. Parent alone updates the ledger after each wave.
5. **Validate** — fresh verifier tries to **disprove** each candidate
   (`upstream/VALIDATION-AND-REPORTING.md`).
6. **Structured output** — write `findings.json`; validate with
   `node upstream/validate-findings.cjs <findings.json>`.
7. **Independent record verification** — fresh agents re-check final source
   claims; re-validate after any replacement.
8. **Report** — derive `REPORT.md`, `FINDINGS-DETAIL.md`,
   `NEEDS-VALIDATION.md` from verified records only.

## Hard rules

1. Follow the `LOCAL.md` live-probe exception for authorized owned hosts. Live
   probes are non-production only, never production unless the user names a
   production scope in writing; otherwise stay source-only / sandboxed as
   Cloudflare specifies.
2. Verdicts: `confirmed` (source trace + observed impact), `needs_validation`
   (exact unresolved fact, **no** severity), `rejected` (disproved).
3. Defense-in-depth gaps and checklist deviations are hardening notes, not vulns.
4. Do not modify target source. Do not put secrets, JWTs, or PII in retained files.
5. Parent owns shared files; hunters/verifiers write only under their agent dirs.

## Done when

Either (a) Phase 6 artifacts exist and both validators pass, or (b)
`run_status: "incomplete"` is recorded with the exact reason disclosed in the report.
