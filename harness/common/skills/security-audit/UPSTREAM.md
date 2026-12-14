# Upstream provenance

Vendored from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill)
(MIT License — see `LICENSE.cloudflare`).

| Field | Value |
| --- | --- |
| Upstream commit | `c1c8a8c1471069fb0e188eeaff69b8e8db6564a8` |
| Upstream date | 2026-09-14 |
| Upstream path | `skills/security-audit/` |
| Local mirror | `upstream/` |

Do **not** edit files under `upstream/` in place to "fix" local behavior.
Put local deltas in `SKILL.md` / `LOCAL.md` so the next upstream sync is a
clean `rsync` of `upstream/`.

## Local deviation: `upstream/WORKFLOW.md`

Upstream's `SKILL.md` is stored as `upstream/WORKFLOW.md` (content unchanged).
Harnesses that scan skill dirs recursively would otherwise register a nested
`upstream/SKILL.md` as a second, auto-triggering `security-audit` skill that
bypasses this wrapper. Companions still say "`SKILL.md`" internally; read that
as `upstream/WORKFLOW.md`.

Sync procedure:

```bash
rsync -a --delete <upstream-checkout>/skills/security-audit/ upstream/
mv upstream/SKILL.md upstream/WORKFLOW.md
```
