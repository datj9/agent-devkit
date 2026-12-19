---
name: create-verification-skill
description: Generates a project-local verify-<app> skill that launches the real app, drives it the way a user does (web, CLI/TUI, service, desktop), and captures evidence, then proves the generated skill by running it once.
disable-model-invocation: true
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
  upstream: cursor/plugins@37a77f7
---

# Create a verification skill

Every serious project needs a scripted way to drive the real app and prove
behavior: launch it, exercise a feature the way a user would, capture
evidence. This skill generates that as a project-local skill tailored to the
repo. Write its output for the next agent, not a human: it will be read cold,
mid-task, by an agent that has never seen the app.

> Adapted from pstack (MIT, see `LICENSE.pstack`). Provenance: `UPSTREAM.md`.

**Where it goes:** the repo's project skill dir for the installed harness:
`.claude/skills/verify-<app>/` (Claude Code), `.agents/skills/verify-<app>/`
(Codex, dsh). Use the one that exists; ask if several do.

## 1. Interview the repo, not the user

Answer from the codebase; ask the user only what you cannot observe.

- **Surface:** what does a user touch? Web UI, CLI/TUI, desktop, API, mobile,
  library. Pick the primary one; note the rest.
- **Run:** how does it start locally? Prefer the repo's documented dev command
  (package scripts, Makefile, README). Note ports, env vars, seed data, auth.
- **Drive:** existing harnesses first (Playwright/Cypress specs, expect
  scripts, PTY helpers, curl-able endpoints, a debug port). Only then a generic
  recipe: browser/CDP for web and Electron, tmux/PTY for CLI/TUI, plain HTTP
  for services.
- **Observe:** screenshots, terminal transcripts, response bodies, logs, exit
  codes, DB state.
- **Isolate:** can two instances run side by side (ports, data dirs,
  profiles)? If not, the generated skill says so and refuses to double-drive
  a shared instance.

If the checkout does not build or start as-is, fix that first or report it
precisely; a skill written against a broken base teaches wrong steps. If an
irrelevant missing asset blocks startup, the generated skill may create it,
marked as verification scaffolding, and remove it in cleanup.

## 2. Generate the skill

Write `verify-<app>/SKILL.md` with frontmatter (`name: verify-<app>` and a
`description` naming the app, the surface, and when to reach for it; without
frontmatter it never registers) and these sections, each grounded in what the
interview found, no placeholders:

**Launch**, **Doctor**, **Drive**, **Evidence**, **Cleanup**, **Helpers**.
What each must contain, including the proof standards, is in
[SKILL-SECTIONS.md](SKILL-SECTIONS.md); read it before writing.

## 3. Seed the feature map

Create `verify-<app>/features/README.md` plus one file per user-facing feature
(top 3-5 to start, from routes, commands, menus, docs), shaped like
[references/feature-map-example/](references/feature-map-example/README.md).
Each file has four H2s: `Sub-features`, `How to get to it (user POV)`,
`Driving it with <harness>`, `Gotchas`. If seed data lacks a precondition a
journey needs, the journey fails and the reason goes in `Gotchas`; never
weaken the journey to make it pass. A proof that drives one convenient entry
point is incomplete when the map lists others.

## 4. Prove the generated skill before handing it over

Run its instructions end to end once: launch, doctor, drive ONE mapped
feature, capture evidence, clean up. Confirm the evidence still exists after
cleanup. Fix what fails, and run cleanup after every failed attempt so broken
runs do not strand processes and ports. A generated skill never executed is a
draft. If you proved it in a stand-in (container instead of a fresh VM, local
stack instead of remote), list every setup step the stand-in did that the real
target will not; those stay unverified.

## 5. Hand off

Report the surface, the launch and drive recipe, the mapped features, where
the evidence lives, and anything left unverified. When the app changes, rerun
this skill on the affected features to keep the map honest.

## Common Rationalizations

| Excuse | Why it is wrong |
| --- | --- |
| "Tests already pass, that's proof" | Tests prove what someone thought to assert. The skill proves the user path. |
| "Seed data is missing, I'll loosen the check" | A weakened journey hides the gap. Fail it and log the reason in `Gotchas`. |
| "I wrote it carefully, no need to run it" | An unexecuted skill is a draft. Step 4 is the deliverable. |

## Verification

- [ ] Generated skill has frontmatter and no placeholders.
- [ ] One feature was driven end to end with evidence that survived cleanup.
- [ ] Unverified stand-in steps are listed in the handoff.
