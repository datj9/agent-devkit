# Manual posting — edge cases and debugging

Prefer `scripts/post-review.py` (see [SKILL.md](./SKILL.md)) — it does all of
this deterministically. Use this page only for a one-off comment or to debug an
anchor.

## The one rule that matters: anchor with nested JSON

GitLab's discussions endpoint only reads `position` as a **nested JSON object**.
Passing it as flat form keys (`glab api -f "position[new_line]=91"`) is silently
ignored — the API returns HTTP 201 with `position: null`, so the comment lands as
a plain MR note instead of on the line. **Always** post inline comments with a
JSON body via `--input`, and **always verify** `position` came back non-null.

```bash
glab api --method POST --header "Content-Type: application/json" \
  "projects/${PROJECT_PATH}/merge_requests/${MR_IID}/discussions" \
  --input /tmp/inline.json
```

`--input` does not set a content type on its own, so the explicit
`Content-Type: application/json` header is required (otherwise HTTP 415).

## Gather inputs

1. Parse the MR URL → `PROJECT_PATH` (URL-encoded, e.g. `acme%2Fapp`) and `MR_IID`.
2. Fetch diff refs — the three SHAs every inline position needs:
   ```bash
   glab api "projects/${PROJECT_PATH}/merge_requests/${MR_IID}" \
     | python3 -c "import sys,json;r=json.load(sys.stdin)['diff_refs'];print(r['base_sha'],r['start_sha'],r['head_sha'])"
   ```

## Validate the anchor line

A `new_line` anchor must point at a line **added or shown as context in the MR diff**
(otherwise GitLab rejects or silently un-anchors it). Confirm the line number against
the MR diff hunks before posting — do **not** trust local working-tree line numbers if
the branch differs.

**Context lines need `old_line` as well.** For an added (`+`) line, `new_line` alone
anchors. For an **unchanged context line**, GitLab silently un-anchors a position that
carries only `new_line` — you must send both `new_line` and `old_line`. This bites
constantly on error-handling reviews, because a finding about *deleted* code (a removed
log, a dropped guard) has no added line to point at and lands on context.

`post-inline.sh` does this walk for you and refuses to post a line the diff does not
cover — you only need the snippet below when hand-building a request or working out
why an anchor was rejected. `-` lines advance only the old counter, `+` lines only the
new, context advances both:

```bash
python3 - "$DIFF_FILE" <<'PY'
import re, sys
cur = None; old = new = 0
for line in open(sys.argv[1]):
    line = line.rstrip('\n')
    m = re.match(r'^\+\+\+ b/(.*)', line)
    if m: cur = m.group(1); continue
    m = re.match(r'^@@ -(\d+)(?:,\d+)? \+(\d+)', line)
    if m: old, new = int(m.group(1)), int(m.group(2)); continue
    if line.startswith('-'): old += 1; continue
    if line.startswith('+'): print(f"{cur}:{new} ADD"); new += 1; continue
    print(f"{cur}:{new} CTX old_line={old}"); old += 1; new += 1
PY
```

Get correct line numbers from the MR branch:
```bash
git show "origin/<source-branch>:<file_path>" | grep -n "<symbol>"
```

## Severity → placement

| Severity | Placement | Prefix |
|---|---|---|
| CRITICAL / HIGH / MEDIUM | inline on the line that needs changing | `**[CRITICAL]** ` / `**[HIGH]** ` / `**[MEDIUM]** ` |
| LOW | inline, phrased as optional | `**[Suggestion]** ` |
| No single line (missing tests, scope, MR-wide) | general note | none |

## Post one comment with the helper

The helper builds the JSON, resolves the anchor from the MR diff, posts, and
verifies. It is write-once: it reads existing threads first, skips bodies already
on the MR, and re-reads before any retry, so a re-run after a partial failure
cannot duplicate comments (`_shared/gitlab-access.md`). Set `GITLAB_HOST` if not
running from inside the repo, and `START_SHA` when `diff_refs.start_sha` differs
from `base_sha` (it does as soon as the target branch has moved on).

```bash
# added (+) or unchanged CONTEXT line — the helper reads the diff and supplies
# old_line itself, so the same call works for both
"${CLAUDE_PLUGIN_ROOT}/skills/post-gitlab-review/scripts/post-inline.sh" \
  "$PROJECT_PATH" "$MR_IID" "$BASE_SHA" "$HEAD_SHA" "$FILE_PATH" "$LINE" "$BODY"
```

Exit 2 with `not a postable line` means the line is outside the MR diff and
**nothing was posted** — re-read the line number from the MR branch and post
again, or hand the finding to the summary note. Do not work around this by
posting anyway and cleaning up: the comment notifies every MR participant the
moment it is created, and a later delete does not unsend that.

Never repost blindly on a non-zero exit without re-reading the threads first.

General note (fileless findings only):
```bash
glab mr note "$MR_IID" --repo "$PROJECT_PATH_PLAIN" --message "$BODY"
```
