# Refactor Candidates

After GREEN — and only after GREEN — look for:

- **Duplication** → extract a function / class
- **Long methods** → break into private helpers; keep tests on the public interface
- **Shallow modules** → combine or deepen (Call the Skill tool with "codebase-design")
- **Feature envy** → move logic to where the data lives
- **Primitive obsession** → introduce value objects (e.g. `Money`, `BankCode` instead of raw strings)
- **Existing code** the new code reveals as problematic

After each refactor step:

- Re-run the test suite — all green before the next step
- Don't add tests for the refactor itself; behavior didn't change
- Don't bundle unrelated refactors into the same commit — one isolated change per commit (see `.claude/rules/git-workflow.md`)

If a refactor reveals missing test coverage, that's a signal to go back to RED for the uncovered behavior, not to "test the refactor".
