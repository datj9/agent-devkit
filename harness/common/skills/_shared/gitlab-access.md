# GitLab Access — Shared Reference

Use this procedure whenever a skill needs to read data from GitLab (MR metadata, diffs, files, pipelines).

## Step 1 — Check memory

Look for a saved memory named `gitlab-auth-method`. If found, use the stored method and skip to Step 3.

## Step 2 — Discover access method

Try in order. **Stop at the first one that works:**

### Option A: GitLab MCP Server (best integration)

Check if a GitLab MCP server is configured by looking for available MCP tools with `gitlab` or `mcp_gitlab` in their names (e.g. `get_merge_request`, `list_merge_request_changed_files`).

If MCP tools are available, use them directly — they handle auth automatically:
```
# Fetch MR metadata
mcp: get_merge_request(project_id, merge_request_iid)

# Fetch MR diffs
mcp: get_merge_request_diffs(project_id, merge_request_iid)
# or: list_merge_request_changed_files / get_merge_request_file_diff

# Fetch file from branch
mcp: get_file_contents(project_id, file_path, ref)

# Post comment on MR
mcp: create_merge_request_thread(project_id, merge_request_iid, body)
# or: create_workitem_note

# Create MR
mcp: create_merge_request(project_id, source_branch, target_branch, title)
```

If no GitLab MCP is configured but the user wants this approach, **offer to set it up:**

> "Would you like to set up a GitLab MCP server? Three options:
>
> **1. Official GitLab HTTP endpoint** (recommended for self-managed GitLab):
> ```bash
> claude mcp add --transport http GitLab https://gitlab.example.com/api/v4/mcp
> ```
> Auth: OAuth 2.0 — browser opens on first use. No token config needed.
>
> **2. @zereight/mcp-gitlab** (full API coverage — files, pipelines, deployments, etc.):
> Add to `.claude/mcp-configs/mcp-servers.json`:
> ```json
> {
>   "mcpServers": {
>     "gitlab": {
>       "command": "npx",
>       "args": ["-y", "@zereight/mcp-gitlab"],
>       "env": {
>         "GITLAB_PERSONAL_ACCESS_TOKEN": "<your-token>",
>         "GITLAB_API_URL": "https://gitlab.example.com/api/v4"
>       }
>     }
>   }
> }
> ```
>
> **3. kopfrechner/gitlab-mr-mcp** (lightweight, MR review only):
> ```json
> {
>   "mcpServers": {
>     "gitlab-mr": {
>       "command": "npx",
>       "args": ["-y", "@kopfrechner/gitlab-mr-mcp"],
>       "env": {
>         "GITLAB_TOKEN": "<your-token>",
>         "GITLAB_API_URL": "https://gitlab.example.com/api/v4"
>       }
>     }
>   }
> }
> ```"

### Option B: glab CLI

```bash
glab --version 2>/dev/null
```
If available and authenticated, use glab commands directly. Skip to Step 3.

### Option C: GitLab API token

Check for a token in this order:
1. `$GITLAB_TOKEN` environment variable
2. `$GITLAB_PRIVATE_TOKEN` environment variable
3. `~/.config/glab-cli/config.yml` (glab stores tokens here)

### Option D: Ask the user

If no access method is found, **ask:**
> "I need GitLab access to fetch data. Which do you prefer?
> 1. Set up GitLab MCP server (best integration — see options above)
> 2. Install glab CLI: `brew install glab` then `glab auth login`
> 3. Provide a GitLab Personal Access Token — what env var or file path is it stored in?"

### Option E: No auth fallback (internal repos on VPN)

Try without auth header. If 401/403, go back to Option D.

## Step 3 — Save to memory (first time only)

After the first successful GitLab access, **save the working method to memory** so future sessions skip discovery:

```markdown
---
name: gitlab-auth-method
description: User's preferred GitLab access method and configuration for the team's GitLab instance
type: reference
---

GitLab host: <host>
Access method: <MCP server | glab CLI | API token>
Details: <MCP server name | "glab managed" | env var name | file path>
```

## Common operations (non-MCP fallbacks)

