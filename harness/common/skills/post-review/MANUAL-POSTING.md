# Manual posting - edge cases and debugging

Prefer `scripts/post-review.py` (see [SKILL.md](./SKILL.md)) - it does all of
this deterministically. Use this page only for a one-off comment or to debug an
anchor. Everything here works on GitHub, GitLab and Bitbucket Cloud: the forge
comes from the PR URL.

## Post one inline comment with the helper

```bash
# added (+) or unchanged context line - the helper reads the PR diff and picks
# the right anchor fields itself, so the same call works for both
"${CLAUDE_PLUGIN_ROOT}/skills/post-review/scripts/post-inline.sh" \
  "$PR_URL" "$FILE_PATH" "$LINE" "$BODY"
```

The helper is write-once: it lists existing threads first, skips a body already on
the PR, resolves the anchor from the PR diff before writing, and re-reads before
any retry, so a re-run after a partial failure cannot duplicate comments
(`_shared/forge-access.md`).

Exit 2 with `not a postable line` means the line is outside the PR diff and
**nothing was posted** - re-read the line number from the PR branch and post
again, or hand the finding to the summary note. Do not work around this by
posting anyway and cleaning up: the comment notifies every participant the
moment it is created, and a later delete does not unsend that.

Exit 1 with `NOPOS` means the forge accepted the comment but dropped the anchor;
the helper already removed its own stray comment. Never repost blindly on a
non-zero exit without re-reading the threads first.

General note (fileless findings only):

```bash
.claude/bin/devkit-forge comment "$PR_URL" "$BODY"
```

## Validate the anchor line

An anchor must point at a line **added or shown as context in the PR diff**.
Confirm the line number against the PR diff hunks - do **not** trust local
working-tree line numbers if the branch differs:

```bash
git show "origin/<source-branch>:<file_path>" | grep -n "<symbol>"
```

To see what the diff lets you anchor to (`-` lines advance only the old counter,
`+` lines only the new, context advances both):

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

## Per-forge anchoring rules (the adapter applies these)

| Forge | Inline anchor | Pitfall the adapter handles |
|---|---|---|
| GitHub | `path` + `line` + `side: RIGHT` on the head commit | a line outside the diff is rejected with HTTP 422 |
| GitLab (MR) | nested JSON `position` with `base_sha`, `start_sha`, `head_sha`, `new_line` | flat form keys are silently ignored; a context line also needs `old_line`; `start_sha` differs from `base_sha` once the target branch moves |
| Bitbucket Cloud | `inline: {path, to}` | a line outside the diff is accepted but shows as outdated |

## Severity -> placement

| Severity | Placement | Prefix |
|---|---|---|
| CRITICAL / HIGH / MEDIUM | inline on the line that needs changing | `**[CRITICAL]** ` / `**[HIGH]** ` / `**[MEDIUM]** ` |
| LOW | inline, phrased as optional | `**[Suggestion]** ` |
| No single line (missing tests, scope, PR-wide) | general note | none |
