---
name: wizard
description: Authors an interactive bash script that walks a human through a manual procedure only they can perform - provisioning credentials, CI/CD variables, AWS SSM/Secrets Manager values, GCP Secret Manager values, an unfamiliar third-party dashboard, or a one-off migration or cutover. Use when the user says "set up credentials", "walk me through provisioning X", "add a secret", "connect this third-party service", "one-off migration", or "cutover script". Don't invoke this for steps the agent can perform itself; for editing existing CI variables use /ci-variables.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: mattpocock/skills@c55ee46
---

# Wizard

A **wizard** is a bash script that walks a human, step by step, through a manual procedure that's tedious to do by hand and tedious to re-explain to an AI every time. It opens each URL, says exactly what to click and copy, captures the values, writes them where they belong (`.env`, a CI/CD variable on the repo's forge, an AWS SSM parameter, a GCP secret), confirms at every stage, and shows how many stages are left.

The delightful UX is already solved by [template.sh](template.sh): stage-by-stage progress, confirmation gates, cross-platform URL opening, hidden secret entry, idempotent `.env` upserts, CI-variable/AWS/GCP write helpers, and a closing summary. **Your job is only to scope the procedure and author its stages.** The library above the `STAGES` marker is identical in every wizard: never hand-edit it.

A wizard is ephemeral by default: written to `scripts/wizards/<name>.sh` (or `$TMPDIR` if throwaway), deleted when the job's done. Commit it only when the user wants a repeatable setup path that should live in the repo.

## Process

### 1. Scope the procedure

Work out every manual step the human must take and every value that gets captured along the way. Read the repo first, don't ask cold — see [STACK.md](STACK.md) for where common stacks read their values from (`.env.example`, the CI pipeline config, `serverless*.yml` SSM refs, Cloud Run env files). For a migration or transition, work out the current state, the target state, and the irreversible actions between them.

Then show the user the ordered list of stages and the values each produces, and confirm: they may add, drop, or reorder.

**Done when:** every stage is named in order, and for each captured value you know (a) where the human gets it, (b) where it's written (`.env`, a CI variable, an AWS SSM parameter, a GCP secret, or nowhere — some stages are pure actions), and (c) whether it's secret (hidden entry) or public.

### 2. Map each stage's journey

For each stage, write the precise path a human follows: which URL to open, what to do there, where a value is shown, which variable it fills — e.g. "Dashboard -> Developers -> API keys -> Reveal test key -> copy". Where you don't actually know the current UI or the exact command, say so and ask the user or check the docs: never invent steps that may not exist.

**Done when:** every stage traces to concrete instructions a stranger could follow.

### 3. Author the wizard

Copy `template.sh` to the target path. Replace the example stages with one `stage` per step, in dependency order. Use the library helpers: `stage`, `say`/`step`, `open_url`, `ask`/`ask_secret`, `write_env`, `set_ci_var`, `set_aws_ssm`, `set_gcp_secret`, `require_env_scope`, `pause`/`confirm`. Set `TOTAL_STAGES` to the number of stages you wrote.

Hold the bar the template sets: open the URL before asking for its value, use `ask_secret` for anything secret, `write_env` every persisted value, write only the values the target surface actually needs, call `require_env_scope` before any write scoped to an environment (it checks the `environments` list in `.devkit/config.json` and asks for a typed confirmation on protected ones), and `confirm` before any irreversible action. Each `stage` clears the screen so only the current step is visible: keep a stage to one focused task so nothing the human needs scrolls away. Don't touch the library above the marker. Never put a secret value literally in the script — every secret is captured at runtime via `ask_secret`.

### 4. Verify and hand off

- `bash -n <script>`; run `shellcheck` if available.
- `chmod +x <script>`.
- **Never execute it yourself**: it opens browsers, blocks on human input, and writes credentials. Trace it statically instead: every value from step 1 is captured and lands where step 1 said, and every `set_ci_var`/`set_aws_ssm`/`set_gcp_secret` name exactly matches a reference in the target surface (CI variable, `${ssm:...}`, `env_mapping`).
- Hand the run command to the user as `! scripts/wizards/<name>.sh` — don't run it for them.
- If it's a repeatable setup path, commit it and link it from the README so the next person runs the script instead of asking an AI. Otherwise, treat it as scratch and let it stay ephemeral.

Don't use a wizard for anything the agent can do itself (editing a config file, running a command that needs no human judgment) — that's a normal task, not a wizard.
