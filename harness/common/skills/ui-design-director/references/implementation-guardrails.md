# Implementation Guardrails

Use this when editing code or producing code for the designed UI.

## Before Importing Or Installing

- Check `package.json` before importing third-party packages.
- Use existing libraries first: framework, the project's component wrappers, icon set, animation library, CSS strategy, design tokens.
- **Never bypass the project's component layer.** If a wrapper is missing for a needed library component, create the wrapper, don't import the library directly.
- If a needed package is missing, state the install command and why it is needed before using it.
- Match Tailwind version and local conventions. Do not introduce Tailwind v4-only syntax in a v3 project.

## React (web-app)

- Use local state for local UI. Reach for global state only when shared state meaningfully reduces prop drilling or coordinates separated surfaces.
- Keep component boundaries aligned with user-facing pieces: page shell, nav, hero, form, data view, toolbar, card/list item, modal/drawer.
- Per-country component pattern (when the app has one): an entry file, a shared base, and per-country overrides. Shared visuals go in the base; only divergent pieces in the override.
- Type all props and handlers explicitly — no `any`, no `as any` (per the typescript `type-safety.md` rule).
- After GraphQL schema changes that feed the UI: run `npm run codegen`.

## CSS And Layout

- Prefer CSS Grid for robust page and card layouts.
- RTL-safe spacing only: `ms-X`/`me-X` instead of `ml-X`/`mr-X`, `ps-X`/`pe-X` instead of `pl-X`/`pr-X`.
- Use `min-h-[100dvh]` for viewport-height sections instead of `h-screen` to avoid mobile browser jumps.
- Avoid arbitrary z-index stacks. Use named layer patterns for nav, overlay, modal, popover, and toast.
- Keep decorative grain/noise fixed and pointer-events-none; do not attach expensive filters to scrolling containers.
- Avoid horizontal overflow on mobile. Test at narrow widths.

## Interaction States

Build the states a real user would encounter:

- loading skeletons sized like the final layout
- empty states with the next useful action
- inline error states for forms or failed data
- disabled and focus states
- active/tactile feedback for controls
- reduced-motion behavior for heavy effects

## Motion And Effects

- Prefer CSS transitions for simple hover/focus and route-independent effects.
- Use a JS animation library only when the effect justifies the dependency and the project already supports it or the user approves adding it.
- Do not mix multiple heavy animation systems in the same component tree.
- Clean up timers, observers, event listeners, and animation contexts in effects.
- For mouse-following or magnetic interactions, use motion values or refs instead of React state loops.

## Verification

Before calling the work complete, verify what changed:

- run ESLint (`--max-warnings 0`), typecheck, and tests when practical
- open the local app when visual output matters
- inspect desktop and mobile viewport
- inspect RTL rendering for screens with a right-to-left variant
- check glass/transparent surfaces over real backgrounds
- check text overflow, focus states, hover/active states, and obvious accessibility regressions

If verification cannot run, say exactly what was not verified and why.
