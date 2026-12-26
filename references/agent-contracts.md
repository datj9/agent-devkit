# Agent Contracts

## Completion Markers

Each agent MUST print exactly one of these markers when finished:

| Agent | Success marker | Artifact | Workflow Phase |
|-------|---------------|----------|----------------|
| Planner | `## PLAN COMPLETE` | `.devkit/plan.md` | Phase 1: Design |
| Coder | `## CODE COMPLETE` | Git commits on current branch | Phase 2: Implementation |
| Tester | `## TESTS COMPLETE` | Test files in project | Phase 3: Verification |
| Reviewer | `## REVIEW COMPLETE` | `.devkit/review.md` | Phase 4: Quality Gate |
| Security | `## AUDIT COMPLETE` | `.devkit/security-audit.md` | Phase 4: Security Gate |

> **Strict Enforcement:** Agents must never advance to the next Workflow Phase until the previous phase's artifact is generated and approved.

> The `/bugfix` workflow uses the `/diagnose` skill (not an agent) to produce `.devkit/diagnose.md` with the `## DIAGNOSE COMPLETE` marker before dispatching Coder. See `skills/diagnose/SKILL.md` and `skills/diagnose/REPORT-FORMAT.md` for the diagnosis contract.

## Output Formats

### Planner
Writes `.devkit/plan.md` with:
- Phased task breakdown
- Files to create/modify per task
- Acceptance criteria per task
- Dependency order

### Coder
Makes atomic git commits. Each commit:
- One logical change
- Conventional commit message
- Passes lint (Ruff or ESLint)

### Tester
Writes test files directly in the project:
- Python: `tests/` with @pytest.mark.unit or @pytest.mark.integration
- TypeScript: co-located `.test.ts` or `__tests__/`
- Covers: happy path, error case, edge case minimum

### Reviewer
Writes `.devkit/review.md` with:
- CRITICAL / HIGH / MEDIUM issues with file:line
- Convention checklist (team-specific)
- Verdict: APPROVED or NEEDS FIXES

### Security
Writes `.devkit/security-audit.md` with:
- security baseline checks (access control, data protection, audit logging, secure development)
- Package vulnerability scan (pip-audit or npm audit)
- Verdict: COMPLIANT or NON-COMPLIANT
