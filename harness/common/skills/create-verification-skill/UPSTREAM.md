# Upstream provenance

Adapted from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by
Lauren Tan (MIT License, see `LICENSE.pstack`).

| Field | Value |
| --- | --- |
| Upstream repo | `cursor/plugins` |
| Upstream commit | `37a77f767cd0a409a746e00bff005f6a9166d218` |
| Upstream date | 2026-12-18 |
| Upstream path | `pstack/skills/create-verification-skill/` |

## Local changes

- Output path `.cursor/skills/` replaced by the installed harness skill dir (`.claude/skills/` or `.agents/skills/`).
- Pointer to pstack `/maintain-verification-skill` (not vendored) replaced by "rerun this skill on the affected features".
- Generated-skill section spec moved to `SKILL-SECTIONS.md` (100-line budget).
- Added devkit guardrail sections. `references/feature-map-example/` is unchanged.
