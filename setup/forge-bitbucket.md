# Forge setup: Bitbucket Cloud

agent-devkit talks to Bitbucket Cloud through REST 2.0
(`https://api.bitbucket.org/2.0`), wrapped by the forge adapter
(`.claude/bin/devkit-forge`). A repo whose `origin` is on bitbucket.org needs no
config. Bitbucket Data Center / Server uses a different API and is not supported.

## Required: credentials in the environment

One of:

| Variable(s) | What it is |
|---|---|
| `BITBUCKET_TOKEN` | Repository or workspace access token (sent as `Bearer`) |
| `BITBUCKET_USERNAME` + `BITBUCKET_APP_PASSWORD` | Your username and an app password (sent as Basic auth) |

Permissions: Pull requests (read, write), Issues (write) if `tracker` is
`bitbucket-issues`, Pipelines (read, write) for CI variables. Keep the values in
a secret manager or keychain and export them from your shell profile - never
commit them.

Check: `.claude/bin/devkit-forge meta https://bitbucket.org/<ws>/<repo>/pull-requests/<n>`

## Bitbucket specifics the adapter handles

- **Inline comments** anchor with `inline: {path, to: <new line>}`. Bitbucket
  accepts a line outside the diff and shows it as outdated, so the adapter
  refuses such a line before posting.
- **Threads** are a top-level comment plus its replies (`parent`). The thread id
  is the top-level comment id.
- **Resolve** uses `POST /pullrequests/<id>/comments/<comment_id>/resolve`
  (reopen: `DELETE` on the same path). This is the Bitbucket equivalent of
  resolving a GitHub review thread or a GitLab discussion; only top-level comments
  carry the flag. Older workflows used PR *tasks* for the same purpose - the
  adapter does not create tasks.
- **Issues**: the repo's issue tracker must be enabled. Bitbucket issues have no
  free-form labels, so label and severity go in the body.
- **CI variables** are Pipelines variables: scope `*` = repository variables, any
  other scope = the deployment environment with that name. `--masked` stores a
  *secured* variable, whose value Bitbucket never returns.
- **PR creation** has no assignee; the author owns the PR. Add reviewers with
  `reviewers: [{"uuid": "{...}"}]` in the create body.
