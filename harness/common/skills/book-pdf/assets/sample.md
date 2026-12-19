---
title: The Quiet Craft of Readable Documents
subtitle: A short field guide to typography, structure and restraint in long-form PDFs
author: Example Author
date: December 2026
kicker: Field Guide
---

# Why readability wins

<p class="lead">A document is a conversation with a reader who cannot interrupt you. Every typographic choice either helps that reader or gets in their way.</p>

Most documents fail not because their content is weak but because the reader gets tired. Long lines force the eye to hunt for the next row. Cramped leading makes paragraphs feel like walls. Five colours and three typefaces compete for attention that should go to the argument.

Good book typography solves these problems with a few quiet rules. Keep lines to roughly sixty-five characters. Give text room to breathe with generous margins. Use one typeface for reading and one for structure, and let the hierarchy come from size and weight rather than decoration.[^1]

::: tip The one-accent rule
Pick a single accent colour and use it only for things that guide navigation: chapter labels, link text, the rule beside a callout. Everything else stays in ink.
:::

## Measure, leading and margins

The *measure* is the length of a line. The *leading* is the space between lines. They work together: a longer measure needs more leading so the eye can find its way back to the left edge.

- Body text at 10–11 pt with 1.45–1.55 leading
- Margins of at least 20 mm on A4
- Justified text only when hyphenation is on

## A small comparison

| Setting        | Too tight | Comfortable | Too loose |
|----------------|----------:|------------:|----------:|
| Body size (pt) |         9 |        10.5 |        13 |
| Leading        |      1.15 |        1.50 |      2.00 |
| Characters/line|        95 |          66 |        40 |

# Structure the reader can trust

Readers trust documents that behave predictably. Headings should mean the same thing everywhere. Numbers should line up. A note should look like a note on page three and on page thirty.

> Typography exists to honour content. — a common paraphrase of Robert Bringhurst

::: warning Avoid
Centred body text, all-caps paragraphs, drop shadows, gradient headings and more than two font families.
:::

## Code and data

Technical material should be set in a monospace face, slightly smaller than the body, on a faint tint:

```python
def measure(chars_per_line: int) -> str:
    return "comfortable" if 55 <= chars_per_line <= 75 else "tiring"
```

::: note
Tables repeat their header row when they break across pages, and rows never split in half.
:::

---

That is the whole craft: fewer choices, made carefully, applied consistently.

[^1]: Bringhurst's *The Elements of Typographic Style* remains the standard reference.
