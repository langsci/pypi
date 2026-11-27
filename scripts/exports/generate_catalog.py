"""Tab-separated table of the Language Science Press catalog (one row per book).

    generate_catalog.py                              books 16-649 from langsci-press.org
    generate_catalog.py --chapters 16 17             with one row per chapter author of the edited volumes
    generate_catalog.py --source toy catalog.csv     books of a CSV catalog

Writes catalog.csv (catalog_chapters.csv with --chapters) into the current directory.
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.catalog import write_catalog


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate tabular data for the langsci catalog")
    cli.add_source_arguments(parser)
    parser.add_argument("--chapters", action="store_true", help="generate catalog entries for chapters as well")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args, default_ids=range(16, 650))
    out = "catalog_chapters.csv" if args.chapters else "catalog.csv"
    count = write_catalog(records, out, args.chapters)
    print(f"{out} written ({count} rows)")


if __name__ == "__main__":
    main()
