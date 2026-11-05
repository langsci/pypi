"""The command line parts shared by the scripts in `scripts/exports/`: where the records come from.

    generate_ku.py 16 17 18                      records of the books 16, 17, 18, fetched from langsci-press.org
    generate_ku.py --source crawler 16 17        the same
    generate_ku.py --source toy catalog.csv      all records of a CSV catalog (see `langsci.catalog.recordsources`)
    generate_ku.py --source csv catalog.csv 16   only book 16 of a CSV catalog
"""

import argparse
import sys
from collections.abc import Iterable

from langsci.catalog import recordsources
from langsci.catalog.record import BookRecord

SOURCES = ("crawler", "toy", "csv")


def add_source_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("ids", nargs="*", type=int, metavar="BOOK_ID", help="book IDs of langsci-press.org")
    parser.add_argument(
        "--source",
        nargs="+",
        default=["crawler"],
        metavar=("{crawler,toy,csv}", "FILE"),
        help="crawler (default): fetch the book pages; toy FILE or csv FILE: read a CSV catalog "
        "(FILE_creators.csv and FILE_chapters.csv next to it). Book IDs may follow the source.",
    )


def read_records(parser: argparse.ArgumentParser, args: argparse.Namespace, default_ids: Iterable[int] | None = None) -> list[BookRecord]:
    """The records selected by `--source` and the book IDs; ends the program with a usage error if they are inconsistent.

    Books that the crawler cannot retrieve are reported and skipped. `default_ids` are used for the crawler when no ID is
    given (the scripts that always covered the whole catalog)."""
    kind, *rest = args.source
    if kind not in SOURCES:
        parser.error(f"--source must start with one of {SOURCES}, not {kind!r}")
    if kind == "crawler":
        ids = [int(token) for token in rest] + args.ids
        ids = ids or list(default_ids or [])
        if not ids:
            parser.error("give the book IDs")
        records = []
        for book_id in ids:
            record = recordsources.from_crawler(book_id)
            if record is None:
                print(f"{book_id}: no usable book page, skipped", file=sys.stderr)
            else:
                print(book_id)
                records.append(record)
        return records
    if not rest:
        parser.error(f"--source {kind} needs the name of the CSV file")
    path, ids = rest[0], [int(token) for token in rest[1:]] + args.ids
    records = recordsources.read_csv(path)
    return recordsources.select(records, ids) if ids else records


def report_skipped(records: Iterable[BookRecord], written: Iterable[BookRecord], target: str) -> None:
    """Say which books an export could not use (no digital ISBN)"""
    done = {record.id for record in written}
    for record in records:
        if record.id not in done:
            print(f"{record.id}: no digital ISBN, not written to {target}", file=sys.stderr)
