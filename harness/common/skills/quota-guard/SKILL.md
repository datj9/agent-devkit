---
name: quota-guard
description: "Keeps long agent work inside the Claude Code 5-hour usage window: checks usage at each task boundary, pauses at a clean point at 85% (configurable), schedules a one-shot resume just after the reset, and arms a safety-net resume so a limit hit mid-task still picks up. Use when the user says stop before the 5-hour limit, pause and continue when the quota resets, watch my quota, or starts a long multi-task agent run."
argument-hint: "[pause %, default 85]"
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: productivity
  status: promoted
  source: agent-devkit
---

# Quota Guard

Long agent runs hit the 5-hour usage limit mid-task and stop dead until the window resets.
This skill pauses at a clean task boundary first, and schedules the resume for just after the reset.

## Check

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/quota-guard/scripts/quota_check.py" [--pause N] [--arm N]
```

Run it:

- at the start of the work;
- after every task boundary: a landed commit, an agent's report, a finished review;
- before dispatching new long work.

Never run it mid-edit. Defaults: pause at 85%, arm at 70%. A `[pause %]` argument sets `--pause`.

| DECISION | Action |
|---|---|
| OK | Continue. |
| ARM | Continue, and make sure exactly one safety-net resume is scheduled for `CRON`. |
| PAUSE | Go to Pause. |
| UNKNOWN | Continue. Tell the user once that the 5-hour usage isn't visible (the statusline isn't running, or Claude Code didn't report it), and check again at the next boundary. |

## Pause

1. Start nothing new. For a background agent:
   - if it is on its last step, let it finish;
   - otherwise message it to stop after the current step and report its state.
2. Write a self-contained resume prompt: the done list, the exact next step, the open questions
   and the guard settings. It must still work after a context compaction.
3. `CronCreate` with `cron` = `CRON`, `recurring: false` and the resume prompt. Replace an armed
   safety net rather than adding a second job (`CronList`, `CronDelete`).
   If `CronCreate` is a deferred tool, load it first with ToolSearch `select:CronCreate,CronList,CronDelete`.
4. Tell the user in one message: paused at N%, resumes at HH:MM, what is left, and how to resume
   early (say "continue") or cancel (delete the job).
5. If `RESUME_AT` is `unknown`, ask the user for the reset time shown by `/usage`. Never guess it.

## Resume

Runs when the cron fires, or after a hard stop.

1. Re-run the check. If it is still PAUSE (the cache can lag one render), re-schedule. Do this at
   most twice, then ask the user.
2. Check the real state before continuing: `git status`, `git log`, and which agent work landed.
   Never assume the interrupted step finished.
3. Redo an interrupted step from its start. If uncommitted half-edits make the state unclear, ask.
4. Continue from the next step, and keep checking at each boundary.

## Mid-task hard stop

- Once the limit hits, the session can't act until the reset. Only a cron scheduled earlier can
  wake it, which is why ARM schedules one.
- When the work ends, delete the safety net.

## Limits

- Claude Code only (`CronCreate`). Under Codex or dsh, report the resume time and stop.
- Jobs are session-only: the session must stay open and the machine awake. On macOS, run
  `caffeinate -i -t <seconds>` in the background.
- A stale cache (over 300 s old) is a lower bound.
- The cache is per account (`CLAUDE_CONFIG_DIR`).

## Verification

- [ ] Every boundary ran the check, and its DECISION was followed.
- [ ] At most one guard job exists (`CronList`), and it is deleted when the work ends.
- [ ] The pause message named the %, the resume time and the next step.
