"""EBSCO eBooks: fill the EBSCO metadata template (`EBSCO_MDSS_v19.2_Master.xlsx`, sheets "eBooks" and "Languages").

The template is a file from EBSCO and is not part of this package; give its path. Rows 1-3 of the sheet "eBooks"
(machine headings, "REQUIRED/Optional" row, readable headings) are kept, everything below is replaced by one row per book.
openpyxl does not keep the data validation extensions of the template (a warning is printed when it is read).
"""

from pathlib import Path

import openpyxl

from langsci.catalog.export.common import PUBLISHER, bisac, with_digital_isbn
from langsci.catalog.record import BookRecord

SHEET = "eBooks"
FIRST_DATA_ROW = 4
HEADINGS = """publisher ebook_title pdf_isbn epub_isbn tracking_isbn print_isbn pub_prod_id price price_gbp price_eur price_jpy
price_cad price_aud price_nzd discount_code pub_year orig_pub_year author author_nationality electronic_rights
rights_exceptions embargo_date abridged_unabridged description subject language audience author_notes related_products
book_reviews awards marketing_statement notes""".split()


def ebsco_row(record: BookRecord) -> list[str | float]:
    """The values of one row in the order of HEADINGS"""
    values: dict[str, str | float] = {heading: "" for heading in HEADINGS}
    values.update(
        publisher=PUBLISHER,
        ebook_title=record.full_title,
        pdf_isbn=record.isbn_digital,
        print_isbn=", ".join(record.print_isbns),
        pub_prod_id=str(record.id),
        price=0.01,  # EBSCO requires a price; the books are open access
        pub_year=record.year,
        author="; ".join(creator.inverted for creator in record.creators),
        electronic_rights="WORLD",
        description=record.abstract,
        subject=bisac(record),
        language=record.language_2b,
        author_notes="\n".join(creator.biosketch for creator in record.creators if creator.biosketch),
        notes="Open Access",
    )
    return [values[heading] for heading in HEADINGS]


def write_ebsco(records, template: str | Path, out: str | Path) -> list[BookRecord]:
    """Write the template with one row per book to `out`; returns the books written (those with a digital ISBN)"""
    workbook = openpyxl.load_workbook(template)
    sheet = workbook[SHEET]
    found = [cell.value for cell in sheet[1]][: len(HEADINGS)]
    if found != HEADINGS:
        raise ValueError(f"{template}: the first row of the sheet {SHEET!r} is {found}, expected {HEADINGS}")
    if sheet.max_row >= FIRST_DATA_ROW:
        sheet.delete_rows(FIRST_DATA_ROW, sheet.max_row - FIRST_DATA_ROW + 1)
    written = with_digital_isbn(records)
    for row_number, record in enumerate(written, start=FIRST_DATA_ROW):
        for column, value in enumerate(ebsco_row(record), start=1):
            sheet.cell(row=row_number, column=column, value=value)
    workbook.save(out)
    return written
