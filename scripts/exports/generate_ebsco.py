"""Fill the EBSCO eBooks metadata template with the books of Language Science Press.

    generate_ebsco.py --template EBSCO_MDSS_v19.2_Master.xlsx            all books 16-499 from langsci-press.org
    generate_ebsco.py --source toy catalog.csv --template TEMPLATE.xlsx   books of a CSV catalog

Writes ebsco_langsci.xlsx into the current directory. Books without a digital ISBN are skipped.
"""

import argparse

from langsci.catalog.export import cli
from langsci.catalog.export.ebsco import write_ebsco
from langsci.catalog.export.pdf import download_pdf


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fill the EBSCO eBooks metadata template (xlsx) from the book data")
    cli.add_source_arguments(parser)
    parser.add_argument("--template", default="EBSCO_MDSS_v19.2_Master.xlsx", help="the EBSCO template (default: %(default)s)")
    parser.add_argument("--out", default="ebsco_langsci.xlsx", help="output file (default: %(default)s)")
    parser.add_argument("--download-pdfs", action="store_true", help="also download the PDFs from langsci-press.org (network)")
    parser.add_argument("--pdf-dir", default="ebscopdfs", help="directory for the PDFs (default: %(default)s)")
    args = parser.parse_args(argv)
    records = cli.read_records(parser, args, default_ids=range(16, 500))
    written = write_ebsco(records, args.template, args.out)
    cli.report_skipped(records, written, "EBSCO")
    if args.download_pdfs:
        for record in written:
            download_pdf(record, args.pdf_dir)
    print(f"{args.out} written ({len(written)} books)")


if __name__ == "__main__":
    main()
