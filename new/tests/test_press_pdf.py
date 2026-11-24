"""get_pdf(ID): the PDF of a book of langsci-press.org from Zenodo, to <digital ISBN>.pdf. No network: the pages of books 503 and 203 are
trimmed copies of the real ones (503: the downloads block links Zenodo directly; 203: it links the viewer of the press, the DOI of the format PDF
names the Zenodo record)."""

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

requests = pytest.importorskip("requests")
pytest.importorskip("bs4")

import langsci  # noqa: E402
from langsci.catalog import langscipressorg_webcrawler as crawler  # noqa: E402
from langsci.catalog.export import pdf as export_pdf  # noqa: E402

DATA = Path(__file__).parent / "data"
PDF_503 = b"%PDF-1.5\n" + b"book 503\n" * 100
PDF_203 = b"%PDF-1.4\n" + b"book 203\n" * 50


class Response:
    def __init__(self, *, text="", payload=None, content=b"", status=200):
        self.text, self.payload, self.content, self.status_code = text, payload, content, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)

    def json(self):
        return self.payload

    def iter_content(self, size):
        for start in range(0, len(self.content), size):
            yield self.content[start : start + size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def record(key, content, **extra):
    return {"key": key, "size": len(content), "checksum": "md5:" + hashlib.md5(content).hexdigest(), "links": {"self": f"https://zenodo.org/api/files/{key}"}, **extra}


@pytest.fixture
def web(monkeypatch):
    """The internet as a dictionary url -> Response (or an exception); the requests that were made are in `web.log`"""

    class Web(dict):
        log = []

    pages = Web()

    def fake_get(url, **kwargs):
        pages.log.append(url)
        answer = pages[url] if url in pages else Response(status=404)
        if isinstance(answer, Exception):
            raise answer
        answer.raise_for_status()
        return answer

    pages.log = []
    monkeypatch.setattr(crawler, "_get", fake_get)
    return pages


def page(book):
    return Response(text=(DATA / f"langsci_press_book_{book}.html").read_text(encoding="utf-8"))


BOOK = "https://langsci-press.org/catalog/book/%s"


def test_the_zenodo_link_of_the_pdf_is_found_on_the_page_of_a_book():
    soup = crawler.BeautifulSoup((DATA / "langsci_press_book_503.html").read_text(encoding="utf-8"), "html.parser")
    assert crawler.pdf_link(soup) == "https://zenodo.org/records/15657267/files/503-DemskeBloom-2025.pdf?download=1"
    assert crawler.pdf_record_id(soup) == "15657267"
    assert crawler.get_ISBNs(soup) == {"digital": "9783961105298", "hardcover": "9783985541492"}


def test_an_older_page_names_the_zenodo_record_by_the_doi_of_the_format_pdf():
    soup = crawler.BeautifulSoup((DATA / "langsci_press_book_203.html").read_text(encoding="utf-8"), "html.parser")
    assert crawler.pdf_link(soup) is None and crawler.pdf_record_id(soup) == "1306618"
    assert crawler.get_ISBNs(soup)["digital"] == "9783961101146"


def test_get_pdf_downloads_the_file_of_the_record_that_the_pdf_format_names(web, tmp_path):
    web[BOOK % 503] = page(503)
    web["https://zenodo.org/api/records/15657267"] = Response(payload={"files": [record("503-DemskeBloom-2025.pdf", PDF_503)]})
    web["https://zenodo.org/api/files/503-DemskeBloom-2025.pdf"] = Response(content=PDF_503)
    path = langsci.get_pdf(503, tmp_path)
    assert path == tmp_path / "9783961105298.pdf" and path.read_bytes() == PDF_503
    assert web.log[-1] == "https://zenodo.org/api/files/503-DemskeBloom-2025.pdf" and sorted(p.name for p in tmp_path.iterdir()) == ["9783961105298.pdf"]


def test_an_open_text_collection_has_no_pdf_and_its_zip_is_not_taken_for_one(web, tmp_path):
    """the downloads block and the record of the format PDF hold a zip of CLDF data, not a PDF"""
    html = (DATA / "langsci_press_book_503.html").read_text(encoding="utf-8").replace("503-DemskeBloom-2025.pdf", "OpenTextCollections-hawr1243a-46630da.zip")
    web[BOOK % 503] = Response(text=html)
    web["https://zenodo.org/api/records/15657267"] = Response(payload={"files": [{"key": "OpenTextCollections-hawr1243a-46630da.zip", "size": 181654, "links": {"self": "https://zenodo.org/api/files/x.zip"}}]})
    with pytest.raises(crawler.PdfError, match=r"has no PDF file \(it holds: OpenTextCollections-hawr1243a-46630da.zip\)"):
        langsci.get_pdf(503, tmp_path)
    assert list(tmp_path.iterdir()) == [] and "https://zenodo.org/api/files/x.zip" not in web.log


def test_a_zip_in_the_downloads_block_is_ignored_if_the_record_of_the_pdf_format_has_the_pdf(web, tmp_path):
    html = (DATA / "langsci_press_book_503.html").read_text(encoding="utf-8").replace("503-DemskeBloom-2025.pdf", "data.zip")
    web[BOOK % 503] = Response(text=html)
    web["https://zenodo.org/api/records/15657267"] = Response(payload={"files": [{"key": "data.zip", "size": 9, "links": {"self": "https://zenodo.org/api/files/data.zip"}}, record("book.pdf", PDF_503)]})
    web["https://zenodo.org/api/files/book.pdf"] = Response(content=PDF_503)
    assert crawler.get_pdf(503, tmp_path).read_bytes() == PDF_503


def test_a_page_without_the_div_of_the_pdf_format_gives_no_pdf_whatever_else_it_links(web, tmp_path):
    html = (DATA / "langsci_press_book_503.html").read_text(encoding="utf-8")
    soup = crawler.BeautifulSoup(html, "html.parser")
    soup.find("div", "item_heading").find("div", "label").string = "Softcover"  # the only format that is left
    web[BOOK % 503] = Response(text=str(soup))
    assert crawler.pdf_format(soup) is None and crawler.pdf_link(soup) is not None  # the downloads block still links a pdf
    with pytest.raises(crawler.PdfError, match="no publication format PDF"):
        crawler.fetch_pdf(soup, tmp_path / "x.pdf")
    with pytest.raises(crawler.PdfError, match="no digital ISBN"):
        crawler.get_pdf(503, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_pdf_format_without_a_doi_takes_the_record_of_the_pdf_link_and_checks_the_checksum(web, tmp_path):
    """a new book (593): the DOI is not in the div of the PDF format yet, the downloads block links the PDF and, first, a zip of CLDF data"""
    html = (DATA / "langsci_press_book_503.html").read_text(encoding="utf-8").replace("https://doi.org/10.5281/zenodo.15657267", "https://doi.org/10.1000/other")
    web[BOOK % 503] = Response(text=html)
    web["https://zenodo.org/api/records/15657267"] = Response(payload={"files": [record("503-DemskeBloom-2025.pdf", PDF_503)]})
    web["https://zenodo.org/api/files/503-DemskeBloom-2025.pdf"] = Response(content=PDF_503)
    assert crawler.get_pdf(503, tmp_path).read_bytes() == PDF_503
    web["https://zenodo.org/api/files/503-DemskeBloom-2025.pdf"] = Response(content=PDF_503[:-3] + b"xyz")
    (tmp_path / "9783961105298.pdf").unlink()
    with pytest.raises(crawler.PdfError, match="checksum"):
        crawler.get_pdf(503, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_pdf_format_without_a_doi_whose_record_cannot_be_read_uses_the_pdf_link_itself(web, tmp_path):
    html = (DATA / "langsci_press_book_503.html").read_text(encoding="utf-8").replace("https://doi.org/10.5281/zenodo.15657267", "https://doi.org/10.1000/other")
    web[BOOK % 503] = Response(text=html)
    web["https://zenodo.org/api/records/15657267"] = requests.ConnectionError("Zenodo is down")
    web["https://zenodo.org/records/15657267/files/503-DemskeBloom-2025.pdf?download=1"] = Response(content=PDF_503)
    assert crawler.get_pdf(503, tmp_path).read_bytes() == PDF_503


def test_get_pdf_takes_the_file_of_the_record_if_the_page_links_the_press(web, tmp_path):
    web[BOOK % 203] = page(203)
    web["https://zenodo.org/api/records/1306618"] = Response(payload={"files": [record("final.pdf", PDF_203)]})
    web["https://zenodo.org/api/files/final.pdf"] = Response(content=PDF_203)
    assert crawler.get_pdf(203, tmp_path).read_bytes() == PDF_203
    assert (tmp_path / "9783961101146.pdf").exists()


def test_with_several_pdfs_in_the_record_the_largest_is_taken(web, tmp_path):
    big = PDF_203 * 3
    web[BOOK % 203] = page(203)
    web["https://zenodo.org/api/records/1306618"] = Response(payload={"files": [record("cover.pdf", PDF_203), record("final.pdf", big), {"key": "x.zip", "size": 10**9, "links": {"self": "z"}}]})
    web["https://zenodo.org/api/files/final.pdf"] = Response(content=big)
    assert crawler.get_pdf(203, tmp_path).read_bytes() == big


def test_a_damaged_download_is_refused_and_leaves_nothing_behind(web, tmp_path):
    web[BOOK % 203] = page(203)
    web["https://zenodo.org/api/records/1306618"] = Response(payload={"files": [record("final.pdf", PDF_203)]})
    web["https://zenodo.org/api/files/final.pdf"] = Response(content=PDF_203[:-5] + b"XXXXX")
    with pytest.raises(crawler.PdfError, match="checksum"):
        crawler.get_pdf(203, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_file_that_is_no_pdf_is_refused(web, tmp_path):
    web[BOOK % 203] = page(203)
    web["https://zenodo.org/api/records/1306618"] = Response(payload={"files": [{"key": "final.pdf", "size": 5, "links": {"self": "https://zenodo.org/api/files/final.pdf"}}]})
    web["https://zenodo.org/api/files/final.pdf"] = Response(content=b"<html>Please log in</html>")
    with pytest.raises(crawler.PdfError, match="no PDF"):
        crawler.get_pdf(203, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_the_download_of_an_existing_file_is_replaced_whole_or_not_at_all(web, tmp_path):
    (tmp_path / "9783961101146.pdf").write_bytes(b"%PDF-old")
    web[BOOK % 203] = page(203)
    web["https://zenodo.org/api/records/1306618"] = Response(payload={"files": [record("final.pdf", PDF_203)]})
    web["https://zenodo.org/api/files/final.pdf"] = Response(content=b"not a pdf")
    with pytest.raises(crawler.PdfError):
        crawler.get_pdf(203, tmp_path)
    assert (tmp_path / "9783961101146.pdf").read_bytes() == b"%PDF-old"


def test_without_zenodo_the_download_link_of_the_press_is_used(web, tmp_path):
    html = (
        '<html><head><meta name="citation_pdf_url" content="https://langsci-press.org/dl/1"/></head><body><div class="entry_details"><div class="files"></div>'
        '<div class="publication_format"><div class="item_heading"><div class="label">PDF</div></div>'
        '<div class="identification_code"><h3 class="label">ISBN-13 (15)</h3><div class="value">978-3-1-2-3</div></div></div></div></body></html>'
    )
    web[BOOK % 7] = Response(text=html)
    web["https://langsci-press.org/dl/1"] = Response(content=PDF_203)
    assert crawler.get_pdf(7, tmp_path) == tmp_path / "9783123.pdf" and (tmp_path / "9783123.pdf").read_bytes() == PDF_203


def test_a_book_that_does_not_exist_or_is_not_published_is_reported(web, tmp_path):
    web[BOOK % 99999] = Response(text="<html><body>No such book</body></html>")  # the press answers 200 for it
    with pytest.raises(crawler.PdfError, match="no book 99999"):
        crawler.get_pdf(99999, tmp_path)
    web[BOOK % 12] = Response(text='<html><body><div class="entry_details"><div class="files"></div></div></body></html>')
    with pytest.raises(crawler.PdfError, match="digital ISBN"):
        crawler.get_pdf(12, tmp_path)
    assert crawler.get_soup(404404) is None  # a 404 is no book either


def test_a_server_error_is_not_mistaken_for_a_missing_book(web):
    web[BOOK % 5] = Response(status=503)
    with pytest.raises(requests.HTTPError):
        crawler.get_soup(5)


def test_get_pdf_is_a_function_of_the_package_and_does_not_import_requests_before_it_is_called(monkeypatch):
    seen = {}
    monkeypatch.setattr(crawler, "get_pdf", lambda ID, directory: seen.setdefault("args", (ID, directory)) and Path("x.pdf"))
    assert langsci.get_pdf(203, "somewhere") == Path("x.pdf") and seen["args"] == (203, "somewhere")
    code = "import sys, langsci; assert callable(langsci.get_pdf) and 'requests' not in sys.modules and 'bs4' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).returncode == 0


def test_the_pdf_export_reports_a_missing_pdf_instead_of_failing(monkeypatch, tmp_path, capsys):
    class Book:
        id, isbn_digital = 12, "9783000000012"

    monkeypatch.setattr(crawler, "get_soup", lambda ID: crawler.BeautifulSoup("<html></html>", "html.parser"))
    assert export_pdf.download_pdf(Book, tmp_path) is None
    assert "no pdf for 12" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_the_isbn_is_taken_out_of_the_text_around_it():
    html = (
        '<div class="publication_format"><div class="item_heading"><div class="label">Hardcover</div></div><div class="identification_code">'
        '<h3 class="label">ISBN-13 (15)</h3><div class="value">\n\t\t978-3-98554-156-0 (\n\t\t</div></div></div>'  # as on the page of book 505
        '<div class="publication_format"><div class="item_heading"><div class="label">PDF</div></div><div class="identification_code">'
        '<div class="value">978-3-96110-536-6</div></div></div>'
    )
    soup = crawler.BeautifulSoup(html, "html.parser")
    assert crawler.get_ISBNs(soup) == {"hardcover": "9783985541560", "digital": "9783961105366"}
    assert crawler.get_ISBNs(soup, drophyphens=False)["hardcover"] == "978-3-98554-156-0"


# --- retries, the list of the published books, the download of all of them ---------------------------------------------------------------------


class Reply:
    def __init__(self, status, headers=None, text=""):
        self.status_code, self.headers, self.text = status, headers or {}, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)


@pytest.fixture
def slow(monkeypatch):
    """requests.get answers from a list; time.sleep only records the waiting times"""
    waits, answers = [], []
    monkeypatch.setattr(crawler.time, "sleep", waits.append)

    def get(url, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(crawler.requests, "get", get)
    return waits, answers


def test_a_busy_server_is_asked_again_after_longer_and_longer_pauses(slow):
    waits, answers = slow
    answers += [Reply(503), Reply(503), Reply(200, text="ok")]
    assert crawler._get("https://langsci-press.org/x").text == "ok" and waits == [5, 15]


def test_the_retry_after_of_the_server_is_obeyed_and_a_broken_connection_is_tried_again(slow):
    waits, answers = slow
    answers += [Reply(429, {"Retry-After": "7"}), requests.ConnectionError("reset"), Reply(200, text="ok")]
    assert crawler._get("https://langsci-press.org/x").text == "ok" and waits == [7, 15]


def test_a_server_that_stays_busy_is_given_up_and_a_missing_page_is_not_asked_again(slow):
    waits, answers = slow
    answers += [Reply(503)] * (crawler.RETRIES + 1)
    with pytest.raises(requests.HTTPError):
        crawler._get("https://langsci-press.org/x")
    assert len(waits) == crawler.RETRIES
    waits.clear()
    answers += [Reply(404)]
    with pytest.raises(requests.HTTPError):
        crawler._get("https://langsci-press.org/y")
    assert waits == []


def catalog_page(rows, count):
    body = "".join(
        f'<tr data-pubstate="{state}"><td><a class="cover" href="https://langsci-press.org/LangSci-Press/catalog/book/{book}"></a></td></tr>' for book, state in rows
    )
    return Response(text=f'<html><body><p class="monograph_count">\n\t{count} Titles\n</p><table id="catalog_table"><tbody>{body}</tbody></table></body></html>')


def test_the_published_ids_are_read_from_all_pages_of_the_catalog(monkeypatch):
    asked = []
    pages = {1: catalog_page([(447, 2), (12, 3), (603, 2)], 5), 2: catalog_page([(40, 2), (7, 2)], 5)}

    def fake_get(url, params=None, **kwargs):
        asked.append(params)
        return pages[params["catalogSearchPage"]]

    monkeypatch.setattr(crawler, "_get", fake_get)
    monkeypatch.setattr(crawler.time, "sleep", lambda seconds: None)
    assert crawler.get_published_IDs() == [7, 12, 40, 447, 603]
    assert all("forthcoming" not in params and params["superseded"] == 1 and params["filter"] == 1 for params in asked)
    assert [params["catalogSearchPage"] for params in asked] == [1, 2]
    asked.clear()
    pages[1] = catalog_page([(447, 2), (603, 2)], 4)
    pages[2] = catalog_page([(40, 2), (7, 2)], 4)
    crawler.get_published_IDs(include_superseded=False)
    assert all("superseded" not in params for params in asked)


def test_a_forthcoming_title_that_the_catalog_lists_anyway_is_left_out(monkeypatch):
    monkeypatch.setattr(crawler, "_get", lambda url, params=None, **kwargs: catalog_page([(1, 2), (2, 1), (3, 2)], 2))
    assert crawler.get_published_IDs() == [1, 3]


def test_a_catalog_page_that_does_not_add_up_is_an_error_and_not_a_short_list(monkeypatch):
    monkeypatch.setattr(crawler.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(crawler, "_get", lambda url, params=None, **kwargs: catalog_page([(1, 2)], 3) if params["catalogSearchPage"] == 1 else catalog_page([], 3))
    with pytest.raises(ValueError, match="3 titles, 1 were found"):
        crawler.get_published_IDs()
    monkeypatch.setattr(crawler, "_get", lambda url, params=None, **kwargs: Response(text="<html><body>New layout</body></html>"))
    with pytest.raises(ValueError, match="HTML has changed"):
        crawler.get_published_IDs()


def test_download_pdfs_fetches_what_is_missing_and_reports_what_fails(monkeypatch, tmp_path):
    (tmp_path / "isbn1.pdf").write_bytes(b"%PDF-old")
    monkeypatch.setattr(crawler, "get_published_IDs", lambda include_superseded, pause: [1, 2, 3, 4, 5])
    monkeypatch.setattr(crawler.time, "sleep", lambda seconds: None)

    def target(book_ID, directory):
        if book_ID == 5:
            raise crawler.PdfError("book 5 has no digital ISBN: it is not published yet")
        return object(), Path(directory) / f"isbn{book_ID}.pdf"

    fetched = []

    def fetch(soup, path):
        fetched.append(path.name)
        if path.name == "isbn3.pdf":
            raise crawler.PdfError("Zenodo record 3 has no PDF file")
        if path.name == "isbn4.pdf":
            raise requests.ConnectionError("reset")
        path.write_bytes(b"%PDF-new")

    monkeypatch.setattr(crawler, "pdf_target", target)
    monkeypatch.setattr(crawler, "fetch_pdf", fetch)
    lines = []
    result = crawler.download_pdfs(tmp_path, progress=lines.append)
    assert result == {"downloaded": [2], "existing": [1], "failed": {3: "Zenodo record 3 has no PDF file", 4: "reset", 5: "book 5 has no digital ISBN: it is not published yet"}}
    assert fetched == ["isbn2.pdf", "isbn3.pdf", "isbn4.pdf"] and (tmp_path / "isbn1.pdf").read_bytes() == b"%PDF-old"  # the existing file is not touched
    assert lines[:2] == ["1: isbn1.pdf exists", "2: isbn2.pdf downloaded"] and len(lines) == 5
    # a second run: what was fetched is there now, only the books that failed are tried again
    fetched.clear()
    result = crawler.download_pdfs(tmp_path, progress=None)
    assert result["existing"] == [1, 2] and result["downloaded"] == [] and fetched == ["isbn3.pdf", "isbn4.pdf"]


def test_download_pdfs_leaves_alone_what_a_directory_to_skip_already_holds(monkeypatch, tmp_path):
    collection, staging = tmp_path / "collection", tmp_path / "staging"
    collection.mkdir()
    (collection / "isbn1.pdf").write_bytes(b"%PDF-held elsewhere")
    monkeypatch.setattr(crawler, "get_published_IDs", lambda include_superseded, pause: [1, 2])
    monkeypatch.setattr(crawler.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(crawler, "pdf_target", lambda book_ID, directory: (object(), Path(directory) / f"isbn{book_ID}.pdf"))
    fetched = []
    monkeypatch.setattr(crawler, "fetch_pdf", lambda soup, path: fetched.append(path) or path.write_bytes(b"%PDF-new"))
    result = crawler.download_pdfs(staging, progress=None, skip_in=[collection])
    assert result == {"downloaded": [2], "existing": [1], "failed": {}}
    assert fetched == [staging / "isbn2.pdf"] and sorted(p.name for p in staging.iterdir()) == ["isbn2.pdf"]
    assert sorted(p.name for p in collection.iterdir()) == ["isbn1.pdf"]  # the collection is not written to


def test_a_catalog_that_changed_while_it_was_read_is_read_again(monkeypatch):
    monkeypatch.setattr(crawler.time, "sleep", lambda seconds: None)
    reads = []

    def fake_get(url, params=None, **kwargs):
        reads.append(params["catalogSearchPage"])
        if len(reads) == 1:  # the first reading misses one title (a book changed while the pages were read)
            return catalog_page([(1, 2), (2, 2)], 3)
        if len(reads) == 2:
            return catalog_page([], 3)
        return catalog_page([(1, 2), (2, 2), (3, 2)], 3)

    monkeypatch.setattr(crawler, "_get", fake_get)
    assert crawler.get_published_IDs() == [1, 2, 3] and reads == [1, 2, 1]
