"""The catalog table: one tab-separated row per book (or, with chapters, per chapter author), for internal use."""

import csv
from pathlib import Path

from langsci.catalog.record import BookRecord

HEADINGS = (
    "ID DOI edited metalanguage objectlanguage license superseded pages series seriesnumber creators title year isbn superseded_by"
).split()
CHAPTER_HEADINGS = ["institution", "chapter_author", "chapter_title"]


def _row(record: BookRecord, kind: str) -> list[str]:
    """`kind` is "editor"/"author" for the book itself or "chapter" for chapter rows"""
    return [
        str(record.id),
        record.doi,
        kind,
        record.metalanguage,
        record.object_language,
        record.license,
        str(record.superseded),
        "" if record.pages is None else str(record.pages),
        record.series,
        record.series_number,
        " & ".join(creator.inverted for creator in record.creators),
        record.title,
        record.year,
        record.isbn_digital,
        "" if record.superseded_by is None else str(record.superseded_by),  # the ID of the new edition
    ]


def catalog_rows(records, chapters: bool = False) -> list[list[str]]:
    """The rows without header. With `chapters`, an edited volume is preceded by one row per chapter author (kind
    "chapter", the chapter columns filled; the institution is not part of the record and stays empty)."""
    rows = []
    for record in records:
        if chapters:
            if record.edited:
                for chapter in record.chapters:
                    for author in chapter.authors:
                        rows.append(_row(record, "chapter") + ["", author, chapter.title])
            rows.append(_row(record, "editor" if record.edited else "author") + ["", "", ""])
        else:
            rows.append(_row(record, "editor" if record.edited else "author"))
    return rows


def write_catalog(records, out: str | Path, chapters: bool = False) -> int:
    """Write the table (tab separated, UTF-8, header row) to `out`; returns the number of data rows"""
    rows = catalog_rows(records, chapters)
    with open(out, "w", newline="", encoding="utf-8") as tsv:
        writer = csv.writer(tsv, delimiter="\t")
        writer.writerow(HEADINGS + (CHAPTER_HEADINGS if chapters else []))
        writer.writerows(rows)
    return len(rows)
