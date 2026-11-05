"""Offline tests of the press catalog code.

langsci-press.org cannot be used as a test oracle: it currently renders incorrectly, and the tests must
not depend on the network anyway. The HTML below is synthetic. It encodes what the crawler expects from
an OMP book page (selectors: div.series, div.label, div.chapters, div.publication_format, ...), so a
failing test means the crawler changed, not the site.
"""

import re

import pytest
from bs4 import BeautifulSoup

from langsci.catalog import catalogmetadata, titlemapping
from langsci.catalog import langscipressorg_webcrawler as crawler
from langsci.services import webglottolog

BOOKPAGE = """
<html><head>
<meta name="citation_publication_date" content="2023-05-17">
</head><body>
<div class="series">Studies in Diversity Linguistics</div>
<div class="label">Cite as</div>
<div class="value">Doe, Jane &amp; Roe, Richard (eds.). 2023. A grammar of Foo: Fieldwork and analysis. (Studies in Diversity Linguistics 12). Berlin: Language Science Press. DOI: 10.5281/zenodo.123456</div>
<div class="main_entry"><div class="label">Abstract</div><div class="value"> The blurb. </div></div>
<div class="chapters"><ul>
<li><a href="#">Chapter 1</a><div class="title">Introduction</div><div class="authors"> Jane Doe </div></li>
<li><a href="#">Preface</a><div class="title">Preface</div><div class="authors">Richard Roe</div></li>
</ul></div>
<div class="publication_format"><div class="item_heading"><div>PDF</div></div>
  <div class="identification_code"><div>978-3-96110-001-1</div></div></div>
<div class="publication_format"><div class="item_heading"><div>Softcover</div></div>
  <div class="identification_code"><div>978-3-96110-002-8</div></div></div>
<div class="publication_format"><div class="item_heading"><div>Hardcover</div></div>
  <div class="identification_code"><div>978-3-96110-003-5</div></div></div>
<div class="publication_format"><div class="item_heading"></div></div>
<div class="author_bios">
  <div class="sub_item"><div class="label">Jane Doe, University of Foo</div><div class="value">Jane works on Foo.</div></div>
  <div class="sub_item"><div class="label">Richard Roe</div><div class="value">Richard works on Bar.</div></div>
</div>
</body></html>
"""


@pytest.fixture
def soup():
    return BeautifulSoup(BOOKPAGE, "html.parser")


def test_citeinfo_is_split_into_named_groups(soup):
    cite = crawler.get_citeinfo(soup)
    assert cite["creators"] == "Doe, Jane & Roe, Richard "
    assert cite["ed"] == "(eds.)"
    assert cite["year"] == "2023"
    assert cite["series"] == "Studies in Diversity Linguistics"
    assert cite["seriesnumber"] == "12"
    assert cite["doi"] == "10.5281/zenodo.123456"


def test_citeinfo_of_forthcoming_book_without_doi(soup):
    text = "Doe, Jane. Forthcoming. A grammar of Foo. (Studies in Diversity Linguistics 12). Berlin: Language Science Press."
    cite = crawler.CITEPATTERN.match(text)
    assert cite["year"] == "Forthcoming"
    assert cite["doi"] is None


def test_citeinfo_is_none_when_page_has_no_series_block(capsys):
    assert crawler.get_citeinfo(BeautifulSoup("<html><body>broken</body></html>", "html.parser")) is None
    assert "could not retrieve citeinfo" in capsys.readouterr().out


def test_citeinfo_is_none_when_text_does_not_match(capsys):
    page = '<div class="series">S</div>\n<div class="label">x</div>\n<div class="value">no citation here</div>'
    assert crawler.get_citeinfo(BeautifulSoup(page, "html.parser")) is None
    assert "could not match citeinfo" in capsys.readouterr().out


def test_title_and_subtitle(soup):
    assert crawler.get_title_subtitle(crawler.get_citeinfo(soup)) == ("A grammar of Foo", "Fieldwork and analysis")


def test_title_without_subtitle_and_without_citeinfo():
    cite = crawler.CITEPATTERN.match("Doe, Jane. 2023. Plain. (Series 1). Berlin: Language Science Press.")
    assert crawler.get_title_subtitle(cite) == ("Plain", "")
    assert crawler.get_title_subtitle(None) == (None, None)


def test_isbns_by_format_without_hyphens(soup):
    assert crawler.get_ISBNs(soup) == {
        "digital": "9783961100011",
        "softcover": "9783961100028",
        "hardcover": "9783961100035",
    }
    assert crawler.get_ISBN_digital(soup) == "9783961100011"


def test_isbn_digital_missing_raises_keyerror():
    page = BeautifulSoup('<div class="publication_format"><div class="item_heading"><div>Softcover</div></div>'
                         '<div class="identification_code"><div>978-3-1</div></div></div>', "html.parser")
    with pytest.raises(KeyError):
        crawler.get_ISBN_digital(page)


