---
name: grill-me
description: Interrogates the user's plan, design, or PRD draft in rounds — each round asks the whole open frontier of questions at once, with a recommended answer per question — until ambiguity collapses and the design tree is fully resolved. Surfaces glossary drift, missing acceptance criteria, hidden trade-offs, unclear ownership, and unhandled edge cases before any code is written. Output is a consolidated plan at .devkit/grill-result.md that /feature and /bugfix can consume. Use when user says "grill me", "challenge this plan", "stress-test my design", "what am I missing", "poke holes", or shares a feature description that feels under-specified.
metadata:
  version: 1.1.1
  author: agent-devkit
  bucket: productivity
  status: promoted
  source: agent-devkit
---

# Grill Me

Interview the user relentlessly about the plan in front of you until you reach shared understanding. Walk down each branch of the design tree, resolving dependencies between decisions one at a time.

## Method

Call the Skill tool with "grilling" to run the interview mechanics: rounds,
frontier, one recommended answer per question, a dispatched sub-agent for any
fact you could look up instead of asking. When the conversation is happening
inside a repo, also call the Skill tool with "domain-modeling" so resolved
domain terms land in `CONTEXT.md` (and an ADR when a decision is hard to
reverse) as you go, not just in this session's output file. Outside a repo,
skip the domain-modeling call.

Use the axes below to steer what `grilling` asks about — they are the team's
own wedges on top of the generic design-tree method.

## What to grill

Walk these axes in order — each one is a wedge that flushes out a different class of ambiguity:

1. **Glossary drift.** Does the user use any term in a way that conflicts with glossary.md? ("You said 'staging' — the configured environments are dev / preprod / production. Which one?", "You said 'auth' — authentication or authorization? They differ in this conversation.")
2. **Scope of the slice.** Where does the work end? One PR, or three? Which codebase(s) — node-api, web-app, django-api, agent-service, mcp-server, ai-service? Touching cross-codebase contracts (REST / MCP / GraphQL)?
3. **User stories & acceptance criteria.** For each user-visible behaviour, what is the testable acceptance criterion? Push until each AC could be turned into a Jest / pytest / Testmo case without further interpretation.
4. **Edge cases & failure modes.** What happens when input is missing, malformed, or the downstream service is down? Which failures retry, which surface to the user, which page on-call?
5. **Auth & PII.** Who can call this? What PII flows through it? Which security category covers it (access control, data protection, audit logging, secure development)? Will `/audit` need to run before merge?
6. **Backwards compatibility.** Does this change a public API contract (REST serializer, GraphQL schema, MCP tool signature, Pydantic model at a trust boundary)? If yes, what is the migration story for existing callers?
7. **Country variants (web-app only).** If touching `index.tsx` / `index.base.tsx` / `index.sa.tsx`, does this need a Saudi Arabia override? RTL-safe CSS (`ms-X` / `me-X` not `ml-X` / `mr-X`)?
8. **Rollout & feature flag.** Does this ship behind a flag? Who flips it? What is the rollback path if the first environment it reaches looks bad?
9. **Done definition.** What artifact proves it shipped? Merged PR, deployed to the first non-production environment, signed-off by QA, demoed to product?

Skip an axis only if the answer is genuinely obvious from the conversation, and **state which axes you skipped and why** — so the user can call you out if you were wrong.

## When to stop

You are done when the user could hand the resulting plan to a different engineer and that engineer would not need to ask follow-up questions. Test this silently: summarise the plan as if you were that other engineer. If you have a question, you are not done.

## Output

When done, write `.devkit/grill-result.md` with: scope, user stories, ACs, edge cases, auth & PII, rollout, done definition. `/feature` and `/bugfix` can consume this file as their planning input — pass it explicitly when invoking them.

Print `## GRILL COMPLETE` with the path to the artifact.

## Out of scope

- Implementing the plan. Once the user wants code, hand off to `/feature` (new work) or `/bugfix` (regression).
- Filing tickets. Once the plan is sliced, hand off to `/to-issues` for the ticket breakdown.