Use these when MCP is not available and you're using glab CLI or direct API calls.

### Fetch MR metadata
```bash
# glab
glab mr view ${MR_IID} --repo "${PROJECT_PATH}" --output json

# API
curl -s --header "PRIVATE-TOKEN: ${TOKEN}" \
  "https://${GITLAB_HOST}/api/v4/projects/${PROJECT_PATH}/merge_requests/${MR_IID}"
```

### Fetch MR diff
```bash
# glab
glab mr diff ${MR_IID} --repo "${PROJECT_PATH}"

# API
curl -s --header "PRIVATE-TOKEN: ${TOKEN}" \
  "https://${GITLAB_HOST}/api/v4/projects/${PROJECT_PATH}/merge_requests/${MR_IID}/changes"
```

### Fetch file from a branch
```bash
# API
curl -s --header "PRIVATE-TOKEN: ${TOKEN}" \
  "https://${GITLAB_HOST}/api/v4/projects/${PROJECT_PATH}/repository/files/${FILE_PATH_ENCODED}/raw?ref=${BRANCH}"
```

### Create MR
```bash
# glab
glab mr create --title "[${TICKET_ID}] ${SUMMARY}" \
  --description "${BODY}" \
  --source-branch "${SOURCE}" \
  --target-branch "${TARGET}" \
  --assignee "${ASSIGNEE}" \
  --reviewer "${REVIEWER1},${REVIEWER2}" \
  --label "${LABEL}"
```

Prefer `glab mr create`. If you build the MR with `glab api` instead, **pass
reviewers as a JSON array and read them back.**

The create endpoint accepts `reviewer_ids`; the trap is how `glab api` encodes
it. On a `POST` the fields become a JSON body, and `glab` never parses a
bracketed field name there: `-f 'reviewer_ids[]=<id>'` arrives as one literal
key that GitLab ignores. Older `glab` sends it anyway, so the MR is created with
**no reviewer** and the command exits 0 (the scalar `assignee_id` does apply, so
it looks right until someone opens the reviewers field). `glab` 1.120+ rejects
the bracketed name instead. Either way, use `-F 'reviewer_ids=[<id>]'`.

The `validate-mr-create` hook does not save you here. It checks that the
parameter is *present in the command*, not that it took effect — so passing
`reviewer_ids[]` on create satisfies the hook and still yields an MR with none.

```bash
# -F parses the value as JSON, so reviewer_ids arrives as a real array
glab api --method POST "projects/${PROJECT_PATH}/merge_requests" \
  -f source_branch="${SOURCE}" -f target_branch="${TARGET}" \
  -f title="${TITLE}" -f description="${BODY}" \
  -F assignee_id=${ASSIGNEE_ID} -F "reviewer_ids=[${REVIEWER_ID}]" \
  -f labels="${LABEL}"

# confirm before reporting the MR as opened
glab api "projects/${PROJECT_PATH}/merge_requests/${MR_IID}" \
  | jq -r '.reviewers[].username'
```

Never report an MR as opened on the strength of the create call's exit code.
Read the reviewers back.

### Post comment on MR (general note, not anchored to a line)
```bash
# glab
glab mr note ${MR_IID} --message "${COMMENT}"

# API
curl -s --request POST --header "PRIVATE-TOKEN: ${TOKEN}" \
  --header "Content-Type: application/json" \
  --data "{\"body\": \"${COMMENT}\"}" \
  "https://${GITLAB_HOST}/api/v4/projects/${PROJECT_PATH}/merge_requests/${MR_IID}/notes"
```

### Post an INLINE comment anchored to a code line

To attach a comment to a specific line, create a **discussion** with a `position`
object. **`position` must be sent as nested JSON.** Flat form keys
(`-f "position[new_line]=91"`) are silently dropped — GitLab returns HTTP 201 with
`position: null` and the comment becomes a general note on the line nobody sees.

First fetch the three SHAs:
```bash
glab api "projects/${PROJECT_PATH}/merge_requests/${MR_IID}" \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['diff_refs'];print(r['base_sha'],r['head_sha'])"
```

