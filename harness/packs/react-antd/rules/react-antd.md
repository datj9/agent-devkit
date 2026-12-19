---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
  - "test/**/*.test.ts"
---

# React + Ant Design pack

Optional stack pack (`./install.sh typescript --pack react-antd`). For React apps
that wrap Ant Design behind an internal `@ui/*` component layer, support
right-to-left locales, and override components per country.

## Imports
- NEVER import from `antd` directly - use the `@ui/*` wrappers only.
- RTL-safe spacing: `ms-X`/`me-X` instead of `ml-X`/`mr-X`, `ps-X`/`pe-X` instead of `pl-X`/`pr-X`.

## Country-specific component pattern
- `index.tsx` - entry point
- `index.base.tsx` - shared base
- `index.<country>.tsx` - per-country override (e.g. `index.sa.tsx`); a country-only
  branch inlined with a conditional belongs in the override file instead.

## Tests
- Location: `test/<mirror of apps|packages path>/<name>.test.tsx`. Jest `testMatch`
  only picks up `test/**`, so a co-located test never runs. Mocks live in
  `test/__mocks__/`, the custom `render` in `test/render.tsx`.
- Default stack is Jest + React Testing Library. Storybook / Chromatic only where
  the project already uses them.

## Codegen
- After a GraphQL schema change, run the frontend codegen (`npm run codegen`) and
  commit the regenerated types.
