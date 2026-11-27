"""The two sources of `BookRecord`s: the langsci-press.org crawler and plain CSV files.

`from_crawler` is a thin adapter over `langscipressorg_webcrawler`; per-book data that is not on the website
(metalanguage, object language, license, editions) comes from `langsci.catalog.books`.

`read_csv(books.csv)` reads three UTF-8 CSV files (header row, one record per row): the books file itself, and
next to it `<stem>_creators.csv` (required) and `<stem>_chapters.csv` (optional). It is the data source of
the tests (invented books) and can be used for books that are not on the website.

books file, one row per book; empty cells mean "not known" or the default:
    id title subtitle year publication_date edition isbn_digital isbn_softcover isbn_hardcover doi series
    series_number series_issn pages abstract pdf_url metalanguage object_language license superseded superseded_by
`superseded` is "yes" or empty; `object_language` is a glottocode.
creators file, in the order of the title page:  book_id role first_name last_name biosketch orcid
chapters file:  book_id title authors  (several authors separated by "; ")
"""

import csv
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

from langsci.catalog import langscipressorg_webcrawler as crawler
from langsci.catalog.books import book as book_data
from langsci.catalog.catalogmetadata import SERIES
from langsci.catalog.record import (
    AUTHOR,
    DEFAULT_LICENSE,
    DEFAULT_METALANGUAGE,
    EDITOR,
    BookRecord,
    Chapter,
    Creator,
)

BOOK_COLUMNS = (
    "id title subtitle year publication_date edition isbn_digital isbn_softcover isbn_hardcover doi series "
    "series_number series_issn pages abstract pdf_url metalanguage object_language license superseded superseded_by"
).split()
CREATOR_COLUMNS = "book_id role first_name last_name biosketch orcid".split()
CHAPTER_COLUMNS = "book_id title authors".split()


def _creators_from_citation(text: str, role: str) -> tuple[Creator, ...]:
    """Fallback when the page has no biographies: "Doe, Jane, Roe, Richard & Poe, Edgar" (last name, first name pairs)"""
    parts = [part.strip() for part in re.split(r",|&", text.replace("\xa0", " ")) if part.strip()]
    return tuple(
        Creator(first_name=parts[i + 1] if i + 1 < len(parts) else "", last_name=parts[i], role=role)
        for i in range(0, len(parts), 2)
    )


def _chapters(soup) -> tuple[Chapter, ...]:
    found = crawler.get_chapters(soup)
    entries = found.values() if isinstance(found, dict) else found
    chapters = []
    for entry in entries:  # the crawler lists each chapter under its label and under its number
        chapter = Chapter(entry["title"], tuple(a.strip() for a in re.split(r",|;|&| and ", entry["authors"]) if a.strip()))
        if chapter not in chapters:
            chapters.append(chapter)
    return tuple(chapters)


def from_soup(book_id: int | str, soup) -> BookRecord | None:
    """The record of a parsed book page of langsci-press.org; None if the page has no usable citation"""
    cite = crawler.get_citeinfo(soup)
    if cite is None:
        return None
    book_id = int(book_id)
    data = book_data(book_id)
    title, subtitle = crawler.get_title_subtitle(cite)
    role = EDITOR if cite["ed"] else AUTHOR
    try:
        biosketches = crawler.get_biosketches(soup)
    except AttributeError:  # no biography block on the page
        biosketches = []
    if biosketches:
        creators = tuple(
            Creator(first_name=first, last_name=last, role=role, biosketch=sketch)
            for first, last, sketch in crawler.biosketches2names(biosketches)
        )
    else:
        creators = _creators_from_citation(cite["creators"], role)
    isbns = crawler.get_ISBNs(soup)
    publication_date = crawler.get_publication_date(soup) or ""
    year = cite["year"].strip()
    if not year.isdigit():  # "Forthcoming"
        year = publication_date[:4]
    series = (cite["series"] or "").strip()
    return BookRecord(
        id=book_id,
        title=title,
        subtitle=subtitle,
        creators=creators,
        year=year,
        publication_date=publication_date,
        isbn_digital=isbns.get("digital", ""),
        isbn_softcover=isbns.get("softcover", ""),
        isbn_hardcover=isbns.get("hardcover", ""),
        doi=cite["doi"] or "",
        series=series,
        series_number=(cite["seriesnumber"] or "").strip(),
        series_issn=SERIES.get(series, ""),
        abstract=crawler.get_blurb(soup) or "",
        chapters=_chapters(soup),
        metalanguage=data.metalanguage,
        object_language=data.object_language.glottocode if data.object_language else "",
        license=data.license,
        superseded=data.superseded,
        superseded_by=data.superseded_by,
    )


def from_crawler(book_id: int | str) -> BookRecord | None:
    """Fetch the book page from langsci-press.org and make the record; None if there is no such (usable) book.

    The page does not give the number of pages, the PDF URL, the edition number or the ORCIDs: those stay empty."""
    soup = crawler.get_soup(book_id)
    if soup is None:
        return None
    return from_soup(book_id, soup)


