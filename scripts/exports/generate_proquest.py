"""ONIX files for ProQuest, one per book (named after the digital ISBN).

    generate_proquest.py 16 17                       ONIX 3.0 into proquest_onix3/
    generate_proquest.py --onix 2.1 16 17            ONIX 2.1 into proquest_onix2/
    generate_proquest.py --source toy catalog.csv    all books of a CSV catalog

Books without a digital ISBN are skipped.
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.proquest import write_proquest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate ONIX files for ProQuest from the book data")
    cli.add_source_arguments(parser)
    parser.add_argument("--onix", choices=("3.0", "2.1"), default="3.0", help="ONIX version (default: %(default)s)")
    parser.add_argument("--outdir", help="output directory (default: proquest_onix3 or proquest_onix2)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args)
    outdir = args.outdir or ("proquest_onix3" if args.onix == "3.0" else "proquest_onix2")
    written = write_proquest(records, outdir, args.onix)
    cli.report_skipped(records, written, "ProQuest")
    print(f"{len(written)} ONIX {args.onix} files written to {outdir}/")


if __name__ == "__main__":
    main()
