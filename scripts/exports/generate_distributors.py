"""Scopus, ProQuest and EBSCO metadata in one go, for the books published in a year (default: this year).

    generate_distributors.py                          all books published in the current year
    generate_distributors.py --year 2025              the same for another year (typically the previous one)
    generate_distributors.py 522 514 562              these books, whatever their year
    generate_distributors.py --only scopus ebsco      only some of the three
    generate_distributors.py --source toy catalog.csv --year 2023     the books of a CSV catalog

Writes, below --outdir (default: the current directory), exactly what `generate_scopus.py`, `generate_proquest.py` and
`generate_ebsco.py` write: scopus/ (ONIX files), proquest_onix3/ (or proquest_onix2/ with --onix 2.1) and ebsco_langsci.xlsx
(needs the EBSCO template, --template). The books are selected like in `generate_ku.py`. A missing EBSCO template is
reported, the other two steps still run, and the exit status is then 1.
"""

import argparse
import sys
from pathlib import Path

from langsci.catalog.export import cli
from langsci.catalog.export.ebsco import write_ebsco
from langsci.catalog.export.proquest import write_proquest
from langsci.catalog.export.scopus import write_scopus

TARGETS = ("scopus", "proquest", "ebsco")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate the Scopus, ProQuest and EBSCO metadata for the books of a year")
    cli.add_source_arguments(parser, by_year=True)
    parser.add_argument("--only", nargs="+", choices=TARGETS, metavar="TARGET", help=f"some of {', '.join(TARGETS)} (default: all)")
    parser.add_argument("--outdir", type=Path, default=Path("."), help="directory for the results (default: the current directory)")
    parser.add_argument("--onix", choices=("3.0", "2.1"), default="3.0", help="ProQuest: ONIX version (default: %(default)s)")
    parser.add_argument("--template", default="EBSCO_MDSS_v19.2_Master.xlsx", help="EBSCO template (default: %(default)s)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args, by_year=True)
    targets = args.only or TARGETS
    args.outdir.mkdir(parents=True, exist_ok=True)

    failed = []
    if "scopus" in targets:
        written = write_scopus(records, args.outdir / "scopus")
        cli.report_skipped(records, written, "Scopus")
        print(f"Scopus: {len(written)} ONIX files in {args.outdir / 'scopus'}/")
    if "proquest" in targets:
        directory = args.outdir / ("proquest_onix3" if args.onix == "3.0" else "proquest_onix2")
        written = write_proquest(records, directory, args.onix)
        cli.report_skipped(records, written, "ProQuest")
        print(f"ProQuest: {len(written)} ONIX {args.onix} files in {directory}/")
    if "ebsco" in targets:
        if not Path(args.template).is_file():
            print(f"EBSCO: template {args.template} not found (--template), skipped", file=sys.stderr)
            failed.append("ebsco")
        else:
            out = args.outdir / "ebsco_langsci.xlsx"
            written = write_ebsco(records, args.template, out)
            cli.report_skipped(records, written, "EBSCO")
            print(f"EBSCO: {out} ({len(written)} books)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