def scan_crawler(first_id: int, stop_after: int = 30, fetch=None) -> Iterator[BookRecord]:
    """The records of the books of langsci-press.org with ID `first_id` and above, in ID order.

    There is no list of the books, so the IDs are tried one after the other; the scan ends after `stop_after` IDs in a
    row without a usable book page. `fetch` (default: `from_crawler`) makes the record of one ID."""
    fetch = fetch or from_crawler
    misses = 0
    book_id = first_id
    while misses < stop_after:
        record = fetch(book_id)
        if record is None:
            misses += 1
        else:
            misses = 0
            yield record
        book_id += 1


def published_in(records: Iterable[BookRecord], year: int | str) -> list[BookRecord]:
    """The records published in the given year (publication date, else the year of the citation)"""
    return [record for record in records if record.published_year == int(year)]


def ids_in_catalog_table(path: str | Path, year: int | str) -> list[int]:
    """The IDs of the books of the given year in a table written by `generate_catalog.py` (tab separated, columns `ID`,
    `edited` and `year`; chapter rows are ignored). The year is the one of the citation, as in the table."""
    ids: list[int] = []
    with open(path, encoding="utf-8", newline="") as tsv:
        reader = csv.DictReader(tsv, delimiter="\t")
        if not {"ID", "year"} <= set(reader.fieldnames or []):
            raise ValueError(f"{path}: not a catalog table (columns ID and year expected)")
        for row in reader:
            if row.get("edited") != "chapter" and (row["year"] or "").strip() == str(year) and int(row["ID"]) not in ids:
                ids.append(int(row["ID"]))
    return ids


def _read_rows(path: Path, columns: list[str]) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        if reader.fieldnames != columns:
            raise ValueError(f"{path}: expected the columns {columns}, found {reader.fieldnames}")
        rows = list(reader)
    for number, row in enumerate(rows, start=2):
        if None in row or None in row.values():
            raise ValueError(f"{path}, line {number}: does not have {len(columns)} cells")
    return rows


def _optional_int(text: str) -> int | None:
    return int(text) if text.strip() else None


def read_csv(path: str | Path) -> list[BookRecord]:
    """All records of a CSV catalog (see the module docstring), in the order of the file"""
    path = Path(path)
    creators: dict[int, list[Creator]] = {}
    for row in _read_rows(path.with_name(f"{path.stem}_creators.csv"), CREATOR_COLUMNS):
        creators.setdefault(int(row["book_id"]), []).append(
            Creator(row["first_name"], row["last_name"], row["role"], row["biosketch"], row["orcid"])
        )
    chapters: dict[int, list[Chapter]] = {}
    chapters_path = path.with_name(f"{path.stem}_chapters.csv")
    if chapters_path.exists():
        for row in _read_rows(chapters_path, CHAPTER_COLUMNS):
            authors = tuple(a.strip() for a in row["authors"].split(";") if a.strip())
            chapters.setdefault(int(row["book_id"]), []).append(Chapter(row["title"], authors))
    records = []
    for row in _read_rows(path, BOOK_COLUMNS):
        book_id = int(row["id"])
        records.append(
            BookRecord(
                id=book_id,
                title=row["title"],
                subtitle=row["subtitle"],
                creators=tuple(creators.get(book_id, ())),
                year=row["year"],
                publication_date=row["publication_date"],
                edition=_optional_int(row["edition"]) or 1,
                isbn_digital=row["isbn_digital"],
                isbn_softcover=row["isbn_softcover"],
                isbn_hardcover=row["isbn_hardcover"],
                doi=row["doi"],
                series=row["series"],
                series_number=row["series_number"],
                series_issn=row["series_issn"] or SERIES.get(row["series"], ""),
                pages=_optional_int(row["pages"]),
                abstract=row["abstract"],
                pdf_url=row["pdf_url"],
                chapters=tuple(chapters.get(book_id, ())),
                metalanguage=row["metalanguage"] or DEFAULT_METALANGUAGE,
                object_language=row["object_language"],
                license=row["license"] or DEFAULT_LICENSE,
                superseded=row["superseded"].strip().lower() == "yes" or bool(row["superseded_by"].strip()),
                superseded_by=_optional_int(row["superseded_by"]),
            )
        )
    return records


def select(records: Iterable[BookRecord], book_ids: Iterable[int | str]) -> list[BookRecord]:
    """The records with the given IDs, in the order of the IDs; an ID without record is an error"""
    by_id = {record.id: record for record in records}
    wanted = [int(book_id) for book_id in book_ids]
    missing = [book_id for book_id in wanted if book_id not in by_id]
    if missing:
        raise KeyError(f"no record for the book IDs {missing}")
    return [by_id[book_id] for book_id in wanted]
