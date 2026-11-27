"""Offline tests of the distributor exports (EBSCO, KU, ProQuest, Scopus, VLB, catalog table) on the invented
books of `data/toy_catalog*.csv`. Nothing here contacts langsci-press.org.
"""

import argparse
import csv
import dataclasses
import subprocess
import sys
import warnings
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import openpyxl
import pytest
from bs4 import BeautifulSoup

from langsci.catalog import recordsources
from langsci.catalog.books import Book
from langsci.catalog.export import cli
from langsci.catalog.export.catalog import write_catalog
from langsci.catalog.export.ebsco import write_ebsco
from langsci.catalog.export.ku import csv_row, write_ku_csv, write_ku_xlsx
from langsci.catalog.export.proquest import write_proquest
from langsci.catalog.export.scopus import write_scopus
from langsci.catalog.export.vlb import write_vlb
from langsci.catalog.record import (
    BookRecord,
    Creator,
    is_valid_isbn13,
    isbn13_check_digit,
    iso639_2b,
    split_name,
)
from test_catalog import BOOKPAGE

DATA = Path(__file__).parent / "data"
TOY = DATA / "toy_catalog.csv"
SCRIPTS = Path(__file__).parent.parent / "scripts" / "exports"
IDS = [str(book_id) for book_id in range(9001, 9009)]  # all toy books; generate_ku.py would select by year without IDs
SENT = date(2026, 1, 2)

# The header rows of the real files (EBSCO_MDSS_v19.2_Master.xlsx, sheet "eBooks"; KU_Language_Science_Press_2025.xlsx).
EBSCO_HEADINGS = [
    "publisher", "ebook_title", "pdf_isbn", "epub_isbn", "tracking_isbn", "print_isbn", "pub_prod_id", "price",
    "price_gbp", "price_eur", "price_jpy", "price_cad", "price_aud", "price_nzd", "discount_code", "pub_year",
    "orig_pub_year", "author", "author_nationality", "electronic_rights", "rights_exceptions", "embargo_date",
    "abridged_unabridged", "description", "subject", "language", "audience", "author_notes", "related_products",
    "book_reviews", "awards", "marketing_statement", "notes",
]  # fmt: skip
KU_HEADINGS = [
    "Type of Document (Book or Chapter)", "Book Title", "Book Subtitle", "Chapter Title",
    "Authors - separate with ; - ORCID between ()", "Editors  - separate with ; - ORCID between ()",
    "Other Contributors  - separate with ; - ORCID between ()", "Thema classification - separate with ;",
    "Keywords (English)", "Publisher", "Year of publication (YYYY format)", "Place of publication", "Primary ISBN",
    "Other ISBNs - separate with ;", "DOI", "Imprint", "Series title", "Series number", "Series ISSN",
    "Abstract (English)", "Language(s) of the publication - separate with ; - based on ISO 639-2B",
    "Number of Pages", "Licence", "Link to web shop", "Link to download title", "Link to cover file", "Funder name",
    "Funding program name", "Funding project name", "Funding: project acronym", "Funding: grant number",
    "Funding: jurisdiction", "Collection name",
]  # fmt: skip
KU_CSV_START = ["Print_ISBN", "Title", "Subtitle", "Series_Title", "Creator_1_Role", "Creator_1_First_Name"]
KU_CSV_END = ["Level", "DOI", "Pagination", "OA_ISBN"]


@pytest.fixture(scope="module")
def records():
    return recordsources.read_csv(TOY)


@pytest.fixture(scope="module")
def by_id(records):
    return {record.id: record for record in records}


def make_ebsco_template(path: Path) -> None:
    """Like the real template: three header rows, stale data rows, a sheet with the language codes"""
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "eBooks"
    sheet.append(EBSCO_HEADINGS)
    sheet.append(["REQUIRED"] + [None] * 32)
    sheet.append(["Publisher", "eBook Product Title"] + [None] * 31)
    sheet.append(["Language Science Press", "stale row from an earlier run"] + [None] * 31)
    sheet.append(["Language Science Press", "another stale row"] + [None] * 31)
    languages = workbook.create_sheet("Languages")
    for code in ("eng", "fre", "ger", "por", "spa", "chi"):
        languages.append([code])
    workbook.save(path)


# --- ISBN and small helpers ------------------------------------------------------------------


def test_isbn13_check_digit_and_validity():
    assert isbn13_check_digit("978030640615") == "7"  # the standard textbook example 978-0-306-40615-7
    assert is_valid_isbn13("9780306406157")
    assert not is_valid_isbn13("9780306406158")
    assert not is_valid_isbn13("978-0-306-40615-7")  # hyphens are not accepted: the records hold digits only
    assert not is_valid_isbn13("97803064061")
    assert not is_valid_isbn13("")
    with pytest.raises(ValueError):
        isbn13_check_digit("12345")


def test_all_toy_isbns_are_valid_and_unique(records):
    isbns = [isbn for record in records for isbn in (record.isbn_digital, record.isbn_softcover, record.isbn_hardcover) if isbn]
    assert len(isbns) == len(set(isbns)) == 23
    assert all(is_valid_isbn13(isbn) and isbn.startswith("97839999") for isbn in isbns)
    assert all(not record.problems() for record in records)


def test_problems_are_reported_not_raised():
    broken = BookRecord(id=1, title="", isbn_digital="9783999990119", license="all rights reserved")
    assert broken.problems() == [
        "no title",
        "no creators",
        "digital ISBN '9783999990119' is not a valid ISBN-13",
        "license 'all rights reserved' is not of the form 'CC-BY 4.0'",
    ]
    assert "no digital ISBN" in BookRecord(id=2, title="t").problems()


