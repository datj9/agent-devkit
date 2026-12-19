# Style Intake

Use this when the task is visual enough that guessing style would change the final result and the user has not defined the design direction. Keep the intake short and plain-language.

## When To Ask

Ask before implementation when two or more of these are unknown:

- target audience or use context
- color direction
- energy level
- desired amount of glass/transparency or motion
- existing references to preserve or avoid

Do not ask for small UI fixes, bug fixes, or simple component additions unless the current UI gives no style signal.

## Intake Template

Ask in the user's language. Group choices so a non-designer can answer quickly:

1. **Audience and feeling:** should it feel more like `fresh and playful`, `clean and premium`, `bold and editorial`, or `practical app-like`?
2. **Color comfort:** do you prefer `soft pastel with warm accents`, `cool pastel with mint/sky tones`, `mostly neutral with one accent`, or `let me choose based on the product`?
3. **Effects level:** should glass/motion be `subtle and functional`, `visible but still clean`, or `expressive and memorable`?

Optional fourth question only when necessary: ask for one site/app they like and one they dislike.

## Default If The User Does Not Know

Choose a balanced modern direction:

- Light or soft neutral base with tinted neutrals, not pure white.
- Accents in 2-3 deliberate roles, with enough contrast for text and controls.
- Glass only for layered surfaces such as nav, command bars, overlays, floating controls, or media captions.
- Motion that feels responsive, mostly transform/opacity, with no attention-grabbing loops unless the surface is promotional.

For web-app specifically, default to **practical app-like** unless the surface is a marketing/landing page — most web-app screens are product workflows where scan-friendliness beats expressiveness.

## Convert Answers Into A Brief

After the intake, write a compact internal brief:

```text
Register:
Audience:
Scene:
Mood:
Palette strategy:
Typography:
Layout:
Material/effects:
Motion:
Density:
RTL behavior:
Country variants (base vs sa):
Must preserve:
Must avoid:
```

Use this brief to make implementation decisions without asking for every detail.
