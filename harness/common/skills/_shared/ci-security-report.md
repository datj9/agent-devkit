# CI Security Report — Shared Reference

How to pull and read the `vulnerability_scan` (Trivy) artifacts for an MR.
The *rule* — what a green job means, how to triage, how to suppress:
[references/ci-security-triage.md](../../references/ci-security-triage.md).
Auth: [gitlab-access.md](./gitlab-access.md).

Examples use `glab api`; substitute the GitLab MCP equivalents where configured.
`$PROJECT` is URL-encoded (`acme%2Fapp`).

## Step 1 — Find the job

The MR's head pipeline, then the `vulnerability_scan` job in it:

```bash
PIPELINE=$(glab api "projects/$PROJECT/merge_requests/$MR_IID" \
  | jq -r '.head_pipeline.id')

JOB=$(glab api "projects/$PROJECT/pipelines/$PIPELINE/jobs?per_page=100" \
  | jq -r '.[] | select(.name == "vulnerability_scan") | .id')
```

No `vulnerability_scan` job means the pipeline did not run one (the job is
gated on branch rules) — say so in the review rather than reporting a clean
scan. **A `success` status tells you nothing**: read the artifacts.

## Step 2 — Download the artifacts

```bash
glab api "projects/$PROJECT/jobs/$JOB/artifacts" > trivy-artifacts.zip
unzip -o trivy-artifacts.zip   # trivy-report.table.txt, trivy-report.json
```

Artifacts expire after a week. For an older MR, say the report has expired
instead of inferring a result from job status.

## Step 3 — Read both files

`trivy-report.json` carries **vulnerabilities only**. Secrets and
misconfigurations exist only in `trivy-report.table.txt` — always open it too.

Severity tally and the fixable HIGH/CRITICAL list:

```bash
jq -r '
  [.Results[]?.Vulnerabilities[]?] as $v
  | "total: \($v | length)",
    ($v | group_by(.Severity)[] | "\(.[0].Severity): \(length)"),
    ($v[] | "\(.Severity) | \(.VulnerabilityID) | \(.PkgName)@\(.InstalledVersion) -> \(.FixedVersion // "no fix")")
' trivy-report.json
```

Secrets and misconfigurations, from the table:

```bash
grep -nE '\(secrets\)|\(dockerfile\)|^(HIGH|CRITICAL):|^[A-Z]{2,}-[0-9]+ \((HIGH|CRITICAL)\)' trivy-report.table.txt
sed -n '/Report Summary/,/^Legend/p' trivy-report.table.txt
```

The summary table's `Secrets` and `Misconfigurations` columns are the fastest
check for whether either scanner fired at all.

> Print `file:line` and the rule id for a secret finding — **never the matched
> value**, even though Trivy masks it in its own output.

## Step 4 — Separate introduced from pre-existing

A finding present on the target branch is not this MR's fault. Re-run the same
two steps against the target branch's most recent pipeline and diff the
`VulnerabilityID` sets:

```bash
comm -13 <(jq -r '[.Results[]?.Vulnerabilities[]?.VulnerabilityID] | unique[]' target-trivy.json) \
         <(jq -r '[.Results[]?.Vulnerabilities[]?.VulnerabilityID] | unique[]' trivy-report.json)
```

Report introduced findings as MR findings; report pre-existing ones separately
so they get a ticket instead of blocking someone else's change.

## Note for `/deps`

Trivy's database and `yarn npm audit`'s advisory feed disagree, and Trivy is
usually ahead on freshly published CVEs — a repo can show `0 HIGH` from
`yarn npm audit` while the CI Trivy report lists more than a dozen. When a
`vulnerability_scan` artifact is available, treat it as an additional CVE
source, not a duplicate of the package manager's audit.
