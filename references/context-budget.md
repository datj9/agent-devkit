# Context Budget Rules

## Read Depth by Context Window

- **< 500K tokens:** Read only frontmatter, status fields, or summaries. Never read full artifact bodies in the orchestrator.
- **>= 500K tokens (1M models):** Full body reads permitted when content is needed for decisions.

## Orchestrator Rules (10-15% usage max)

1. NEVER read source files — delegate to agents
2. NEVER inline diffs — agents read from git
3. NEVER read agent definition files — subagent_type auto-loads them
4. Call devkit-state.sh for state — parse JSON output, don't read STATE.md
5. Each agent dispatch: ~2-3K tokens overhead

## Agent Context Load

| Agent | Reads | Does NOT read |
|-------|-------|---------------|
| Planner | Ticket description, project structure (ls), existing patterns | Full source files |
| Coder | .devkit/plan.md, only files listed in plan | Other source files, previous reviews |
| Tester | Plan + git diff (implemented code) | Planner output, security rules |
| Reviewer | Git diff only | Plan, test files, security rules |
| Security | Git diff only | Plan, test files, review output |
| Debugger | Error logs, stack trace, relevant source files | Plan, tests |

## Context Monitor Thresholds

| Tool uses | Level | Action |
|-----------|-------|--------|
| < 80 | GOOD | No action |
| 80-120 | WARNING | Warn: "Context getting heavy." |
| > 120 | CRITICAL | Auto-checkpoint + warn: "Save progress now." |
