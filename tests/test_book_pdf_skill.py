"""Unit checks for the book-pdf skill's Markdown -> HTML stage.

These run without WeasyPrint: they exercise build_pdf.py up to the HTML it
hands to the PDF engine.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("markdown")
bs4 = pytest.importorskip("bs4")

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "harness" / "common" / "skills" / "book-pdf"
SCRIPT = SKILL_DIR / "scripts" / "build_pdf.py"


def _load():
    spec = importlib.util.spec_from_file_location("book_pdf_build", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_pdf = _load()


def _render(md_text: str, **kwargs: Any) -> Any:
    meta, body = build_pdf.parse_front_matter(md_text)
    doc = build_pdf.markdown_to_document(body, meta, [], **kwargs)
    return bs4.BeautifulSoup(doc, "html.parser")


@pytest.mark.unit
def test_footnote_inside_callout_becomes_real_footnote() -> None:
    soup = _render("# One\n\n::: note\nInside[^b].\n:::\n\n[^b]: Note B.\n")
    callout = soup.find("div", class_="callout")
    assert callout is not None
    assert "[^b]" not in callout.get_text()
    note = callout.find("span", class_="footnote")
    assert note is not None and "Note B." in note.get_text()


@pytest.mark.unit
def test_callout_syntax_inside_code_fence_stays_code() -> None:
    md = "# One\n\n```markdown\n::: tip\nnot a callout\n:::\n```\n"
    soup = _render(md)
    assert soup.find("div", class_="callout") is None
    code = soup.find("pre").get_text()
    assert "::: tip" in code and "not a callout" in code


@pytest.mark.unit
def test_callout_title_and_body_render() -> None:
    soup = _render("::: warning Mind the gap\nBody **bold**.\n:::\n")
    callout = soup.find("div", class_="callout")
    assert "warning" in callout["class"]
    assert callout.find(class_="callout-title").get_text() == "Mind the gap"
    assert callout.find("strong").get_text() == "bold"
    assert not callout.has_attr("markdown")


@pytest.mark.unit
def test_fenced_code_inside_callout_still_renders() -> None:
    soup = _render("::: tip\nRun:\n\n```bash\nmake test\n```\n:::\n")
    callout = soup.find("div", class_="callout")
    assert callout.find("pre") is not None
    assert "make test" in callout.find("pre").get_text()


@pytest.mark.unit
def test_numbered_chapter_keeps_clean_running_head_title() -> None:
    soup = _render("# Alpha chapter\n\ntext\n\n# Beta\n\ntext\n", number=True)
    h1 = soup.find("main").find("h1")
    assert h1.find(class_="chapter-label").get_text() == "Chapter 1"
    assert h1["data-title"] == "Alpha chapter"
    css = (SKILL_DIR / "assets" / "book.css").read_text()
    assert "string-set: chapter attr(data-title)" in css


@pytest.mark.unit
@pytest.mark.parametrize(
    ("size", "height"),
    [
        ("A4", "297mm"),
        ("a5", "210mm"),
        ("Letter", "11in"),
        ("6in 9in", "9in"),
        ("A4 landscape", "210mm"),
    ],
)
def test_cover_height_follows_page_size(size: str, height: str) -> None:
    assert build_pdf.page_height(size) == height
    doc = build_pdf.markdown_to_document("x", {"title": "T"}, [], size=size)
    assert f".cover {{ height: {height}; }}" in doc


@pytest.mark.unit
def test_cover_does_not_rely_on_flex() -> None:
    css = (SKILL_DIR / "assets" / "book.css").read_text()
    cover_rule = css.split(".cover {", 1)[1].split("}", 1)[0]
    assert "flex" not in cover_rule


@pytest.mark.unit
def test_cover_title_undoes_chapter_h1_rules() -> None:
    """WeasyPrint ignores `all: unset`; without explicit overrides the cover
    title inherits break-before/page from h1 and splits the cover in three."""
    css = (SKILL_DIR / "assets" / "book.css").read_text()
    rule = css.split(".cover h1.title {", 1)[1].split("}", 1)[0]
    assert "all: unset" not in rule
    for decl in ("break-before: auto", "page: cover", "string-set: none"):
        assert decl in rule