def test_iso639_2b():
    assert [iso639_2b(code) for code in ("eng", "deu", "fra", "cmn", "por", "spa")] == ["eng", "ger", "fre", "chi", "por", "spa"]


def test_license_urls():
    assert BookRecord(id=1, title="t").license_url == "https://creativecommons.org/licenses/by/4.0"
    assert BookRecord(id=1, title="t", license="CC-BY-NC-ND 4.0").license_url == "https://creativecommons.org/licenses/by-nc-nd/4.0"
    assert BookRecord(id=1, title="t", license="CC-BY-SA 4.0").license_code == "CC-BY-SA"
    with pytest.raises(ValueError):
        BookRecord(id=1, title="t", license="all rights reserved").license_url


def test_split_name_and_creator_names():
    assert split_name("Jane Q. Doe") == ("Jane Q.", "Doe")
    assert split_name("Plato") == ("", "Plato")
    creator = Creator("Jane", "Doe")
    assert (creator.inverted, creator.display) == ("Doe, Jane", "Jane Doe")
    with pytest.raises(ValueError):
        Creator("Jane", "Doe", role="translator")


# --- the CSV source --------------------------------------------------------------------------


def test_toy_catalog_is_read_completely(records, by_id):
    assert [record.id for record in records] == list(range(9001, 9009))
    monograph = by_id[9001]
    assert monograph.creators == (Creator("Alice", "Example", "author", "Alice Example (born 1970 & still working) studies <Toyish> verbs."),)
    assert (monograph.object_language, monograph.pages, monograph.series_issn) == ("toyi1234", 412, "2749-7798")
    assert monograph.title == "A grammar of Toyish" and monograph.subtitle == "Phonology, morphology & syntax"
    assert not monograph.edited

    volume = by_id[9002]
    assert volume.edited and [c.role for c in volume.creators] == ["editor", "editor"]
    assert [(c.title, c.authors) for c in volume.chapters][1] == ('Quoting "quotes"', ("Dave Chapter",))
    assert len(volume.chapters) == 4 and volume.chapters[0].authors == ("Bob Editor", "Carla Editor-Smith")

    assert [c.last_name for c in by_id[9003].creators] == ["Müller", "O'Brien", "Żółć"]
    assert by_id[9003].creators[0].orcid == "0000-0002-1825-0097"
    assert by_id[9003].pages is None

    german = by_id[9004]
    assert (german.metalanguage, german.language_2b) == ("deu", "ger")
    assert (by_id[9001].metalanguage, by_id[9001].language_2b) == ("eng", "eng")

    assert (by_id[9005].superseded, by_id[9005].superseded_by, by_id[9005].edition) == (True, 9006, 1)
    assert (by_id[9006].superseded, by_id[9006].edition) == (False, 2)
    assert not by_id[9007].license == "CC-BY 4.0" and by_id[9007].license_url.endswith("/by-nc-nd/4.0")
    assert by_id[9008].isbn_hardcover == "" and by_id[9008].print_isbns == ("9783999990828",)
    assert by_id[9001].print_isbns == ("9783999990125", "9783999990132")


