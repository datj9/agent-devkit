# Sections of a generated verify-<app> skill

Every section is grounded in what the repo interview found. No placeholders.

- **Launch:** the exact command and how to tell it is *usable* (not just that
  a process answers; a DB health check can pass while init scripts still run).
  Must reach a usable state from an empty data dir, including migrations and
  seed data. Include teardown. For a short-lived CLI: build once, then run each
  drive in its own isolated PTY/tmux session.
- **Doctor:** one read-only check: process up, right build, port owned by us,
  auth valid. Run it first whenever anything looks off.
- **Drive:** the harness recipe with real selectors and commands from this
  repo. Prefer stable handles (ARIA labels, data attributes, prompt strings,
  routes) over coordinates and tab order.
- **Evidence:** what to capture and where. Proof standards: exercise the real
  user path, not internal setters or test-only endpoints; capture the action
  and the resulting state; verify side effects (files, rows, messages) as well
  as what is visible; mock only where a production boundary already isolates
  the external system. For a dry-run or test mode, observe what it really
  skips (files, network, git refs) instead of trusting its name.
- **Cleanup:** kill what you started, never by process name. Remove instances
  and scratch state, never the evidence; proof survives in a named location.
- **Helpers:** any shipped script is executable and its invocation is shown in
  the skill body.
