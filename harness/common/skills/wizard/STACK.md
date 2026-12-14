# Stack: where wizard values come from

Adapted from mattpocock/skills (MIT). Read the relevant sources below before
scoping a wizard — don't ask the human cold for something already declared in
the repo.

## GitLab CI/CD variables (all repos)

- `.gitlab-ci.yml`: every `$VAR` / `${VAR}` reference in a job is a value that
  must exist as a GitLab CI/CD variable at the right `environment_scope`
  (`qc`, `uat`, `training`, `prod`, or `*`).
- `.opencodereview/` and other repo-root configs sometimes reference
  provider endpoints (`OCR_LLM_URL` etc.) — never wizard these into existence
  per `.claude/references/ci-security-triage.md`; that's a devops-owned gate.
- Write with `set_gitlab_var NAME VALUE ENV_SCOPE [masked]`.

## saturn (AWS)

- `.env.example` and `.env.*` (templates only — never write the real `.env*`
  files, see `.claude/rules/dangerous-actions.md`): declares local dev values.
- `serverless*.yml` under `src/services/<svc>/`: any `${ssm:/${self:provider.stage}/...}`
  reference is a value that must exist as an SSM parameter (SecureString) for
  that stage, under the matching path.
- `serverless/environment.common.yml` / `serverless/params.common.yml`: env
  var wiring for Lambda config getters (see the `create-queue` skill for the
  registration pattern — a project skill, installed only with
  `--project saturn`).
- Write with `set_aws_ssm NAME VALUE PROFILE` — `NAME` is the full SSM path
  (e.g. `/saturn/qc/MAILGUN_API_KEY`), `PROFILE` is the AWS CLI profile for
  that account (e.g. `acme-qc`).

## regulus (GCP)

- `worker/env_mapping/base.yml` and `worker/env_mapping/<slug>.yml`: the
  complete runtime env for a Cloud Run function/service — any key not already
  covered by `base.yml` needs a GCP secret.
- Secret Manager naming: `{env}-regulus-<KEY>` per environment project (see
  `new-cloud-run-function` skill — a project skill, installed only with
  `--project regulus`). `MASTER_API_KEY` / `FIELD_ENCRYPTION_KEY`
  are forbidden targets — the deploy asserts they're absent from resolved env.
- Write with `set_gcp_secret NAME VALUE PROJECT`.

## Cross-cutting

- `docker-compose*.yml` and framework config (Django `settings.py`, Node
  `config/`) sometimes declare defaults that make a value optional in some
  environments only — check before assuming every environment needs it.
- When a value belongs in more than one place (e.g. `.env` for local dev AND
  an SSM parameter for qc), write both in the same stage so the human copies
  it once.
