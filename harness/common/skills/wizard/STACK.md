# Stack: where wizard values come from

Adapted from mattpocock/skills (MIT). Read the relevant sources below before
scoping a wizard - don't ask the human cold for something already declared in
the repo.

## CI/CD variables (any forge)

- The CI pipeline config (`.github/workflows/*.yml`, `.gitlab-ci.yml`,
  `bitbucket-pipelines.yml`): every variable or secret a job references is a
  value that must exist on the forge at the right scope - `*` for repo-wide, or
  an environment name from `environments` in `.devkit/config.json`.
- Repo-root review/scan configs sometimes reference provider endpoints - never
  wizard these into existence per `.claude/references/ci-security-triage.md`;
  that is a gate owned by whoever owns CI.
- Write with `set_ci_var NAME VALUE ENV_SCOPE [masked]`.

## AWS

- `.env.example` and `.env.*` templates (never write the real `.env*` files,
  see `.claude/rules/dangerous-actions.md`): declares local dev values.
- Serverless / CDK / Terraform config: any SSM reference (e.g.
  `${ssm:/<stage>/...}`) is a value that must exist as an SSM parameter
  (SecureString) for that stage, under the matching path.
- Write with `set_aws_ssm NAME VALUE PROFILE` - `NAME` is the full SSM path
  (e.g. `/web/staging/MAILGUN_API_KEY`), `PROFILE` is the AWS CLI profile for
  that account. A path segment naming a protected environment asks for a typed
  confirmation.

## GCP

- Cloud Run / Cloud Functions env files: any key the runtime reads that is not
  already set in a shared base file needs a Secret Manager secret.
- Follow the repo's own secret naming convention (often `<env>-<service>-<KEY>`);
  check for keys the deploy explicitly forbids before writing anything.
- Write with `set_gcp_secret NAME VALUE PROJECT`.

## Cross-cutting

- `docker-compose*.yml` and framework config (Django `settings.py`, Node
  `config/`) sometimes declare defaults that make a value optional in some
  environments only - check before assuming every environment needs it.
- When a value belongs in more than one place (e.g. `.env` for local dev AND
  an SSM parameter for staging), write both in the same stage so the human
  copies it once.
