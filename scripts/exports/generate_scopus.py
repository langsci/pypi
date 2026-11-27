"""ONIX 3.0 files for Scopus, one per book (named after the digital ISBN).

    generate_scopus.py 16 17                         files in scopus/
    generate_scopus.py --source toy catalog.csv      all books of a CSV catalog

Books without a digital ISBN are skipped.
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.pdf import download_pdf
from langsci.catalog.export.scopus import write_scopus


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate ONIX files for Scopus from the book data")
    cli.add_source_arguments(parser)
    parser.add_argument("--outdir", default="scopus", help="output directory (default: %(default)s)")
    parser.add_argument("--download-pdfs", action="store_true", help="also download the PDFs from langsci-press.org (network)")
    parser.add_argument("--pdf-dir", default="scopuspdfs", help="directory for the PDFs (default: %(default)s)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args)
    written = write_scopus(records, args.outdir)
    cli.report_skipped(records, written, "Scopus")
    if args.download_pdfs:
        for record in written:
            download_pdf(record, args.pdf_dir)
    print(f"{len(written)} ONIX files written to {args.outdir}/")


if __name__ == "__main__":
    main()
