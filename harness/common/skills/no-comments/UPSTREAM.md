# Upstream provenance

Adapted from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by
Lauren Tan (MIT License, see `LICENSE.pstack`).

| Field | Value |
| --- | --- |
| Upstream repo | `cursor/plugins` |
| Upstream commit | `37a77f767cd0a409a746e00bff005f6a9166d218` |
| Upstream date | 2026-12-18 |
| Upstream path | `pstack/skills/no-comments/SKILL.md, agents/comment-sicko.md` |

## Local changes

- Comment Sicko is a sibling brief (`COMMENT-SICKO.md`) spawned as a general-purpose subagent, not a registered agent, so it works on every install target.
- `/why` replaced by tracing callers, `git log -L`, `git blame`; `/architect` replaced by the `codebase-design` skill.
- pstack principle-skill references and poteto-mode subagent rules dropped; intent inlined.
- Added a project-checks step and devkit guardrail sections.
- Suppression list extended with Python (`# type: ignore`, `# noqa`).
