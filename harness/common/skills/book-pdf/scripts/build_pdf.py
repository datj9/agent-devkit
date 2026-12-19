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
import argparse, html, re, sys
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
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.strip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = re.sub(r"\s+#.*$", "", v).strip().strip('"\'')
        text = text[m.end():]
    return meta, text


def convert_callouts(md_text, md_to_html):
    """::: type Title  ...  :::  →  <div class="callout type">…</div>"""
    pat = re.compile(r"^:::\s*(\w+)?[ \t]*(.*?)\n(.*?)^:::[ \t]*$", re.S | re.M)

    def repl(m):
        kind = (m.group(1) or "callout").lower()
        title = m.group(2).strip() or (kind.capitalize() if kind != "callout" else "")
        body = md_to_html(m.group(3))
        t = f'<span class="callout-title">{html.escape(title)}</span>' if title else ""
        return f'\n<div class="callout {kind}">{t}{body}</div>\n'

    return pat.sub(repl, md_text)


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
        inner = re.sub(r"^<p>(.*)</p>$", r"\1", inner, flags=re.S).strip()
        notes[li.get("id")] = inner
    for sup in soup.find_all("sup"):
        a = sup.find("a", class_="footnote-ref")
        if a and a.get("href", "").lstrip("#") in notes:
            new = soup.new_tag("span", attrs={"class": "footnote"})
            new.append(type(soup)(notes[a["href"].lstrip("#")], "html.parser"))
            sup.replace_with(new)
    box.decompose()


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
    size_css = f"<style>@page {{ size: {size}; }}</style>" if size else ""
    body_cls = ' class="indent"' if indent else ""
    title = e(meta.get("title", "Document"))
    return (f'<!DOCTYPE html><html lang="{e(meta.get("lang", "en"))}"><head><meta charset="utf-8">'
            f'<title>{title}</title><meta name="author" content="{e(meta.get("author", ""))}">'
            f'{links}{size_css}</head><body{body_cls}>{"".join(parts)}</body></html>')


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
            css = "".join(f'<link rel="stylesheet" href="{Path(p).resolve().as_uri()}">'
                          for p in [DEFAULT_CSS, *a.css])
            doc = re.sub(r"(<head[^>]*>)", r"\1" + css, text, count=1, flags=re.I)
        else:
            doc = build_html(body, meta, [DEFAULT_CSS, *a.css], not a.no_toc,
                             not a.no_cover, a.number, a.indent, a.size)
    else:
        meta, body = parse_front_matter(text)
        body = convert_callouts(body, md_to_html_fragment)
        doc = build_html(md_to_html_fragment(body), meta, [DEFAULT_CSS, *a.css],
                         not a.no_toc, not a.no_cover, a.number, a.indent, a.size)

    if a.html_out:
        Path(a.html_out).write_text(doc, encoding="utf-8")

    weasyprint = need("weasyprint")
    weasyprint.HTML(string=doc, base_url=str(src.resolve().parent)).write_pdf(str(out))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
