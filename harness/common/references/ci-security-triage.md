---
description: What a green vulnerability_scan job does and does not prove, and how to triage and suppress Trivy findings. Read before reading a vulnerability_scan result.
---

# CI Security Reports

> Complements [security.md](../rules/security.md) (the security baseline controls) and
> [code-review-standard.md](./code-review-standard.md) (severity + verdict).
> This file covers one thing: the `vulnerability_scan` CI job, and why a green
> pipeline is not evidence that it found nothing.

## A passing `vulnerability_scan` means nothing was *gated*, not that nothing was *found*

The job runs Trivy over the checkout. Every invocation passes `--exit-code 0`,
and the job itself is `allow_failure: true`. It reports `success` with fifteen
HIGH vulnerabilities, a leaked private key, and a Dockerfile misconfiguration in
its artifacts — that is the designed behaviour, not a broken pipeline.

**So never read job status as a security signal.** Open the artifacts.

The template typically lives in a shared devops CI-templates repo (e.g.
`shared/ci-templates/vulnerability-scan.yml`); product repos only `extends:` it.
Changing the gate is a devops change — file a `/request` to devops with a devops
ticket. Do not "fix" it by editing a product repo's CI file, and do not treat
the current behaviour as an accident when reporting it.

## What lands where

Four Trivy runs produce four artifacts, and they do **not** cover the same
scanners. This asymmetry is the part that actually hides findings:

| Artifact | Scanners | Surfaced in |
|---|---|---|
| `trivy-report.table.txt` | vuln + **secret** + **misconfig**, `--ignore-unfixed` | Artifact browser only ("Vulnerability Report") |
| `gl-sast-report.json` | vuln only | GitLab Security tab |
| `trivy-junit.xml` | vuln only | PR **Tests** tab |
| `trivy-report.json` | vuln only | Artifact browser only |

`TRIVY_SEVERITY: HIGH,CRITICAL` is set as a job variable, so every run is capped
to HIGH and CRITICAL — MEDIUM and below are never reported at all.

**Consequence: secret and misconfiguration findings exist in exactly one place —
the `.table.txt` artifact.** They are absent from the Security tab, absent from
the Tests tab, and absent from the job status. Nobody sees them unless someone
opens that file. Read `trivy-report.table.txt` first, not the Security tab.

## Reading the report

Commands (artifact download, severity tally, secret/misconfig extraction):
[skills/_shared/ci-security-report.md](../skills/_shared/ci-security-report.md).

## Triaging what you find

Map findings into the taxonomy in
[code-review-standard.md](./code-review-standard.md) — don't invent a parallel
scale:

| Trivy finding | Severity | Category | Security category |
|---|---|---|---|
| Secret detected (private key, token, password) in a tracked file | `critical` | `security` | Data Protection |
| HIGH/CRITICAL vuln in a **runtime** dependency, fix available | `high` | `security` | Dependencies |
| HIGH/CRITICAL vuln reachable only from dev/build tooling | `medium` | `security` | Dependencies |
| Misconfiguration (container runs as root, permissive mode) | `medium` | `security` | Secure Development |

Two judgement calls the scanner cannot make for you:

- **Pre-existing vs introduced.** Compare against the target branch's own scan
  before calling a finding part of this PR. A finding the PR did not introduce
  is still worth reporting — as a separate ticket, not as a merge blocker on
  someone else's change.
- **Reachability.** `--ignore-unfixed` already drops the unfixable, but a HIGH
  in a transitive dev-only package is not the same risk as one in a request
  path. Say which it is; don't launder a dev-tooling CVE into a `critical`.

## Suppressing a finding

Suppressions go in `.trivyignore.yaml` (pointed at by `trivy.yaml`), never in a
CI flag or a scanner-disabling edit. Every entry carries:

- the exact `purls` it applies to — pin the patched versions so a regression to
  the vulnerable one is *not* suppressed;
- a `statement` explaining why the finding does not apply here, with the
  evidence that established it;
- an `expired_at` date, so the suppression is revisited rather than inherited
  forever.

A suppression without a statement and an expiry is an unreviewed risk
acceptance. In a review, treat one as a `medium` finding in its own right.

## Never

- **Never paste secret material into a review comment, PR description, commit
  message, ticket, or report.** Trivy masks the match in its own output — keep
  it masked. Reference `file:line` and the rule id (e.g.
  `AsymmetricPrivateKey`), nothing more.
- **Never close a secret finding by deleting the line alone.** A committed
  secret is in git history and is compromised: rotate it first (Data Protection), then
  remove it and move it to a secret store.
