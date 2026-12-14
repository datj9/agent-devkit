# Examples

## Worked example — pattern 2

The line anchors below were verified against `harness/` when this example was
written. They are illustrative: re-ground every anchor against the current source
when you run the skill for real. "Never fake precision" applies to the example too.

> **Question:** "How does the branch-name rule actually stop me creating a bad branch?"

**Quick Picture**
Claude Code fires a `PreToolUse` hook on every `Bash` call. The branch validator
ignores everything that isn't a branch *creation*, extracts the new branch name,
builds a regex from the repo's `devkit-plan.json`, and exits non-zero when the
name doesn't match — which the CLI surfaces as a denied tool call.

**Where It Lives**

| Piece | Where | Role | Triggered by |
|---|---|---|---|
| Hook registration | `harness/common/settings.json:24` | Wires the script into `PreToolUse` / `Bash` | Every Bash tool call |
| Early exit | `harness/common/hooks/validate-branch-name.sh:12` | Skips anything not `git checkout -b` / `switch -c` | Command string match |
| Branch extraction | `harness/common/hooks/validate-branch-name.sh:17` | Pulls the new branch name out of the command | Passed the early exit |
| Config load | `harness/common/hooks/validate-branch-name.sh:29` | Reads `$CLAUDE_PROJECT_DIR/.claude/devkit-plan.json` | Every validated creation |
| Pattern + verdict | `harness/common/hooks/validate-branch-name.sh:65,73` | Assembles `^(types)/(ticket)$`, exits 1 on mismatch | Branch name |
| hotfix base guard | `harness/common/hooks/validate-branch-name.sh:85` | `hotfix/*` may only branch off `master`/`main` | Branch type is `hotfix` |

**The Flow**

```mermaid
flowchart LR
    A["Bash tool call"] --> B["PreToolUse hook"]
    B --> C{"git checkout -b<br/>or switch -c?"}
    C -->|no| D["exit 0 — allow"]
    C -->|yes| E["extract branch name"]
    E --> F["load devkit-plan.json<br/>branch_types + ticket_pattern"]
    F --> G{"matches<br/>type/ticket?"}
    G -->|no| H["exit 1 — denied"]
    G -->|yes| I{"type is hotfix?"}
    I -->|no| D
    I -->|yes| J{"base is<br/>master/main?"}
    J -->|yes| D
    J -->|no| H
```

**A Concrete Example**
`git checkout -b my-changes` reaches the hook. Line 12 matches, line 17 sets
`BRANCH=my-changes`, and with the shipped default `ticket_pattern` of
`(EP|LT|AI|DO)-[0-9]+` the assembled pattern is
`^(feat|cr|fix|…)/((EP|LT|AI|DO)-[0-9]+)$`. `my-changes` has no `<type>/` prefix,
so line 73 prints the required shape plus examples and exits 1 — the branch is
never created.

**Why It's Built This Way**
Enforcing at the tool layer instead of in `.git/hooks/` means the agent receives
the rejection as actionable tool feedback, and the check still applies in git
worktrees, which don't share the main checkout's hooks directory.

**Look Here Next**
`tests/test_git_workflow_hooks.py:44` onward for the accepted/rejected cases, and
`rules/git-workflow.md` for the branch-name contract itself.
