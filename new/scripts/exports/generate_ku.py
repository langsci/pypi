"""Metadata for Knowledge Unlatched (KU): xlsx book data sheet (default) or the older csv format.

    generate_ku.py 522 514 562                     xlsx for these books, from langsci-press.org
    generate_ku.py --format csv 522 514 562        csv for these books
    generate_ku.py --source toy catalog.csv        all books of a CSV catalog

Writes KU_Language_Science_Press.xlsx or ku.csv into the current directory. "Link to download title" is only filled when
the source knows the PDF URL (CSV catalogs do, the crawler does not).
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.ku import write_ku_csv, write_ku_xlsx


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate the KU metadata sheet (xlsx) or csv from the book data")
    cli.add_source_arguments(parser)
    parser.add_argument("--format", choices=("xlsx", "csv"), default="xlsx", help="default: %(default)s")
    parser.add_argument("--collection", help='value of the column "Collection name" (default: "Language Science Press <this year>")')
    parser.add_argument("--out", help="output file (default: KU_Language_Science_Press.xlsx or ku.csv)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args)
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
