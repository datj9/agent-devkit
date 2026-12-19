#!/usr/bin/env python3
"""
build_pdf.py — turn Markdown (or HTML) into a book-quality PDF.

Usage:
    python build_pdf.py input.md -o output.pdf [--css extra.css] [--no-toc]
        [--no-cover] [--number] [--indent] [--size A4|Letter|A5|"6in 9in"]
        [--html-out debug.html]

Markdown front matter (optional, between --- lines at the top):
    ---
    title: The Field Guide
    subtitle: Everything you need, nothing you don't
    author: Jane Doe
    date: December 2026
    kicker: Handbook          # small label above the title
    ---

Extra Markdown syntax:
    ::: note Optional title       (note | tip | warning | danger | callout)
    Body text, **markdown** allowed.
    :::

    Footnotes[^1] become real page-bottom footnotes.
    [^1]: Like this.

Requires: pip install weasyprint markdown beautifulsoup4
"""
import argparse
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_CSS = HERE.parent / "assets" / "book.css"


def need(mod, pipname=None):
    try:
        return __import__(mod)
    except ImportError:
        sys.exit(f"Missing dependency: pip install {pipname or mod}")


def parse_front_matter(text):
    meta = {}
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.strip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = re.sub(r"\s+#.*$", "", v).strip().strip('"\'')
        text = text[m.end():]
    return meta, text


FENCE = re.compile(r"^(`{3,}|~{3,})[^\n]*\n.*?^\1[ \t]*$", re.DOTALL | re.MULTILINE)
CALLOUT = re.compile(r"^:::\s*(\w+)?[ \t]*(.*?)\n(.*?)^:::[ \t]*$", re.DOTALL | re.MULTILINE)


def convert_callouts(md_text):
    """::: type Title  ...  :::  ->  <div class="callout type" markdown="1">.

    Fenced code blocks are masked first so callout syntax shown as code stays
    code. The body is left as Markdown and rendered in the same pass as the
    rest of the document (md_in_html), so footnotes and fences inside a
    callout work.
    """
    fences = []

    def mask(m):
        fences.append(m.group(0))
        return f"\x00FENCE{len(fences) - 1}\x00"

    def repl(m):
        kind = (m.group(1) or "callout").lower()
        title = m.group(2).strip() or (kind.capitalize() if kind != "callout" else "")
        t = f'<p class="callout-title">{html.escape(title)}</p>\n\n' if title else ""
        return f'\n<div class="callout {kind}" markdown="1">\n{t}{m.group(3)}\n</div>\n'

    masked = FENCE.sub(mask, md_text)
    converted = CALLOUT.sub(repl, masked)
    return re.sub(r"\x00FENCE(\d+)\x00", lambda m: fences[int(m.group(1))], converted)


def md_to_html_fragment(text):
    markdown = need("markdown")
    return markdown.markdown(
        text,
        extensions=["extra", "sane_lists", "smarty", "toc", "footnotes"],
        extension_configs={"toc": {"permalink": False}},
    )


def to_real_footnotes(soup):
    """Move python-markdown endnotes into WeasyPrint float:footnote spans."""
    box = soup.find("div", class_="footnote")
    if not box:
        return
    notes = {}
    for li in box.find_all("li"):
        for a in li.find_all("a", class_="footnote-backref"):
            a.decompose()
        inner = "".join(str(c) for c in li.children).strip()
        inner = re.sub(r"^<p>(.*)</p>$", r"\1", inner, flags=re.DOTALL).strip()
        notes[li.get("id")] = inner
    for sup in soup.find_all("sup"):
        a = sup.find("a", class_="footnote-ref")
        if a and a.get("href", "").lstrip("#") in notes:
            new = soup.new_tag("span", attrs={"class": "footnote"})
            new.append(type(soup)(notes[a["href"].lstrip("#")], "html.parser"))
            sup.replace_with(new)
    box.decompose()


PAGE_SIZES = {
    "a3": ("297mm", "420mm"), "a4": ("210mm", "297mm"), "a5": ("148mm", "210mm"),
    "b5": ("176mm", "250mm"), "letter": ("8.5in", "11in"), "legal": ("8.5in", "14in"),
}


def page_height(size):
    """Height of a CSS @page size value, e.g. "A5", "6in 9in", "A4 landscape"."""
    toks = size.lower().split()
    landscape = "landscape" in toks
    toks = [t for t in toks if t not in ("portrait", "landscape")]
    if len(toks) == 1 and toks[0] in PAGE_SIZES:
        w, h = PAGE_SIZES[toks[0]]
    elif len(toks) == 2:
        w, h = toks
    elif len(toks) == 1:
        w = h = toks[0]
    else:
        return None
    return w if landscape else h


def slug(s, used):
    base = re.sub(r"[^\w\- ]", "", s).strip().lower().replace(" ", "-") or "section"
    out, i = base, 2
    while out in used:
        out, i = f"{base}-{i}", i + 1
    used.add(out)
    return out


