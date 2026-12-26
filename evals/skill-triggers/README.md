# Skill trigger evals

Checks that a prompt routes to the right skill and *not* to its look-alike. The devkit ships
deliberate pairs — a formal skill and a quick one — whose descriptions point at each other;
these cases keep that routing honest.

## Cases

`cases/<skill>.json`, one per skill:

```json
{
  "skill": "quick-review",
  "positive": ["Sanity check the function I just wrote in src/price.ts, nothing formal."],
  "negative": [{ "prompt": "Run the formal review on PR !1234 ...", "owner": "review" }]
}
```

- **positive** — passes when the session invokes this skill. At least 3.
- **negative** — a prompt that belongs to `owner`; passes when this skill is *not* invoked. At least 2.
- A skill with `disable-model-invocation: true` (e.g. `/audit`) cannot be picked by the model,
  so it has no positives — its partner's negatives guard it instead (`quick-audit` → `audit`).
- Write prompts the way an engineer would ask, not by copying the description's trigger phrases.

## Tiers

| Command | Calls a model | What it catches |
|---|---|---|
| `validate` | No | Malformed cases, unknown skills/owners, duplicate prompts; warns when two descriptions overlap ≥15% and fails at ≥40% |
| `rank [--min-rank1 N]` | No | Lexical TF-IDF ranking of each positive prompt against every description. A rough proxy — report-only, no CI threshold |
| `run [--skill X] [--runs N]` | Yes | Installs the harness into a temp project, runs each prompt with only the `Skill` tool allowed and hooks off, records the first skill invoked |
| `score FILE [--min-pass 95] [--markdown]` | No | Re-grades saved runs; exits 1 below the pass rate (live routing is sampled, so a threshold beats all-or-nothing). A session that never produced a result (auth, timeout) is `invalid`: excluded from the rate, and more than 10% invalid fails the run |

`tests/test_skill_trigger_evals.py` runs `validate` and the parsing/scoring logic in CI, and
requires both sides of every confusable pair to have cases. `tests/test_skill_guardrails.py`
requires every model-invocable skill to have a case file; skills written before these evals
are listed there and the list only shrinks.

A description change that makes routing worse is reverted and logged in
[`../skill-impact.md`](../skill-impact.md), so the same change is not tried twice.

## Current results (Claude Code 2.1.289, sonnet)

12 skills, 60 prompts: **58/60 (97%)** on one run. Repeating the two misses three times each
showed different causes:

- `bugfix` — a prompt said "here's the stack trace" without one, so the model asked for it
  (0/4). An eval bug: the prompt now carries a real trace, 15/15.
- `grilling` — "decision" prompts routed to `grill-me` 4/9 times, because `grilling` also
  claimed "grill me". Its description now covers a bare decision interview and points plans
  and PRDs at `/grill-me`: `grilling` 11/15 → 15/15, `grill-me` unchanged at 15/15.

One run hides a 30–40% confusion rate; use `--runs 3` before trusting a pair.

Built-in Claude Code skills (`code-review`, `security-review`, `simplify`) compete in the
same session, as they do for engineers; none stole a prompt. `validate` still warns on
static description overlap for 7 pairs — `tdd`/`test-driven-development` (27%),
`debugging`/`diagnose` (26%), `quick-audit`/`quick-review` (19%), `bugfix`/`diagnose` (18%),
`grill-me`/`grilling` (17%), `improve-codebase-architecture`/`zoom-out` (15%) and
`gap-check`/`prd-review` (15%). Live routing separates every pair that has cases; run
`validate` for the current list.
