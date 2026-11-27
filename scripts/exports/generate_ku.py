"""Metadata for Knowledge Unlatched (KU): by default a csv of all books published this year.

    generate_ku.py                                 csv (ku.csv) of all books published in the current year
    generate_ku.py --year 2025                     the same for another year (typically the previous one)
    generate_ku.py 522 514 562                     csv of these books, whatever their year
    generate_ku.py --format xlsx --year 2025       the xlsx book data sheet instead of the csv
    generate_ku.py --source toy catalog.csv --year 2023     the books of a CSV catalog published in 2023

Without book IDs the books come from langsci-press.org. Which ones were published in the year is read from the table
written by `generate_catalog.py` (catalog.csv in the current directory, or --catalog FILE; its year column), and only those
pages are fetched. Without such a table the book IDs are tried from --first-id upwards (slow). Writes ku.csv or
KU_Language_Science_Press.xlsx into the current directory. "Link to download title" (xlsx) is only filled when the source
knows the PDF URL (CSV catalogs do, the crawler does not).
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.ku import write_ku_csv, write_ku_xlsx


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate the KU metadata csv (default) or xlsx sheet for the books published in a year, or for given books"
    )
    cli.add_source_arguments(parser, by_year=True)
    parser.add_argument("--format", choices=("csv", "xlsx"), default="csv", help="default: %(default)s")
    parser.add_argument("--collection", help='xlsx: value of the column "Collection name" (default: "Language Science Press <this year>")')
    parser.add_argument("--out", help="output file (default: ku.csv or KU_Language_Science_Press.xlsx)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args, by_year=True)
    if args.format == "csv":
        out = args.out or "ku.csv"
        written = write_ku_csv(records, out)
    else:
        out = args.out or "KU_Language_Science_Press.xlsx"
        written = write_ku_xlsx(records, out, args.collection)
        cli.report_skipped(records, written, "KU")
    print(f"{out} written ({len(written)} books)")


if __name__ == "__main__":
    main()
