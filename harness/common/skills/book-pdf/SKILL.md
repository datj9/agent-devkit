---
name: book-pdf
description: Builds clean, book-quality PDFs (reports, guides, handbooks, study notes, long-form docs) from Markdown or HTML with a print stylesheet, cover, contents, running heads and real footnotes. Use when the user says "make a PDF", "export this as a PDF", "PDF that looks like a book", "nicely formatted PDF report", "turn this Markdown into a PDF", or asks for a polished, printable long-form document.
metadata:
  version: 1.0.0
  author: agent-devkit
  bucket: productivity
  status: promoted
  source: agent-devkit
---

# Book-quality PDF

Produces PDFs that read like a well-typeset book: calm, consistent, easy to read
for a long time. Method: **Markdown (or HTML) → HTML + `assets/book.css` → PDF with
WeasyPrint**. WeasyPrint supports real print CSS (running heads, page numbers,
page-bottom footnotes, a contents page with page numbers, repeated table headers),
which a browser print does not.

All paths below are relative to this skill's folder.

## Step 1 — Pick the path

1. **Code can run (preferred).**
   ```bash
   python3 -m pip install weasyprint markdown beautifulsoup4
   python3 scripts/build_pdf.py content.md -o out.pdf [--number] [--indent] [--size A4|Letter|A5|"6in 9in"]
   ```
2. **WeasyPrint won't install, headless Chrome exists.** Add `--html-out page.html`
   (the PDF step fails, which is fine), then
   `chrome --headless --print-to-pdf=out.pdf --no-pdf-header-footer page.html`.
   Tell the user running heads and page-bottom footnotes are lost on this path.
3. **No code execution.** Hand over one self-contained HTML file with
   `assets/book.css` inlined in `<style>`; the user opens it in Chrome →
   Print → Save as PDF (Margins: Default, Headers and footers: off).

## Step 2 — Write the content as Markdown

Structure is what makes the PDF look good.

- `# H1` = chapter (new page). Two or more chapters produce a contents page.
- `## H2` section, `### H3` subsection. Never skip a level; nothing deeper than H3 in body text.
- Paragraphs of 2–5 sentences; lists only for real lists.
- Front matter produces the cover:
  ```
  ---
  title: Clear, short title
  subtitle: One line on what the reader gets
  author: Name
  date: December 2026
  kicker: Report        # small label above the title (optional)
  lang: en              # vi, fr… for correct hyphenation
  ---
  ```

## Step 3 — Use the built-in components only

- Callouts: `::: note` / `::: tip` / `::: warning` / `::: danger` (optional title after the type), closed by `:::`.
- Lead paragraph under a chapter title: `<p class="lead">…</p>`.
- Footnotes: `text[^1]` … `[^1]: note` — rendered at the bottom of the same page.
- Tables: Markdown; right-align number columns with `---:`.
- Code: fenced blocks. Images: `![alt](path.png)`, relative to the `.md` file.
- Scene break: `---` between paragraphs. Page break: `<div class="page-break"></div>`.
  Keep a block together: `<div class="keep">…</div>`.

`assets/sample.md` shows every component; build it once to see the target look.
Don't invent new styles. The design rules behind the stylesheet, and how to change
fonts, accent colour and page size, are in [DESIGN.md](DESIGN.md).

## Step 4 — Build, then look

```bash
bash scripts/preview_pages.sh out.pdf 1 4   # writes and lists out-page-N.png
```

Open the PNGs and go through [CHECKLIST.md](CHECKLIST.md). Fix problems in the
content or in the CSS variables, rebuild, and look again. Never hand over a PDF
whose pages you have not looked at.

## Step 5 — Deliver

Give the PDF with one line saying what it is, plus any limitation from Step 1.

## Out of scope

- Filling, merging, splitting or editing existing PDFs — use a PDF library directly.
- Slide decks and spreadsheets — this skill is for long-form reading documents.
- PRDs in Notion — use `/prd-authoring`.