def test_chapters_are_indexed_by_label_and_number(soup):
    chapters = crawler.get_chapters(soup)
    assert chapters["Chapter 1"] == {"title": "Introduction", "authors": "Jane Doe"}
    assert chapters[1] == chapters["Chapter 1"]
    # non-numeric labels all collapse to the key None
    assert chapters["Preface"]["authors"] == "Richard Roe"
    assert chapters[None] == chapters["Preface"]


def test_chapters_empty_without_chapter_block():
    assert crawler.get_chapters(BeautifulSoup("<p>x</p>", "html.parser")) == []


def test_blurb_and_publication_date(soup):
    assert crawler.get_blurb(soup) == "The blurb."
    assert crawler.get_publication_date(soup) == "2023-05-17"
    empty = BeautifulSoup("<p>x</p>", "html.parser")
    assert crawler.get_blurb(empty) is None
    assert crawler.get_publication_date(empty) is None


def test_biosketches_to_names_drops_affiliation(soup):
    sketches = crawler.get_biosketches(soup)
    assert sketches[0] == ("Jane Doe, University of Foo", "Jane works on Foo.")
    assert crawler.biosketches2names(sketches) == [
        ("Jane", "Doe", "Jane works on Foo."),
        ("Richard", "Roe", "Richard works on Bar."),
    ]


def test_get_soup_reports_missing_book(monkeypatch):
    class Response:
        text = "x" * 18920  # the length of the "book not found" page of langsci-press.org

    monkeypatch.setattr(crawler.requests, "get", lambda url: Response())
    assert crawler.get_soup(999) is None


# --- title mapping ---------------------------------------------------------------------------


def test_title_to_id_strips_and_reports_unknown_titles(capsys):
    assert titlemapping.title_to_ID("  Language change for the worse ") == 292
    assert titlemapping.title_to_ID("There is no such book") == -1
    assert "not found" in capsys.readouterr().out


def test_title_aliases_point_to_listed_books():
    for title, book_id in titlemapping.reversematcher.items():
        assert book_id in titlemapping.ID_to_title, f"{title!r} -> {book_id}"


# --- data tables -----------------------------------------------------------------------------


def test_series_issns_are_well_formed():
    for series, issn in catalogmetadata.SERIES.items():
        assert re.fullmatch(r"[0-9]{4}-[0-9]{3}[0-9X]", issn), (series, issn)


def test_one_language_books_have_glottocodes():
    for book_id, (iso, glottocode, name) in catalogmetadata.ONE_LANGUAGE_BOOKS.items():
        assert re.fullmatch(r"[a-z]{4}[0-9]{4}", glottocode), (book_id, glottocode)
        assert name.strip(), book_id


# --- glottolog (canned HTML; the real site is not contacted) -------------------------------


class _Page:
    def __init__(self, text):
        self.text = text


def _serve(monkeypatch, html):
    monkeypatch.setattr(webglottolog.requests, "get", lambda url: _Page(html))


def test_glottocode_from_rdf_link(monkeypatch):
    _serve(monkeypatch, '<link rel="alternate" href="https://glottolog.org/resource/languoid/id/stan1293.rdf">')
    assert webglottolog.string2glottocode("English") == "stan1293"


def test_glottocode_none_without_hits(monkeypatch):
    _serve(monkeypatch, "<html></html>")
    assert webglottolog.string2glottocode("Klingon") is None


def test_glottocode_of_single_hit_is_taken_from_title(monkeypatch):
    # one languoid is rendered as three <a class="Language"> (name, family, ...)
    links = "".join(f'<a class="Language" title="{t}">x</a>' for t in ("abcd1234", "fam", "fam"))
    _serve(monkeypatch, links)
    assert webglottolog.string2glottocode("Abc") == "abcd1234"


def test_glottocode_ambiguous_is_false_unless_one_language_row(monkeypatch):
    many = "".join('<a class="Language" title="t">x</a>' for _ in range(5))
    _serve(monkeypatch, many)
    assert webglottolog.string2glottocode("Abc") is False
    _serve(monkeypatch, many + '<td class="level-language"><a class="Language" href="/resource/languoid/id/wxyz1234">x</a></td>')
    assert webglottolog.string2glottocode("Abc") == "wxyz1234"


def test_iso_code_defaults_to_und(monkeypatch):
    _serve(monkeypatch, '<span class="iso639-3"><a title="eng">eng</a></span>')
    assert webglottolog.glottocode2iso("stan1293") == "eng"
    _serve(monkeypatch, "<html></html>")
    assert webglottolog.glottocode2iso("none1234") == "und"
