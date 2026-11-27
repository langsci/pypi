"""ONIX 3.1 files (short tags) for the VLB, one per book (named after the digital ISBN).

    generate_vlb.py 16 17                          files in vlb_onix/
    generate_vlb.py --source toy catalog.csv       all books of a CSV catalog

Books without a digital ISBN are skipped.
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.vlb import write_vlb


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate ONIX files for the VLB from the book data")
    cli.add_source_arguments(parser)
    parser.add_argument("--outdir", default="vlb_onix", help="output directory (default: %(default)s)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args)
    written = write_vlb(records, args.outdir)
    cli.report_skipped(records, written, "VLB")
    print(f"{len(written)} ONIX files written to {args.outdir}/")


if __name__ == "__main__":
    main()
