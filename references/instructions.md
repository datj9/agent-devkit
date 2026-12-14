# Agent Operating Procedure

Reference for how an agent should orient itself in a project with the devkit
harness installed (`.claude/` present). This describes the procedure that
`harness/common/CLAUDE.md` (installed as the project's `CLAUDE.md`) puts into
effect — it doesn't replace or compete with it. If the two ever disagree,
`CLAUDE.md` in the target project is authoritative.

## Orientation Sequence

1. **Detect the stack.** Read `.claude/rules/` — language-specific rules live
   under `rules/<language>/` (e.g. `rules/typescript/`, `rules/python/`).
   Confirm the tech stack and constraints before writing code.
2. **Match the task to a skill.** Check the available skills listed in
   `CLAUDE.md` against the user's request — it separates the quick, informal
   checks from the formal gates they defer to. Each skill's own description
   says which one applies — see `SKILL.md` frontmatter.
3. **Follow the agent contract.** If dispatching a sub-agent role (Planner,
   Coder, Tester, Reviewer, Security), follow `agent-contracts.md` for its
   required completion marker and output artifact.

## Guardrails

- **Never guess imports or conventions** — trace existing files, or consult
  `rules/coding-style.md`.
- **Never skip tests** — a logic change gets a matching test update per
  `rules/testing.md`.
- **Use the project's canonical terminology** — `MR` not "PR", the project's
  actual default branch name, its actual environment names. Don't invent
  vocabulary the rest of the codebase doesn't use.
