# Design System Rules

Use these rules when choosing colors, typography, layout, effects, and motion.

## Design Direction

Start with a physical scene: who is using this, on what device, in what mood, and what they need to do. Let that scene drive light/dark mode, density, motion, and color. Avoid choosing a palette only because the category suggests it.

For audiences born around 1990-2005, do not assume "young" means loud. Prefer clarity with a memorable detail: softer color, sharper typography, tactile motion, better imagery, or a distinctive layout rhythm.

## Color

- Prefer OKLCH or carefully tuned design tokens when the stack supports them.
- Tint neutrals slightly instead of using pure black or pure white.
- For pastel work, use pastel as a system, not a wash over everything: choose a base, 1-2 accent roles, and semantic state colors.
- Keep text and controls high-contrast even on soft backgrounds.
- Avoid default AI purple-blue gradients and neon glow as the main style. Use purple/lilac only when it is a deliberate palette role, not the whole identity.
- If the product needs multiple pastels, assign each color a role such as primary action, highlight, status, category, or media accent.

## Typography

- Use the repo's existing font system when it is intentional. If choosing new fonts, prefer characterful sans families for modern web UI and reserve serif display type for editorial/brand surfaces.
- Cap long body text around 65-75 characters.
- Create hierarchy through scale, weight, and spacing, not oversized headings alone.
- Check labels and button text at mobile widths; text should fit without awkward clipping.
- Check right-to-left script rendering (e.g. Arabic) on RTL surfaces — line height and font fallbacks behave differently from Latin scripts.

## Layout

- Use cards only when grouping or elevation helps comprehension. Avoid nested cards and endless equal-card grids.
- Favor asymmetric or editorial structure on brand pages, then collapse cleanly to one column on mobile.
- Favor dense but organized information on product surfaces: tables, lists, toolbars, tabs, segmented controls, and inline state over decorative panels.
- Define stable dimensions for boards, grids, controls, counters, and tiles so hover states or dynamic text do not shift layout.
- Use logical CSS properties so the layout mirrors for RTL (`start`/`end` alignment) — exact spacing utility rules in [implementation-guardrails.md](implementation-guardrails.md).

## Glass And Transparency

Use glass to communicate layering, not as default decoration. Good candidates: sticky navigation, floating toolbars, overlays, media captions, inspectors, or context panels.

When using glass:

- Pair translucent background with blur, a subtle border, and a small inner highlight or shadow to create physical edge definition.
- Provide enough contrast for all text and controls over changing backgrounds.
- Prefer one or two glass layers; too many blurred surfaces become noisy and slow.
- Provide a non-glass fallback when backdrop blur is unsupported or hurts readability.

## Motion

- Animate transform and opacity for performance; avoid layout-property animation.
- Use motion to clarify state changes: entrance, focus, reordering, success, failure, expansion, or route transition.
- Respect reduced-motion preferences.
- Keep perpetual animation rare. If used, isolate it in small components and keep it lightweight.
- Product UI motion should feel quick and tactile. Brand motion can be more cinematic when it serves the story.

## Copy And Content

- Use concrete verbs and product-specific labels — glossary terms (`customer`, `loan`, `bank`) where they apply.
- Avoid generic marketing filler such as "elevate", "seamless", "next-gen", "unlock potential", and similar phrases unless the brand voice truly requires them.
- Prefer icons from the existing icon library over emojis in production UI.
