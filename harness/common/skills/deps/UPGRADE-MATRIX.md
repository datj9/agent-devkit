# Upgrade Matrix

Lockfile-to-command reference for `/deps`. SKILL.md Step 1 resolves the package
manager from this table instead of duplicating it.

## Detection matrix

Detect by lockfile present at repo root, in this priority order. A repo may match
more than one ecosystem (polyglot) — run each matched ecosystem independently and
report per-ecosystem. All commands below are verified against the real repos.

Both node repos use `nodeLinker: node-modules`, so `npm outdated`/`npm audit`
work even under yarn Berry. yarn Berry has no built-in read-only outdated command
(it needs a third-party plugin neither repo installs) and its interactive upgrade
form is a TTY prompt — use the `npm outdated --json` row commands instead.

| Lockfile at root | Ecosystem | Outdated (read-only) | CVE audit | Upgrade one pkg (major-capped) | Revert one pkg |
|---|---|---|---|---|---|
| `yarn.lock` | node (yarn Berry) | `npm outdated --json` (node-modules linker) | `yarn npm audit --json --severity high` | `yarn up '<pkg>@<exact-target>'` (exact version from Step 3, never `^current`) | `git checkout -- package.json yarn.lock && yarn install` |
| `package-lock.json` | node (npm) | `npm outdated --json` | `npm audit --json --audit-level=high` | `npm install <pkg>@<exact-target>` | `git checkout -- package.json package-lock.json && npm install` |
| `uv.lock` | python (uv) | `uv tree --outdated --depth 1` | `uv export --format requirements-txt --no-hashes -o /tmp/deps-req.txt && uvx pip-audit -r /tmp/deps-req.txt --no-deps` | `uv lock --upgrade-package '<pkg><<next-major>'` then `uv sync` | `git checkout -- pyproject.toml uv.lock && uv sync` |
| `poetry.lock` | python (poetry) | `poetry show --outdated` | `uvx pip-audit` (or `poetry export ... \| uvx pip-audit -r -`) | `poetry add '<pkg>@^<current>'` (caret caps at next major) | `git checkout -- pyproject.toml poetry.lock && poetry install` |
| `requirements.txt` only | python (pip) | `pip list --outdated` | `uvx pip-audit -r requirements.txt` | edit pin to `<pkg>><current>,<<next-major>` + `pip install -U <pkg>` | `git checkout -- requirements.txt` |

## Major-cap upgrade forms

`<exact-target>` = the specific in-range version chosen in Step 3 (so
`package.json` and the report agree). `<next-major>` = current major + 1 (e.g.
pydantic 2.7 becomes `'pydantic<3'`) — this is what enforces the "never
auto-bump a major" policy even when the declared range is unbounded
(`pydantic>=2.7` in agent-service/loki would otherwise jump to v3).

- node (yarn Berry): `yarn up '<pkg>@<exact-target>'` — exact target version.
- node (npm): `npm install <pkg>@<exact-target>` — exact target version.
- python (uv): `uv lock --upgrade-package '<pkg><<next-major>'` then `uv sync`.
- python (poetry): `poetry add '<pkg>@^<current>'` — caret caps at next major.
- python (pip): edit pin to `<pkg>><current>,<<next-major>` + `pip install -U <pkg>`.

## CVE classification

Read `fixAvailable`/`range` (node) or the pip-audit fix version (python) to
decide "fixable in-range" vs "major required for CVE-<id>" — never eyeball.

## Per-repo verify commands

Verification must use non-mutating commands only. `ruff check --fix`,
`ruff format`, and any Makefile target that wraps them rewrite source and would
pollute the upgrade commit.

- **node-api** (`yarn@4.12.0`): `yarn codegen` first, then `yarn test` (jest) and
  `yarn lint`. `src/generatedTypes/` is gitignored, so a fresh checkout or a new
  worktree has none: skipping codegen fails the bulk of the suite with
  "Could not locate module @generatedTypes/..." and reads as an upgrade
  breakage. Re-run it after any `@graphql-codegen/*` bump too.
  After bumping any `serverless*` package, also smoke-check that every plugin
  still loads — `test`/`lint` never initialise serverless, so a plugin-load
  break is invisible until the deploy job. Run it under the Node major the
  `deploy_aws` job uses, not your local one: the break below depends on Node
  version, and a newer local Node passes it.

  ```bash
  for p in serverless-esbuild serverless-offline serverless-offline-sqs \
           serverless-prune-plugin serverless-s3-local; do
    node -e "require('$p')" >/dev/null 2>&1 || echo "FAILS: $p"
  done
  ```

  Real case: `serverless-offline 13.10.x` moved `main` to a `.cjs` shim that
  `require()`s an ESM file, breaking serverless 3.40 plugin resolution on any
  Node without `require(ESM)`. It passed `test` + `lint` locally and failed
  every `deploy_aws` service. Check `node --version` matches CI before trusting
  a clean smoke run. Hold it at exactly `13.9.0` — `^13.9.0` still
  resolves to 13.10.x.
- **web-app** (`yarn@3.4.1`, turbo monorepo, single root `yarn.lock`): run from
  repo root — `yarn up` applies across all workspaces. Verify `yarn test` (jest,
  `--runInBand`, slow). User may substitute `yarn turbo run test --filter=<app>`
  to bound the loop.
- **loki** (uv): `uv run pytest`, `uv run ruff check .`. `loki/Makefile` has no
  test/lint targets — use the raw commands.
- **agent-service** (uv + Makefile): use only non-mutating targets — `make test`,
  `make typecheck`, `make lint-imports`, `make security-check`. Never
  `make lint` (runs `ruff --fix`), `make format`, or `make check` (runs format).

## Non-mutating clean-check

After every verify, run `git status --porcelain`. Any change outside
`package.json`/`yarn.lock` (node) or `pyproject.toml`/`uv.lock` (uv) means abort
that upgrade as "verify mutated tree" and revert it per the matrix.