def test_csv_source_without_creators_file_or_with_other_header_is_refused(tmp_path):
    (tmp_path / "books.csv").write_text(TOY.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        recordsources.read_csv(tmp_path / "books.csv")
    (tmp_path / "books_creators.csv").write_text("book_id,role,first,last\n", encoding="utf-8")
    with pytest.raises(ValueError, match="expected the columns"):
        recordsources.read_csv(tmp_path / "books.csv")


def test_select_keeps_the_order_of_the_ids_and_names_missing_ones(records):
    assert [r.id for r in recordsources.select(records, [9003, "9001"])] == [9003, 9001]
    with pytest.raises(KeyError, match="9999"):
        recordsources.select(records, [9001, 9999])


# --- the crawler source (on the synthetic page of test_catalog.py) ---------------------------


def test_record_from_the_synthetic_book_page(monkeypatch):
    fake = Book(id=17, metalanguage="fra", license="CC-BY-SA 4.0", superseded=True, superseded_by=224)
    monkeypatch.setattr(recordsources, "book_data", lambda book_id: fake)
    record = recordsources.from_soup("17", BeautifulSoup(BOOKPAGE, "html.parser"))
    assert (record.id, record.title, record.subtitle) == (17, "A grammar of Foo", "Fieldwork and analysis")
    assert [(c.first_name, c.last_name, c.role, c.biosketch) for c in record.creators] == [
        ("Jane", "Doe", "editor", "Jane works on Foo."),
        ("Richard", "Roe", "editor", "Richard works on Bar."),
    ]
    assert (record.year, record.publication_date, record.doi) == ("2023", "2023-05-17", "10.5281/zenodo.123456")
    assert (record.series, record.series_number, record.series_issn) == ("Studies in Diversity Linguistics", "12", "2363-5568")
    assert (record.isbn_digital, record.isbn_softcover, record.isbn_hardcover) == ("9783961100011", "9783961100028", "9783961100035")
    assert record.abstract == "The blurb."
    assert [(c.title, c.authors) for c in record.chapters] == [("Introduction", ("Jane Doe",)), ("Preface", ("Richard Roe",))]
    # per-book data comes from catalog.books, not from the page
    assert (record.metalanguage, record.license, record.superseded, record.superseded_by) == ("fra", "CC-BY-SA 4.0", True, 224)
    assert record.pdf_url == "" and record.pages is None


def test_record_from_a_page_without_biographies_uses_the_citation(monkeypatch):
    monkeypatch.setattr(recordsources, "book_data", lambda book_id: Book(id=book_id))
    page = BOOKPAGE.replace('class="author_bios"', 'class="other"')
    record = recordsources.from_soup(5, BeautifulSoup(page, "html.parser"))
    assert [(c.last_name, c.first_name, c.role) for c in record.creators] == [("Doe", "Jane", "editor"), ("Roe", "Richard", "editor")]


def test_from_crawler_returns_none_for_missing_books_and_unusable_pages(monkeypatch, capsys):
    monkeypatch.setattr(recordsources.crawler, "get_soup", lambda book_id: None)
    assert recordsources.from_crawler(3) is None
    monkeypatch.setattr(recordsources.crawler, "get_soup", lambda book_id: BeautifulSoup("<html></html>", "html.parser"))
    assert recordsources.from_crawler(3) is None
    monkeypatch.setattr(recordsources.crawler, "get_soup", lambda book_id: BeautifulSoup(BOOKPAGE, "html.parser"))
    assert recordsources.from_crawler(3).title == "A grammar of Foo"


# --- EBSCO -----------------------------------------------------------------------------------


def test_ebsco_fills_the_template(records, tmp_path):
    template = tmp_path / "template.xlsx"
    make_ebsco_template(template)
    written = write_ebsco(records, template, tmp_path / "ebsco.xlsx")
    assert len(written) == 8
    workbook = openpyxl.load_workbook(tmp_path / "ebsco.xlsx")
    assert workbook.sheetnames == ["eBooks", "Languages"]
    sheet = workbook["eBooks"]
    rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
    assert rows[0] == EBSCO_HEADINGS
    assert rows[1][0] == "REQUIRED" and rows[2][:2] == ["Publisher", "eBook Product Title"]
    assert len(rows) == 3 + 8  # the stale rows of the template are gone
    table = {row[6]: dict(zip(EBSCO_HEADINGS, row)) for row in rows[3:]}
    assert set(table) == {str(i) for i in range(9001, 9009)}

    german = table["9004"]
    assert german["ebook_title"] == "Einführung in die Spielzeug-Grammatik: Ärger, Übungen & Öffnungszeiten"
    assert (german["pdf_isbn"], german["language"], german["pub_year"], german["author"]) == ("9783999990415", "ger", "2020", "Größe, Heidi")
    assert german["publisher"] == "Language Science Press" and german["electronic_rights"] == "WORLD" and german["price"] == 0.01
    assert german["subject"] == "LAN009000" and german["notes"] == "Open Access"
    languages = {row[0].value for row in workbook["Languages"].iter_rows()}
    assert {row["language"] for row in table.values()} <= languages

    three = table["9003"]
    assert three["author"] == "Müller, Jürgen; O'Brien, Zoë; Żółć, Łukasz"
    assert three["author_notes"] == "Jürgen Müller works on tone.\nZoë O'Brien works on intonation & prosody.\nŁukasz Żółć works on stress."
    assert table["9002"]["author"] == "Editor, Bob; Editor-Smith, Carla"
    assert table["9002"]["description"].startswith("An edited volume") and "(&)" in table["9002"]["description"]
    assert table["9001"]["print_isbn"] == "9783999990125, 9783999990132"
    assert table["9008"]["print_isbn"] == "9783999990828"
    assert table["9005"]["ebook_title"] == "Syntax of Playland"  # superseded books are exported like the others
    assert table["9006"]["ebook_title"] == "Syntax of Playland: Second edition"


def test_ebsco_skips_books_without_digital_isbn_and_checks_the_template(records, tmp_path):
    template = tmp_path / "template.xlsx"
    make_ebsco_template(template)
    without = dataclasses.replace(records[0], isbn_digital="")
    written = write_ebsco([without, records[1]], template, tmp_path / "out.xlsx")
    assert [record.id for record in written] == [9002]
    assert openpyxl.load_workbook(tmp_path / "out.xlsx")["eBooks"].max_row == 4

    wrong = openpyxl.Workbook()
    wrong.active.title = "eBooks"
    wrong.active.append(["publisher", "title"])
    wrong.save(tmp_path / "wrong.xlsx")
    with pytest.raises(ValueError, match="expected"):
        write_ebsco(records, tmp_path / "wrong.xlsx", tmp_path / "x.xlsx")


# --- KU --------------------------------------------------------------------------------------


def test_ku_xlsx(records, tmp_path):
    written = write_ku_xlsx(records, tmp_path / "ku.xlsx", collection="Toy collection")
    assert len(written) == 8
    sheet = openpyxl.load_workbook(tmp_path / "ku.xlsx")["BookData"]
    rows = [dict(zip(KU_HEADINGS, [cell.value for cell in row])) for row in sheet.iter_rows()]
    assert [cell.value for cell in sheet[1]] == KU_HEADINGS
    table = {row["Primary ISBN"]: row for row in rows[1:]}
    assert len(table) == 8

    monograph = table["9783999990118"]
    assert monograph["Type of Document (Book or Chapter)"] == "Book"
    assert (monograph["Book Title"], monograph["Book Subtitle"]) == ("A grammar of Toyish", "Phonology, morphology & syntax")
    assert monograph[KU_HEADINGS[4]] == "Example, Alice" and monograph[KU_HEADINGS[5]] is None
    assert monograph["Other ISBNs - separate with ;"] == "9783999990125; 9783999990132"
    assert (monograph["Series title"], monograph["Series number"], monograph["Series ISSN"]) == ("Comprehensive Grammar Library", "98", "2749-7798")
    assert (monograph["Year of publication (YYYY format)"], monograph["Number of Pages"], monograph["DOI"]) == ("2021", 412, "10.5281/zenodo.0000001")
    assert monograph["Link to web shop"] == "https://langsci-press.org/catalog/book/9001"
    assert monograph["Link to download title"] == "https://zenodo.org/records/0000001/files/9001-Example-2021.pdf?download=1"
    assert monograph["Link to cover file"].endswith("submissionId=9001")
    assert (monograph["Thema classification - separate with ;"], monograph["Keywords (English)"], monograph["Collection name"]) == ("CF", "Linguistics", "Toy collection")
    assert (monograph["Publisher"], monograph["Imprint"], monograph["Place of publication"]) == ("Language Science Press", "Language Science Press", "Berlin")

    volume = table["9783999990217"]
    assert volume[KU_HEADINGS[4]] is None and volume[KU_HEADINGS[5]] == "Editor, Bob; Editor-Smith, Carla"
    assert table["9783999990316"][KU_HEADINGS[4]] == "Müller, Jürgen (0000-0002-1825-0097); O'Brien, Zoë; Żółć, Łukasz"
    german = table["9783999990415"]
    assert german[KU_HEADINGS[20]] == "ger" and german["Book Subtitle"] == "Ärger, Übungen & Öffnungszeiten"
    assert table["9783999990712"]["Licence"] == "CC-BY-NC-ND 4.0" and monograph["Licence"] == "CC-BY 4.0"
    assert table["9783999990811"]["Other ISBNs - separate with ;"] == "9783999990828"
    assert table["9783999990514"]["Book Title"] == "Syntax of Playland"  # superseded: exported like the others


def test_ku_xlsx_default_collection_names_the_year(records, tmp_path):
    write_ku_xlsx(records[:1], tmp_path / "ku.xlsx")
    sheet = openpyxl.load_workbook(tmp_path / "ku.xlsx")["BookData"]
    assert sheet.cell(row=2, column=33).value == f"Language Science Press {date.today().year}"


def test_ku_csv(records, tmp_path):
    write_ku_csv(records, tmp_path / "ku.csv")
    with open(tmp_path / "ku.csv", encoding="utf-8", newline="") as csvfile:
        rows = list(csv.reader(csvfile))
    heading = rows[0]
    assert heading[:6] == KU_CSV_START and heading[-4:] == KU_CSV_END and len(heading) == 68
    table = {row[heading.index("OA_ISBN")]: dict(zip(heading, row)) for row in rows[1:]}
    assert len(table) == 8
    three = table["9783999990316"]
    assert [three[f"Creator_{n}_{part}"] for n in (1, 2, 3) for part in ("Role", "Last_Name")] == [
        "author", "Müller", "author", "O'Brien", "author", "Żółć",
    ]  # fmt: skip
    assert three["Creator_1_ORCID"] == "0000-0002-1825-0097" and three["Creator_2_ORCID"] == ""
    assert table["9783999990217"]["Creator_2_Role"] == "editor"
    assert table["9783999990118"]["PRINT_BINDING"] == "Hardback" and table["9783999990118"]["Print_ISBN"] == "9783999990132"
    assert table["9783999990811"]["PRINT_BINDING"] == "Paperback" and table["9783999990811"]["Print_ISBN"] == "9783999990828"
    assert (table["9783999990118"]["BISAC"], table["9783999990118"]["Licence_Type"], table["9783999990118"]["Pagination"]) == ("LAN009000", "CC-BY", "412")
    assert table["9783999990712"]["Licence_Type"] == "CC-BY-NC-ND"
    assert table["9783999990118"]["Description"].startswith("Toyish is an invented language")


def test_ku_csv_warns_when_there_are_more_creators_than_columns(records):
    crowd = dataclasses.replace(records[0], creators=tuple(Creator("A", f"Name{n}") for n in range(11)))
    with pytest.warns(UserWarning, match="only the first 9 of 11"):
        row = csv_row(crowd)
    assert "Name8" in row and "Name9" not in row


# --- catalog table ---------------------------------------------------------------------------


def read_tsv(path):
    with open(path, encoding="utf-8", newline="") as tsv:
        rows = list(csv.reader(tsv, delimiter="\t"))
    return rows[0], [dict(zip(rows[0], row)) for row in rows[1:]]


def test_catalog_table(records, tmp_path):
    assert write_catalog(records, tmp_path / "catalog.csv") == 8
    heading, rows = read_tsv(tmp_path / "catalog.csv")
    assert heading == "ID DOI edited metalanguage objectlanguage license superseded pages series seriesnumber creators title year isbn superseded_by".split()
    table = {row["ID"]: row for row in rows}
    assert table["9005"]["superseded"] == "True" and table["9006"]["superseded"] == "False"
    assert table["9005"]["superseded_by"] == "9006" and table["9006"]["superseded_by"] == ""  # the new edition is named
    assert (table["9004"]["metalanguage"], table["9001"]["objectlanguage"], table["9007"]["license"]) == ("deu", "toyi1234", "CC-BY-NC-ND 4.0")
    assert (table["9002"]["edited"], table["9001"]["edited"]) == ("editor", "author")
    assert table["9003"]["creators"] == "Müller, Jürgen & O'Brien, Zoë & Żółć, Łukasz"
    assert table["9002"]["title"] == 'The "Toy" volume' and table["9002"]["isbn"] == "9783999990217"
    assert table["9003"]["pages"] == "" and table["9001"]["pages"] == "412"


def test_catalog_table_includes_books_without_digital_isbn(records, tmp_path):
    without = dataclasses.replace(records[0], isbn_digital="")
    assert write_catalog([without], tmp_path / "catalog.csv") == 1


def test_catalog_table_with_chapters(records, tmp_path):
    assert write_catalog(records, tmp_path / "chapters.csv", chapters=True) == 8 + 6
    heading, rows = read_tsv(tmp_path / "chapters.csv")
    assert heading[-3:] == ["institution", "chapter_author", "chapter_title"]
    chapter_rows = [row for row in rows if row["edited"] == "chapter"]
    assert [(row["chapter_author"], row["chapter_title"]) for row in chapter_rows][2:4] == [
        ("Dave Chapter", 'Quoting "quotes"'),
        ("Eva Chapter", "Ünïcödé in the <wild>"),
    ]
    assert {row["ID"] for row in chapter_rows} == {"9002"}
    assert [row["edited"] for row in rows if row["ID"] == "9002"][-1] == "editor"


# --- ONIX ------------------------------------------------------------------------------------

ROLE = {"author": "A01", "editor": "B01"}


def strip_namespaces(root: ET.Element) -> ET.Element:
    """The tree with the namespace removed from the tags, so that the tests can write plain paths"""
    for element in root.iter():
        element.tag = element.tag.rpartition("}")[2]
    return root


def parse_onix(path: Path) -> ET.Element:
    return strip_namespaces(ET.parse(path).getroot())


def parse_directory(directory: Path) -> dict[str, ET.Element]:
    return {path.stem: parse_onix(path) for path in sorted(directory.glob("*.xml"))}


def texts(root, path):
    return [element.text for element in root.findall(path)]


def reference_checks(roots, records, product="Product"):
    """What ONIX 3.0 (ProQuest, Scopus) and ONIX 2.1 (ProQuest) files have in common"""
    for record in records:
        root = roots[record.isbn_digital]
        assert texts(root, f"./{product}/ProductIdentifier/IDValue") == [record.isbn_digital, record.doi]
        assert texts(root, f"./{product}//Contributor/ContributorRole") == [ROLE[c.role] for c in record.creators]
        assert texts(root, f"./{product}//Contributor/KeyNames") == [c.last_name for c in record.creators]
        assert texts(root, f"./{product}//Contributor/PersonNameInverted") == [c.inverted for c in record.creators]
        assert texts(root, f"./{product}//Contributor/BiographicalNote") == [c.biosketch for c in record.creators if c.biosketch]
        assert texts(root, f"./{product}//Language/LanguageCode") == [record.language_2b]
        assert texts(root, f"./{product}//TitleText")[-1] == record.title
        assert texts(root, f"./{product}//Subtitle") == ([record.subtitle] if record.subtitle else [])


def test_proquest_onix30(records, tmp_path):
    written = write_proquest(records, tmp_path / "pq", "3.0", sent=SENT)
    assert len(written) == 8
    roots = parse_directory(tmp_path / "pq")
    assert set(roots) == {record.isbn_digital for record in records}
    reference_checks(roots, records)
    root = roots["9783999990415"]
    assert root.tag == "ONIXMessage" and root.get("release") == "3.0"
    assert root.findtext("./Header/Addressee/AddresseeName") == "ProQuest"
    assert root.findtext("./Header/SentDateTime") == "20260102"
    assert root.findtext("./Product/RecordReference") == "langsci-press.org/9004"
    assert texts(root, "./Product//LanguageCode") == ["ger"]  # the metalanguage of the German book
    assert root.findtext("./Product//Collection/CollectionIdentifier/IDValue") == "2364-6209"
    assert root.findtext("./Product//CollectionSequenceNumber") == "95"
    assert root.findtext("./Product//Extent/ExtentValue") == "288"
    assert root.findtext("./Product//PublishingDate/Date") == "20200909"
    assert texts(root, "./Product//RelatedProduct/ProductIdentifier/IDValue") == ["9783999990439", "9783999990422"]
    assert root.findtext("./Product//EpubLicenseExpressionLink") == "https://creativecommons.org/licenses/by/4.0"
    assert roots["9783999990712"].findtext("./Product//EpubLicenseExpressionLink") == "https://creativecommons.org/licenses/by-nc-nd/4.0"
    assert "CC-BY-NC-ND 4.0" in roots["9783999990712"].findtext("./Product//CollateralDetail/TextContent[2]/Text")
    assert roots["9783999990118"].findtext("./Product//Language/LanguageCode") == "eng"
    assert roots["9783999990514"].findtext("./Product//TitleText") != ""  # the superseded edition is exported
    # no pages known: no Extent; no hardcover: only the softcover as related product
    assert roots["9783999990316"].find("./Product//Extent") is None
    assert texts(roots["9783999990811"], "./Product//RelatedProduct/ProductForm") == ["BC"]
    raw = (tmp_path / "pq" / "9783999990415.xml").read_bytes()
    assert b'<ONIXMessage release="3.0" xmlns="http://ns.editeur.org/onix/3.0/reference">' in raw  # the XSD needs the namespace
    assert root.findtext("./Header/Sender/SenderIdentifier/IDValue") == "978-3-98554"
    assert root.findtext("./Product/RecordSourceName") == "Language Science Press"


def test_special_characters_are_escaped_and_round_trip(records, tmp_path):
    write_proquest(records, tmp_path / "pq", "3.0", sent=SENT)
    raw = (tmp_path / "pq" / "9783999990217.xml").read_bytes()
    assert b"Papers on &lt;quotation&gt; &amp; 'apostrophes'" in raw
    assert b"<quotation>" not in raw
    assert 'Müller'.encode() in (tmp_path / "pq" / "9783999990316.xml").read_bytes()
    root = strip_namespaces(ET.fromstring(raw))
    assert texts(root, "./Product//TitleText")[-1] == 'The "Toy" volume'
    assert root.findtext("./Product//Subtitle") == "Papers on <quotation> & 'apostrophes'"
    abstract = root.findtext("./Product/CollateralDetail/TextContent/Text")
    assert abstract == "An edited volume of four invented chapters.\nSecond paragraph after a line break, with an ampersand (&) and a less-than sign (<)."
    root = parse_onix(tmp_path / "pq" / "9783999990316.xml")
    assert texts(root, "./Product//Contributor/PersonName") == ["Jürgen Müller", "Zoë O'Brien", "Łukasz Żółć"]
    assert root.findtext("./Product//Contributor/NameIdentifier/IDValue") == "0000-0002-1825-0097"


def test_proquest_onix21(records, tmp_path):
    write_proquest(records, tmp_path / "pq2", "2.1", sent=SENT)
    roots = parse_directory(tmp_path / "pq2")
    reference_checks(roots, records)
    root = roots["9783999990415"]
    assert root.get("release") == "2.1"
    assert root.findtext("./Header/ToCompany") == "ProQuest" and root.findtext("./Header/SentDate") == "20260102"
    assert root.findtext("./Product/ProductForm") == "DG"
    assert root.findtext("./Product/Language/LanguageCode") == "ger"
    assert root.findtext("./Product/Series/TitleOfSeries") == "Textbooks in Language Sciences"
    assert root.findtext("./Product/Series/NumberWithinSeries") == "95"
    assert root.findtext("./Product/PublicationDate") == "20200909"
    assert root.findtext("./Product/NumberOfPages") == "288"
    assert root.findtext("./Product/BASICMainSubject") == "LAN009000"
    assert b"xmlns" not in (tmp_path / "pq2" / "9783999990415.xml").read_bytes()  # the DTD of 2.1 has no namespace
    assert texts(root, "./Product/CopyrightStatement/CopyrightOwner/PersonName") == ["Heidi Größe"]  # 2.1 needs an owner
    assert texts(root, "./Product/Subject/SubjectSchemeIdentifier") == ["26", "93"]  # WGS and Thema (BISAC is BASICMainSubject)


def test_scopus(records, tmp_path):
    written = write_scopus(records, tmp_path / "scopus", sent=SENT)
    assert len(written) == 8
    roots = parse_directory(tmp_path / "scopus")
    reference_checks(roots, records)
    root = roots["9783999990118"]
    assert root.get("release") == "3.0" and root.findtext("./Header/Addressee/AddresseeName") == "Scopus"


def test_vlb_onix31_short_tags(records, tmp_path):
    written = write_vlb(records, tmp_path / "vlb", sent=SENT)
    assert len(written) == 8
    roots = parse_directory(tmp_path / "vlb")
    for record in records:
        root = roots[record.isbn_digital]
        assert root.tag == "ONIXmessage" and root.get("release") == "3.1"
        assert root.findtext("./product/a001") == str(record.id)
        assert texts(root, "./product/productidentifier/b244") == [record.isbn_digital, record.doi, record.isbn_digital]
        assert texts(root, "./product/descriptivedetail/contributor/b035") == [ROLE[c.role] for c in record.creators]
        assert texts(root, "./product/descriptivedetail/contributor/b040") == [c.last_name for c in record.creators]
        assert texts(root, "./product/descriptivedetail/contributor/b036") == [c.display for c in record.creators]
        assert root.findtext("./product/descriptivedetail/language/b252") == record.language_2b
        assert root.findtext("./product/descriptivedetail/titledetail/titleelement/b203") == record.title
        assert root.findtext("./product/collateraldetail/textcontent/d104") == record.abstract
        assert root.findtext("./product/descriptivedetail/epublicense/epublicenseexpression/x510") == record.license_url
        assert root.findtext("./product/descriptivedetail/epublicense/x511") == f"Creative Commons license {record.license}"
    german = roots["9783999990415"]
    assert german.findtext("./product/collateraldetail/textcontent/d104").startswith("Ein erfundenes Lehrbuch")
    assert german.find("./product/collateraldetail/textcontent/d104").get("language") == "ger"
    assert german.findtext("./product/descriptivedetail/titledetail/titleelement/b029") == "Ärger, Übungen & Öffnungszeiten"
    assert german.findtext("./product/publishingdetail/publishingdate/b306") == "20200909"
    assert german.findtext("./product/descriptivedetail/extent/b219") == "288"
    assert "CC-BY-NC-ND 4.0" in roots["9783999990712"].findtext("./product/collateraldetail/textcontent[2]/d104")
    assert roots["9783999990217"].findtext("./product/descriptivedetail/collection/titledetail/titleelement[2]/x410") == "97"
    assert b'<ONIXmessage release="3.1" xmlns="http://ns.editeur.org/onix/3.1/short">' in (tmp_path / "vlb" / "9783999990415.xml").read_bytes()


def test_records_without_digital_isbn_get_no_onix_file(records, tmp_path):
    without = dataclasses.replace(records[0], isbn_digital="")
    for write in (
        lambda d: write_proquest([without], d),
        lambda d: write_proquest([without], d, "2.1"),
        lambda d: write_scopus([without], d),
        lambda d: write_vlb([without], d),
    ):
        directory = tmp_path / "x"
        assert write(directory) == []
        assert list(directory.glob("*.xml")) == []


def test_year_without_day_is_written_with_year_format(records, tmp_path):
    yearly = dataclasses.replace(records[0], publication_date="")
    write_proquest([yearly], tmp_path / "pq")
    write_vlb([yearly], tmp_path / "vlb")
    pq = parse_onix(tmp_path / "pq" / f"{yearly.isbn_digital}.xml")
    assert pq.find("./Product//PublishingDate/Date").attrib == {"dateformat": "05"} and pq.findtext("./Product//PublishingDate/Date") == "2021"
    write_proquest([yearly], tmp_path / "pq21", "2.1")
    assert parse_onix(tmp_path / "pq21" / f"{yearly.isbn_digital}.xml").find("./Product/PublicationDate").attrib == {}  # 4 digits: a year
    vlb = parse_onix(tmp_path / "vlb" / f"{yearly.isbn_digital}.xml").find("./product/publishingdetail/publishingdate/b306")
    assert (vlb.get("dateformat"), vlb.text) == ("05", "2021")


# --- command line ----------------------------------------------------------------------------


def run_script(name, *args, cwd):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")


@pytest.mark.parametrize(
    "name", ["generate_ebsco", "generate_ku", "generate_proquest", "generate_scopus", "generate_vlb", "generate_catalog", "generate_distributors"]
)
def test_scripts_have_help(name, tmp_path):
    result = run_script(f"{name}.py", "--help", cwd=tmp_path)
    assert result.returncode == 0 and "--source" in result.stdout


def test_scripts_write_their_files_from_the_toy_catalog(tmp_path):
    make_ebsco_template(tmp_path / "template.xlsx")
    source = ["--source", "toy", str(TOY)]
    runs = [
        ("generate_ebsco.py", ["--template", "template.xlsx"]),
        ("generate_ku.py", ["--format", "xlsx", *IDS]),
        ("generate_ku.py", ["--format", "csv", *IDS]),
        ("generate_proquest.py", []),
        ("generate_proquest.py", ["--onix", "2.1"]),
        ("generate_scopus.py", []),
        ("generate_vlb.py", []),
        ("generate_catalog.py", []),
        ("generate_catalog.py", ["--chapters"]),
    ]
    for name, extra in runs:
        result = run_script(name, *extra, *source, cwd=tmp_path)
        assert result.returncode == 0, (name, result.stderr)
    for expected in ("ebsco_langsci.xlsx", "KU_Language_Science_Press.xlsx", "ku.csv", "catalog.csv", "catalog_chapters.csv"):
        assert (tmp_path / expected).stat().st_size > 0
    for directory in ("proquest_onix3", "proquest_onix2", "scopus", "vlb_onix"):
        assert len(parse_directory(tmp_path / directory)) == 8
    assert openpyxl.load_workbook(tmp_path / "ebsco_langsci.xlsx")["eBooks"].max_row == 11
    assert openpyxl.load_workbook(tmp_path / "KU_Language_Science_Press.xlsx")["BookData"].max_row == 9


def test_script_selects_books_by_id_before_or_after_the_source(tmp_path):
    first = run_script("generate_vlb.py", "9003", "--source", "toy", str(TOY), "--outdir", "a", cwd=tmp_path)
    second = run_script("generate_vlb.py", "--source", "toy", str(TOY), "9003", "9001", "--outdir", "b", cwd=tmp_path)
    assert first.returncode == second.returncode == 0
    assert [p.name for p in (tmp_path / "a").iterdir()] == ["9783999990316.xml"]
    assert sorted(p.name for p in (tmp_path / "b").iterdir()) == ["9783999990118.xml", "9783999990316.xml"]
    unknown = run_script("generate_vlb.py", "--source", "toy", str(TOY), "1", cwd=tmp_path)
    assert unknown.returncode != 0 and "no record for the book IDs [1]" in unknown.stderr


def test_script_without_ids_or_file_is_a_usage_error_without_network(tmp_path):
    for args in ([], ["--source", "toy"], ["--source", "bogus"]):
        result = run_script("generate_scopus.py", *args, cwd=tmp_path)
        assert result.returncode == 2 and "usage" in result.stderr


def test_skipped_books_are_reported(records, capsys):
    cli.report_skipped(records, records[1:], "KU")
    assert capsys.readouterr().err == "9001: no digital ISBN, not written to KU\n"


def test_no_warnings_in_normal_runs(records, tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        write_ku_csv(records, tmp_path / "ku.csv")
        write_proquest(records, tmp_path / "pq")


# --- books of a year; the entry script for Scopus, ProQuest and EBSCO ---------------------------


def test_published_year_comes_from_the_date_then_from_the_year(records):
    yearly = dataclasses.replace(records[0], publication_date="", year="2021")
    assert yearly.published_year == 2021
    assert dataclasses.replace(records[0], publication_date="2019-12-31", year="2021").published_year == 2019
    assert dataclasses.replace(records[0], publication_date="", year="Forthcoming").published_year is None
    assert dataclasses.replace(records[0], publication_date="", year="").published_year is None


def test_published_in_selects_one_year(records):
    assert [r.id for r in recordsources.published_in(records, 2022)] == [9002, 9006]
    assert recordsources.published_in(records, "2024")[0].id == 9008
    assert recordsources.published_in(records, 1999) == []


def test_scan_crawler_goes_upwards_and_stops_after_a_run_of_misses(records):
    by_id = {300: records[0], 302: records[1], 303: records[2]}
    asked = []

    def fetch(book_id):
        asked.append(book_id)
        return by_id.get(book_id)

    found = list(recordsources.scan_crawler(300, stop_after=3, fetch=fetch))
    assert found == [records[0], records[1], records[2]]
    assert asked == [300, 301, 302, 303, 304, 305, 306]  # the gap at 301 is not a stop, 304-306 are


def test_crawler_source_without_ids_keeps_the_books_of_the_year(records, monkeypatch, capsys):
    pages = {301: records[1], 302: records[5], 303: records[7]}  # 2022, 2022, 2024
    monkeypatch.setattr(recordsources, "from_crawler", lambda book_id: pages.get(book_id))
    parser = argparse.ArgumentParser()
    cli.add_source_arguments(parser, by_year=True)
    args = parser.parse_args(["--year", "2022", "--first-id", "300", "--catalog", "no/such/catalog.csv"])
    assert [r.id for r in cli.read_records(parser, args, by_year=True)] == [9002, 9006]
    args = parser.parse_args(["--year", "1999", "--first-id", "300", "--catalog", "no/such/catalog.csv"])
    with pytest.raises(SystemExit):
        cli.read_records(parser, args, by_year=True)
    assert "no book published in 1999" in capsys.readouterr().err


def test_explicit_book_ids_ignore_the_year(records, monkeypatch):
    monkeypatch.setattr(recordsources, "from_crawler", lambda book_id: {301: records[7]}.get(book_id))
    parser = argparse.ArgumentParser()
    cli.add_source_arguments(parser, by_year=True)
    args = parser.parse_args(["301", "--year", "1999"])
    assert [r.id for r in cli.read_records(parser, args, by_year=True)] == [9008]


def test_ku_writes_a_csv_of_the_books_of_the_given_year(tmp_path):
    result = run_script("generate_ku.py", "--source", "toy", str(TOY), "--year", "2022", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "ku.csv").exists() and not (tmp_path / "KU_Language_Science_Press.xlsx").exists()
    with open(tmp_path / "ku.csv", newline="", encoding="utf-8") as csvfile:
        rows = list(csv.DictReader(csvfile))
    assert [row["Publication_Date"][:4] for row in rows] == ["2022", "2022"]
    assert [row["Title"] for row in rows] == ['The "Toy" volume', "Syntax of Playland"]


def test_ku_year_defaults_to_the_current_year(tmp_path, records):
    this_year = date.today().year
    catalog = tmp_path / "now.csv"
    rows = list(csv.DictReader(open(TOY, newline="", encoding="utf-8")))
    rows[0]["year"], rows[0]["publication_date"] = str(this_year), f"{this_year}-01-02"
    with open(catalog, "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (tmp_path / "now_creators.csv").write_bytes(Path(str(TOY).replace(".csv", "_creators.csv")).read_bytes())
    result = run_script("generate_ku.py", "--source", "toy", str(catalog), cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "ku.csv written (1 books)" in result.stdout


def test_ku_xlsx_is_still_available_and_year_without_books_is_an_error(tmp_path):
    result = run_script("generate_ku.py", "--format", "xlsx", "--source", "toy", str(TOY), "--year", "2023", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert openpyxl.load_workbook(tmp_path / "KU_Language_Science_Press.xlsx")["BookData"].max_row == 2
    nothing = run_script("generate_ku.py", "--source", "toy", str(TOY), "--year", "1999", cwd=tmp_path)
    assert nothing.returncode == 2 and "no book published in 1999" in nothing.stderr


def test_distributors_script_writes_scopus_proquest_and_ebsco_for_a_year(tmp_path):
    make_ebsco_template(tmp_path / "template.xlsx")
    result = run_script("generate_distributors.py", "--source", "toy", str(TOY), "--year", "2022", "--template", "template.xlsx",
                        "--outdir", "out", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    assert len(parse_directory(out / "scopus")) == 2 and len(parse_directory(out / "proquest_onix3")) == 2
    titles = [row[1] for row in openpyxl.load_workbook(out / "ebsco_langsci.xlsx")["eBooks"].iter_rows(min_row=4, values_only=True)]
    assert titles == ["The \"Toy\" volume: Papers on <quotation> & 'apostrophes'", "Syntax of Playland: Second edition"]


def test_distributors_script_only_and_onix_version(tmp_path):
    result = run_script("generate_distributors.py", "--source", "toy", str(TOY), "--year", "2023", "--only", "proquest", "--onix", "2.1", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert [p.name for p in tmp_path.iterdir()] == ["proquest_onix2"]


def test_distributors_script_reports_a_missing_template_and_still_runs_the_rest(tmp_path):
    result = run_script("generate_distributors.py", "--source", "toy", str(TOY), "--year", "2023", cwd=tmp_path)
    assert result.returncode == 1 and "EBSCO: template EBSCO_MDSS_v19.2_Master.xlsx not found" in result.stderr
    assert (tmp_path / "scopus").is_dir() and (tmp_path / "proquest_onix3").is_dir() and not (tmp_path / "ebsco_langsci.xlsx").exists()


def test_ids_of_a_year_are_read_from_the_catalog_table(records, tmp_path):
    table = tmp_path / "catalog.csv"
    write_catalog(records, table)
    assert recordsources.ids_in_catalog_table(table, 2022) == [9002, 9006]
    assert recordsources.ids_in_catalog_table(table, "2015") == [9005]
    assert recordsources.ids_in_catalog_table(table, 1999) == []
    chapters = tmp_path / "catalog_chapters.csv"
    write_catalog(records, chapters, chapters=True)
    assert recordsources.ids_in_catalog_table(chapters, 2022) == [9002, 9006]  # chapter rows do not repeat the ID


def test_a_table_that_is_not_a_catalog_table_is_refused(tmp_path):
    other = tmp_path / "other.csv"
    other.write_text("a\tb\n1\t2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not a catalog table"):
        recordsources.ids_in_catalog_table(other, 2022)


def test_crawler_year_mode_fetches_only_the_books_the_catalog_table_lists(records, tmp_path, monkeypatch, capsys):
    table = tmp_path / "catalog.csv"
    write_catalog(records, table)
    fetched = []

    def fetch(book_id):
        fetched.append(book_id)
        return {r.id: r for r in records}.get(book_id)

    monkeypatch.setattr(recordsources, "from_crawler", fetch)
    monkeypatch.setattr(recordsources, "scan_crawler", lambda *a, **k: pytest.fail("must not scan"))
    parser = argparse.ArgumentParser()
    cli.add_source_arguments(parser, by_year=True)
    args = parser.parse_args(["--year", "2022", "--catalog", str(table)])
    assert [r.id for r in cli.read_records(parser, args, by_year=True)] == [9002, 9006]
    assert fetched == [9002, 9006]
    args = parser.parse_args(["--year", "1999", "--catalog", str(table)])
    with pytest.raises(SystemExit):
        cli.read_records(parser, args, by_year=True)
    assert "lists no book published in 1999" in capsys.readouterr().err
