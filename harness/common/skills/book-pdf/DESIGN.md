# Design rules

`assets/book.css` already applies every rule below. Follow them in anything you add.

- **Two typefaces only.** A serif for reading (body), a sans for structure
  (headings, tables, labels, captions). Monospace only for code.
- **Comfortable reading size.** Body 10–11.5 pt with 1.45–1.6 leading. Never shrink
  body text below 10 pt to fit more on a page. Cut words instead.
- **Line length of about 60–75 characters.** Wide margins (A4: at least 22 mm at the
  sides) give this. No multi-column prose.
- **Small type scale:** about 22 / 13.5 / 11 / 10.5 pt. Show hierarchy with size,
  weight and space, never with colour, underlines or all-caps paragraphs.
- **One accent colour**, only where it helps navigation: chapter labels, links,
  callout rules, cover band. Body text is near-black (`#1f2328`), never pure black.
- **Space shows structure.** More space above a heading than below it, so the
  heading belongs to the text that follows.
- **Justified text needs hyphenation.** Set `lang` correctly. If the language
  hyphenates badly, switch to `p { text-align: left }`.
- **Tables:** sans, tabular figures, one strong rule under the header, hairlines
  between rows, no vertical lines, no zebra stripes, numbers right-aligned.
- **Nothing decorative:** no drop shadows, gradients, emoji in headings, icons in
  body text, rounded "card" layouts or centred body text.
- **Print hygiene:** no widows or orphans (3 lines), no heading stranded at a page
  bottom, table rows and callouts never split, table headers repeat on each page.

## Customising

Change only the variables at the top of `assets/book.css`, or pass an extra
stylesheet with `--css brand.css`:

| Variable | What it controls |
|---|---|
| `--accent` | The one brand colour. Keep contrast ≥ 4.5:1 on white. |
| `--serif` / `--sans` / `--mono` | Font stacks. |
| `--body-size` / `--leading` | Body text size and line height. |
| `@page { size; margin }` | Paper size and margins (or use `--size`). |

## Fonts

The stacks fall back cleanly: Source Serif → Crimson Text → Lora → Noto Serif →
DejaVu Serif. For the best result install one serif family with real italics and
bold, such as `Source Serif 4`, `Crimson Pro` or `Literata`.

For Vietnamese, CJK or other non-Latin text, check that the chosen font covers the
script: `pdffonts out.pdf` lists the fonts actually embedded. Noto Serif / Noto Sans
are the safest choice.
