# Skill impact ledger

Append-only. When a change to a skill's `description:` (or a rule's `paths:`) is tried and
the evals show it made routing or loading worse, record it here before reverting, so nobody
re-tries the same change. Never edit or delete a row; add a new one if a later attempt
succeeds.

Run `scripts/skill-trigger-evals.py run --skill <name>` before and after the change; the
score columns are the pass rates it prints.

| Date | Skill | Attempted change | Before | After | Outcome |
|---|---|---|---|---|---|