Then POST a JSON body via `--input` (the `Content-Type` header is required, or you
get HTTP 415):
```bash
cat > /tmp/inline.json <<JSON
{
  "body": "${COMMENT}",
  "position": {
    "position_type": "text",
    "base_sha": "${BASE_SHA}",
    "start_sha": "${BASE_SHA}",
    "head_sha": "${HEAD_SHA}",
    "new_path": "${FILE_PATH}",
    "old_path": "${FILE_PATH}",
    "new_line": ${NEW_LINE}
  }
}
JSON

glab api --method POST --header "Content-Type: application/json" \
  "projects/${PROJECT_PATH}/merge_requests/${MR_IID}/discussions" \
  --input /tmp/inline.json
```

**Always verify** the response note has a non-null `position` — that is the only
proof it anchored. An **unchanged context line** must also carry `"old_line": <n>` —
with only `new_line`, GitLab returns 201 and silently drops the anchor. Added (`+`)
lines need `new_line` alone. `new_line` must point at a line added or shown as context in
the MR diff, not a working-tree line number — resolve it against the diff **before**
posting, because a comment that has to be deleted afterwards has already notified every
MR participant. `start_sha` is its own entry in `diff_refs`; reusing `base_sha` for it
breaks the anchor once the target branch has moved. The `/post-gitlab-review` skill wraps
all of this (resolve anchor → build JSON → post → verify anchor).

## Writing to an MR: the write-once rule

Comments and replies are **not idempotent** — POST twice and the author gets two
identical comments to clean up by hand. Two traps produce that, and both have bitten:

1. **Verifying by parsing the response.** `glab` writes progress chatter to stderr, so
   a response captured with `2>&1` can fail to parse even though the write succeeded.
   Treating that as failure and retrying posts a duplicate. Trust the **exit code**;
   capture stdout and stderr to separate files. The converse also holds: a *rejected*
   call prints a perfectly parseable error body (`{"message":"403 Forbidden"}`) on
   stdout, so a parse that succeeds proves nothing. Check the exit code first and on
   its own — a failed `discussions` read that reads as "no existing comments" turns
   the dedupe off and duplicates the entire run.
2. **Retrying a failed write blindly.** A write can land and *then* report failure.
   Before any retry, **re-read** the thread or discussion list and check whether the
   body is already there.
3. **Letting the verify read clobber the write's error.** Give reads and writes
   *separate* stderr files. Point them at one file and the re-read that follows a
   failed POST overwrites the POST's error with its own empty stderr, leaving the
   caller with a blank failure message for the one thing they need to act on.
4. **Assuming a state toggle is free to repeat.** `PUT .../discussions/<id>?resolved=`
   converges the resource, so it is safe to repeat as far as *state* goes — and not
   at all safe as far as *side effects* go. GitLab writes a "resolved all threads"
   note to the MR activity feed on every call, nobody can delete it, and 11 no-op
   PUTs in one run put 11 of them in front of the author (acme/app!5920).
   **State-idempotent is not side-effect-idempotent.** GET the thread, read
   `notes[].resolved`, and only PUT when the flag actually needs to change. Note
   also that a reply is itself a resolvable note, so replying into a resolved thread
   reopens it — which is why replying "verified fixed" on a thread the author
   already resolved costs a feed entry and buys nothing.

So: read before you write (it doubles as an auth check), skip the write when an
identical body already exists, skip the flag write when the flag already matches, and
re-read before retrying. That makes a whole posting run safe to re-run after a partial
failure — the rerun skips what landed and writes nothing at all.

The `post-inline.sh` and `reply-resolve.sh` helpers implement this; prefer them over
hand-rolled `glab api` writes. If you must write by hand, follow the same order.

### Host resolution

`glab` resolves the GitLab host from the **cwd's git remote**. Run it from outside the
repo — a scratchpad, a temp dir — and every call fails with a bare `Unauthenticated.`
that looks like a token problem but is not. Either run from inside the repo, or set
`GITLAB_HOST=<host>` (both helpers pass it through as `glab --hostname`).
