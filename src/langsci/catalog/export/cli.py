"""The command line parts shared by the scripts in `scripts/exports/`: where the records come from.

    generate_ku.py 16 17 18                      records of the books 16, 17, 18, fetched from langsci-press.org
    generate_ku.py --source crawler 16 17        the same
    generate_ku.py --source toy catalog.csv      all records of a CSV catalog (see `langsci.catalog.recordsources`)
    generate_ku.py --source csv catalog.csv 16   only book 16 of a CSV catalog
"""

import argparse
import sys
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from langsci.catalog import recordsources
from langsci.catalog.record import BookRecord

SOURCES = ("crawler", "toy", "csv")


def add_source_arguments(parser: argparse.ArgumentParser, by_year: bool = False) -> None:
    parser.add_argument("ids", nargs="*", type=int, metavar="BOOK_ID", help="book IDs of langsci-press.org"
                        + (" (default: all books published in YEAR)" if by_year else ""))
    parser.add_argument(
        "--source",
        nargs="+",
        default=["crawler"],
        metavar=("{crawler,toy,csv}", "FILE"),
        help="crawler (default): fetch the book pages; toy FILE or csv FILE: read a CSV catalog "
        "(FILE_creators.csv and FILE_chapters.csv next to it). Book IDs may follow the source.",
    )
    if by_year:
        parser.add_argument("--year", type=int, default=date.today().year, help="year of publication (default: this year, %(default)s)")
        parser.add_argument(
            "--catalog",
            default="catalog.csv",
            help="crawler: the table written by generate_catalog.py; its year column says which books to fetch "
            "(default: %(default)s, if it exists)",
        )
        parser.add_argument(
            "--first-id",
            type=int,
            default=300,
            help="crawler, without a catalog table: the book IDs are tried from this one upwards until 30 in a row do not exist "
            "(default: %(default)s); lower it for books that were published much later than submitted",
        )


def read_records(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
    default_ids: Iterable[int] | None = None,
    by_year: bool = False,
) -> list[BookRecord]:
    """The records selected by `--source` and the book IDs; ends the program with a usage error if they are inconsistent.

    Books that the crawler cannot retrieve are reported and skipped. `default_ids` are used for the crawler when no ID is
    given (the scripts that always covered the whole catalog). With `by_year` (scripts that called
    `add_source_arguments(parser, by_year=True)`) and no book ID, the records are all books published in `args.year`."""
    kind, *rest = args.source
    if kind not in SOURCES:
        parser.error(f"--source must start with one of {SOURCES}, not {kind!r}")
    if kind == "crawler":
        ids = [int(token) for token in rest] + args.ids
        if not ids and by_year:
            return _crawled_in_year(parser, args)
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
    if ids:
        return recordsources.select(records, ids)
    if by_year:
        records = recordsources.published_in(records, args.year)
        if not records:
            parser.error(f"{path} has no book published in {args.year}")
    return records


def _crawled_in_year(parser: argparse.ArgumentParser, args: argparse.Namespace) -> list[BookRecord]:
    """Books of the year from langsci-press.org: the IDs come from the table that `generate_catalog.py` wrote, if there is
    one (fast: only these pages are fetched); otherwise the IDs are tried one after the other (slow)."""
    records = []
    if Path(args.catalog).is_file():
        ids = recordsources.ids_in_catalog_table(args.catalog, args.year)
        if not ids:
            parser.error(f"{args.catalog} lists no book published in {args.year}")
        print(f"{len(ids)} books published in {args.year} according to {args.catalog}")
        for book_id in ids:
            record = recordsources.from_crawler(book_id)
            if record is None:
                print(f"{book_id}: no usable book page, skipped", file=sys.stderr)
            else:
                print(book_id)
                records.append(record)
        return records
    print(
        f"{args.catalog} not found (run generate_catalog.py first to make this faster): "
        f"looking for books published in {args.year}, trying the IDs from {args.first_id} upwards ..."
    )
    for record in recordsources.scan_crawler(args.first_id):
        if record.published_year == args.year:
            print(record.id)
            records.append(record)
    if not records:
        parser.error(f"no book published in {args.year} found (IDs from {args.first_id}; see --first-id)")
    return records


def report_skipped(records: Iterable[BookRecord], written: Iterable[BookRecord], target: str) -> None:
    """Say which books an export could not use (no digital ISBN)"""
    done = {record.id for record in written}
    for record in records:
        if record.id not in done:
            print(f"{record.id}: no digital ISBN, not written to {target}", file=sys.stderr)
