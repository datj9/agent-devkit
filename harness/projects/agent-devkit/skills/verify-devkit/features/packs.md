# Review rule packs

`install.sh` writes the committed review rule packs under `.opencodereview/` — `rule.json` merged first-match-wins from stack packs, language packs and the common pack (catch-all `**/*` last), and `security-rule.json` copied verbatim — so `/review` and `/audit` resolve the same checklist for every engineer and CI job.

## Sub-features

- `rule-merge` — `.opencodereview/rule.json` = stack pack rules → language pack rules → common pack, `include`/`exclude` unioned, common `**/*` catch-all last.
- `security-pack` — `.opencodereview/security-rule.json` copied verbatim: one rule, path `**/*`, security baseline categories, no ISO control IDs in the base.
- `stack-packs` — `--pack react-antd|hasura|serverless-yup|django-drf|python-ai`: rules land in `rules/packs/<pack>/` and the pack's review rule is prepended (first match wins).
- `compliance-pack` — `--pack iso27001`: always-on rule (no `paths:`) inlined into `.claude/CLAUDE.md` / `AGENTS.md` / `GEMINI.md`, mapping categories to ISO 27001 control IDs; no review rule file.
- `dogfood-copies` — the devkit repo's own `.opencodereview/{rule,security-rule}.json` mirror `harness/common/opencodereview/*` and must be regenerated when the source packs change.

## How to get to it (user POV)

- `./install.sh <language...> [--pack <pack>]... <target>` — the pack files only exist after install.
- `ocr delegate rule --format json --rule .opencodereview/security-rule.json <path>` shows which rule wins for a file (when the optional `ocr` CLI is installed).
- The devkit repo itself is tested by `python3 -m pytest -q tests/test_review_rule_pack.py tests/test_stack_packs.py`.

## Driving it with bash

Preconditions: `cd "$DEVKIT"`; `mkdir -p "$ROOT/pk" "$ROOT/pk2"`; `git -C "$ROOT/pk" init -q`; `git -C "$ROOT/pk2" init -q`.

- **Merged order with a stack pack**: `bash install.sh typescript "$ROOT/pk" --pack hasura` → exit 0; `jq -r '.rules[0].path' "$ROOT/pk/.opencodereview/rule.json"` → `**/*.{graphql,gql}`; `jq -r '.rules[-1].path' "$ROOT/pk/.opencodereview/rule.json"` → `**/*`; `jq -r '.rules[0].rule' "$ROOT/pk/.opencodereview/rule.json" | grep -c Hasura` → 2.
- **Stack pack rule installed**: `test -f "$ROOT/pk/.claude/rules/packs/hasura/hasura-graphql.md"` → true.
- **react-antd pack wins first-match for tsx**: `bash install.sh typescript "$ROOT/pk2" --pack react-antd` → `jq -r '.rules[0].rule' "$ROOT/pk2/.opencodereview/rule.json" | grep -c '@ui/'` > 0.
- **Security pack verbatim**: `cmp "$ROOT/pk/.opencodereview/security-rule.json" "$DEVKIT/harness/common/opencodereview/security-rule.json"` → identical; `jq -r '.rules | length' ...` → 1; `jq -r '.rules[0].path' ...` → `**/*`.
- **Compliance pack**: `bash install.sh typescript "$ROOT/pk" --pack iso27001` → `test -f "$ROOT/pk/.claude/rules/packs/iso27001/iso27001.md"`; `grep -q 'ISO 27001 compliance pack' "$ROOT/pk/.claude/CLAUDE.md"`; the source pack ships a single rule file — `ls "$DEVKIT/harness/packs/iso27001"` → `rules` (no `opencodereview/rule.json`).
- **Pack tests**: `python3 -m pytest -q tests/test_review_rule_pack.py tests/test_stack_packs.py` → all pass (skips only if `jq` is absent).
- **Dogfood copy in sync**: after editing `harness/common/opencodereview/*`, regenerate the repo's own copy (`bash install.sh typescript python "$DEVKIT"` — `.claude/` is gitignored) and confirm `cmp "$DEVKIT/.opencodereview/security-rule.json" "$DEVKIT/harness/common/opencodereview/security-rule.json"` is identical.

## Gotchas

- Without `jq` the installer falls back to copying the common pack only and prints a WARNING — the merge assertion then fails.
- First-match-wins: a catch-all `**/*` in a language or stack pack is forbidden (tests assert it) because it shadows every common rule below.
- Never hand-edit `.opencodereview/*.json` in a consumer repo — edit `harness/*/opencodereview/rule.json` or `harness/packs/<name>/opencodereview/rule.json` and reinstall.
- The `iso27001` pack ships a single always-on rule; install.sh inlines it into the instruction file instead of the rule index.
- `ocr` is optional; if present use delegation mode only — never `ocr review`, `ocr scan`, or `ocr config provider` against a private repo.
