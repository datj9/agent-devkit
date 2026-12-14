---
name: ui-design-director
description: Guided frontend design and implementation with frontend guardrails (@ui/* wrappers, RTL-safe CSS, country-specific components). Use when the user says "design this", "redesign", "polish the UI", "make it look better", "add a UI element", "choose a visual style", or "build a modern screen".
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: engineering
  status: promoted
  source: agent-devkit
---

# UI Design Director

Single entry point for frontend visual work. Combines design-direction judgment with implementation guardrails so the engineer does not have to choose between narrower design skills.

## Out of scope

This skill is design + implementation craft, not feature orchestration:

- Backend-only tasks — not this skill.
- Full feature pipeline (plan → code → test → review → security) — use `/feature`.
- Throwaway UI exploration to answer a design question — use `/prototype` (jupiter UI branch).
- Reviewing finished UI code — use `/review`.

## Operating Mode

Treat the request as one of four modes:

| Mode | Use when | Main action |
|---|---|---|
| Shape | The user wants direction, options, or a plan before code | Ask only the missing high-impact questions, then produce a design brief |
| Build | The user wants a new page, section, component, or interaction | Define the design brief, implement, then verify rendered behavior |
| Redesign | There is an existing UI to improve | Inspect the current UI first, then change the smallest coherent slice |
| Polish | The UI mostly exists but needs craft | Tighten hierarchy, spacing, color, motion, states, accessibility, RTL, and responsiveness |

## Workflow

1. Determine whether this is a brand surface (landing, campaign, marketing) or product surface (app screen, dashboard, workflow, form). Brand surfaces can be more expressive; product surfaces stay efficient and scan-friendly. Most jupiter work is product surface.
2. Look for existing context before inventing a style: design tokens, `@ui/*` wrappers, route files, country-specific overrides (`index.base.tsx` / `index.sa.tsx`), screenshots, and the live app when available.
3. If visual direction is missing and the choice would materially change the outcome, read [style-intake.md](references/style-intake.md) and ask a short plain-language intake. If the task is small or the user gave enough direction, infer sensible defaults and state them briefly.
4. For existing UI, read [existing-ui-audit.md](references/existing-ui-audit.md) before editing. Preserve what already works; remove only what conflicts with the design brief or usability.
5. Convert the user's answers and the current UI into a compact design brief: audience, scene, register, palette strategy, typography, layout rhythm, material/effects, motion level, density, RTL behavior, and constraints.
6. Implement with the rules in [design-system-rules.md](references/design-system-rules.md) and [implementation-guardrails.md](references/implementation-guardrails.md). Use jupiter's existing framework, `@ui/*` components, icon set, and styling conventions — never import from `antd` directly.
7. Verify in the real app when possible. Check desktop and mobile, LTR and RTL, text overflow, interaction states, accessibility basics, motion performance, and whether any transparent/glass surface still has readable contrast.

## Question Policy

Ask questions to unlock better design decisions, not to transfer design vocabulary burden to the user.

- Ask at most 1-3 grouped questions before code for full-page build/redesign work when style, audience, or effect intensity is unknown.
- Use concrete choices: "soft and playful", "clean and premium", "bold and editorial", "practical app-like"; avoid jargon (brutalism, skeuomorphism, neumorphism) unless the user uses it first.
- Include a "let the agent choose" path when the user has no preference.
- After the user answers, make the design call yourself. Do not keep asking for micro-decisions.
- For narrow changes, infer the likely style from the current UI and proceed.

## Implementation constraints (non-negotiable)

These come from `coding-style.md` (typescript) and override generic design advice:

- **Never import from `antd` directly** — use `@ui/*` wrappers only.
- **RTL-safe CSS** — use `ms-X`/`me-X` not `ml-X`/`mr-X`; `ps-X`/`pe-X` not `pl-X`/`pr-X`. jupiter ships Saudi Arabia (RTL).
- **Country-specific component pattern** — `index.tsx` (entry), `index.base.tsx` (shared base), `index.sa.tsx` (Saudi override). Put country-divergent UI in the override, shared structure in the base.
- **No `any`** — type props and handlers explicitly (see `type-safety.md`).
- After GraphQL schema changes touching the UI: run `npm run codegen` in jupiter.

## Final Response

Report what changed, the visual direction chosen, and what was verified (including RTL and mobile). If the user asked for design exploration only, provide the design brief and the recommended next implementation step.
