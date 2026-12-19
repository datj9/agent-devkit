# Quality bar for a formal verification

Every check `/create-formal-verification-skill` produces meets all of these.

- **True to the code.** Every part of the model points to code a reviewer can
  open. One atomic step in the model is one atomic step in the code. Names come
  from this repo.
- **Able to fail.** Show each property failing on a broken variant (a removed
  check, a reordered step). A check never seen failing proves nothing.
- **Findings stay findings.** If current code breaks the property, report the
  counterexample in the code's terms. Do not weaken the property or model
  until it passes; do not change product code unless the user asks.
- **Honest about scope.** State what is verified, under which bounds and
  assumptions, and what is left out.
- **Readable without the tool.** Property and harm in one plain sentence each;
  a counterexample as a short sequence of steps in the code's words.
- **Cheap to rerun.** One command, a pinned tool version, a run short enough to
  use on every relevant change.
- **Kept in step.** Record which files and functions each check covers and the
  commit at which you last confirmed the model matches them.
