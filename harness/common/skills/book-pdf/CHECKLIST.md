# QA checklist

Check the rendered PNGs from `scripts/preview_pages.sh`, not the source.

- [ ] Cover: the title wraps nicely (no single word alone on the last line) and nothing is clipped.
- [ ] Contents: page numbers are filled in and match the pages.
- [ ] Every chapter starts on a new page; the running head shows the chapter name; the page number is at the bottom.
- [ ] Body text is the same size everywhere and lines are about 60–75 characters long.
- [ ] No heading sits alone at a page bottom; no one-line orphan sits at a page top.
- [ ] Tables fit the width (nothing runs off the page edge); number columns line up.
- [ ] Code blocks wrap and aren't cut off on the right.
- [ ] Footnotes appear on the same page as their reference.
- [ ] Special characters and diacritics render (no □ boxes) — confirm with `pdffonts out.pdf`.
- [ ] Only one accent colour is used.

## Known pitfalls

- WeasyPrint rejects a `font:` shorthand with weight `650` and drops the whole
  declaration. Use 400 / 500 / 600 / 700 inside `font:`.
- Never add `margin-top` to `@page { @footnote {} }`: WeasyPrint then pushes
  footnotes to the next page. Use `padding-top`.
- `display: flex` and `grid` work only partly in WeasyPrint (`margin-top: auto`
  is ignored, for one). Keep layouts in normal block flow; the cover pins its
  meta block with `position: absolute` instead.
- A footnote referenced twice is printed twice. Reference each note once.
- Very wide tables: give that one table a smaller font with a class, or turn it into
  a list. Don't shrink the whole document.
- Remote images and fonts need network access at build time. Prefer local files.