def build_html(body_html, meta, css_paths, toc=True, cover=True, number=False,
               indent=False, size=None):
    bs4 = need("bs4", "beautifulsoup4")
    soup = bs4.BeautifulSoup(body_html, "html.parser")
    to_real_footnotes(soup)

    used, entries, ch = set(), [], 0
    for h in soup.find_all(["h1", "h2"]):
        if not h.get("id"):
            h["id"] = slug(h.get_text(), used)
        used.add(h["id"])
        entries.append((h.name, h["id"], h.get_text(" ", strip=True)))
        if h.name == "h1":
            h["data-title"] = h.get_text(" ", strip=True)
            ch += 1
            if number:
                lab = soup.new_tag("span", attrs={"class": "chapter-label"})
                lab.string = f"Chapter {ch}"
                h.insert(0, lab)

    e = html.escape
    parts = []
    if cover and meta.get("title"):
        m = []
        if meta.get("author"): m.append(f"<strong>{e(meta['author'])}</strong>")
        if meta.get("date"):   m.append(e(meta["date"]))
        parts.append(
            '<section class="cover">'
            + (f'<div class="kicker">{e(meta["kicker"])}</div>' if meta.get("kicker") else "")
            + f'<h1 class="title">{e(meta["title"])}</h1>'
            + (f'<div class="subtitle">{e(meta["subtitle"])}</div>' if meta.get("subtitle") else "")
            + (f'<div class="meta">{"<br>".join(m)}</div>' if m else "")
            + "</section>")
    if toc and len([x for x in entries if x[0] == "h1"]) >= 2:
        items = "".join(
            f'<li class="{"l1" if lvl == "h1" else "l2"}"><a href="#{i}">{e(t)}</a></li>'
            for lvl, i, t in entries)
        parts.append(f'<nav class="toc"><h2>Contents</h2><ol>{items}</ol></nav>')
    parts.append(f'<main>{soup}</main>')

    links = "".join(f'<link rel="stylesheet" href="{Path(p).resolve().as_uri()}">' for p in css_paths)
    size_css = ""
    if size:
        height = page_height(size)
        cover_css = f" .cover {{ height: {height}; }}" if height else ""
        size_css = f"<style>@page {{ size: {size}; }}{cover_css}</style>"
    body_cls = ' class="indent"' if indent else ""
    title = e(meta.get("title", "Document"))
    return (f'<!DOCTYPE html><html lang="{e(meta.get("lang", "en"))}"><head><meta charset="utf-8">'
            f'<title>{title}</title><meta name="author" content="{e(meta.get("author", ""))}">'
            f'{links}{size_css}</head><body{body_cls}>{"".join(parts)}</body></html>')


def markdown_to_document(body_md, meta, css_paths, **build_kwargs):
    """Markdown body (front matter already stripped) -> full HTML document."""
    body_html = md_to_html_fragment(convert_callouts(body_md))
    return build_html(body_html, meta, css_paths, **build_kwargs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    ap.add_argument("--css", action="append", default=[], help="extra stylesheet(s), applied after book.css")
    ap.add_argument("--no-toc", action="store_true")
    ap.add_argument("--no-cover", action="store_true")
    ap.add_argument("--number", action="store_true", help="add 'Chapter N' labels to H1s")
    ap.add_argument("--indent", action="store_true", help="book-style indented paragraphs")
    ap.add_argument("--size", help='page size, e.g. A4, Letter, A5, "6in 9in"')
    ap.add_argument("--html-out", help="also write the intermediate HTML (for debugging)")
    a = ap.parse_args()

    src = Path(a.input)
    text = src.read_text(encoding="utf-8")
    out = Path(a.output or src.with_suffix(".pdf"))

    if src.suffix.lower() in (".html", ".htm"):
        meta, body = {}, text
        # Full HTML documents are rendered as-is with book.css injected first.
        if "<html" in text.lower():
            ignored = [f for f, on in (("--size", a.size), ("--number", a.number),
                       ("--indent", a.indent)) if on]
            if ignored:
                print(f"Note: {', '.join(ignored)} ignored for a full HTML document; "
                      "set them in its own CSS.", file=sys.stderr)
            css = "".join(f'<link rel="stylesheet" href="{Path(p).resolve().as_uri()}">'
                          for p in [DEFAULT_CSS, *a.css])
            doc = re.sub(r"(<head[^>]*>)", r"\1" + css, text, count=1, flags=re.IGNORECASE)
        else:
            doc = build_html(body, meta, [DEFAULT_CSS, *a.css], not a.no_toc,
                             not a.no_cover, a.number, a.indent, a.size)
    else:
        meta, body = parse_front_matter(text)
        doc = markdown_to_document(body, meta, [DEFAULT_CSS, *a.css], toc=not a.no_toc,
                                   cover=not a.no_cover, number=a.number,
                                   indent=a.indent, size=a.size)

    if a.html_out:
        Path(a.html_out).write_text(doc, encoding="utf-8")

    weasyprint = need("weasyprint")
    weasyprint.HTML(string=doc, base_url=str(src.resolve().parent)).write_pdf(str(out))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
