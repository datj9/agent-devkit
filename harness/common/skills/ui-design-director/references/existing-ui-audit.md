# Existing UI Audit

Use this before redesigning, polishing, or adding visually significant UI to an existing web-app screen.

## Context To Inspect

- `package.json`: framework, styling stack, icon library, motion library. If the app wraps a UI library behind its own components, confirm which wrappers exist before adding components.
- App structure: routes/pages, shared layout, shared components, design tokens, CSS globals.
- Per-country or per-locale overrides (e.g. `index.tsx` entry, `index.base.tsx` base, `index.<country>.tsx` override): read all of them before editing a component that has them.
- Existing design docs, Storybook, screenshots, or README notes.
- Live UI when available: start the dev server if appropriate, inspect desktop and mobile, LTR and RTL, and capture screenshots when visual verification matters.

## Audit Checklist

Evaluate the current UI before making design calls:

- Information hierarchy: what should the eye read first, second, third?
- Layout rhythm: spacing consistency, alignment, density, repeated grids, awkward empty zones.
- Color system: base neutrals, accents, contrast, semantic states, palette drift.
- Typography: font choice, scale jumps, line length, weight contrast, button/input text fit.
- Component quality: cards, nav, forms, tables, empty states, loading states, errors.
- Responsiveness: mobile collapse, overflow, touch target size, fixed-height issues.
- **RTL correctness**: does the layout mirror cleanly for right-to-left variants? Check for hard-coded `ml-`/`mr-`/`pl-`/`pr-` and directional icons that should flip.
- Motion/effects: whether animation clarifies state or just decorates.
- Accessibility basics: contrast, focus states, labels, keyboard reachability.
- AI-slop signals: identical card grids, gradient text, decorative glass everywhere, generic copy, excessive glows, stock-feeling imagery.

## Redesign Strategy

1. Keep recognizable product structure unless the user asked for a concept-level redesign.
2. Change the few design levers that create the largest lift: spacing rhythm, typography scale, palette, component surfaces, and state feedback.
3. For product UI, avoid turning dense workflows into marketing sections. Make the interface quieter, more scannable, and more repeatable.
4. For brand/landing pages, make the first viewport visually specific to the product, audience, or object. Avoid generic gradients and abstract decoration as the main signal.
5. Keep shared structure in the base file; push only country-divergent visuals into the override. Do not fork the whole component when one section differs.
6. Document the chosen direction before broad edits so future changes stay consistent.
