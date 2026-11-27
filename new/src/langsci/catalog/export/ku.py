"""Knowledge Unlatched (KU): the book data sheet (xlsx) and the older csv submission format.

xlsx: sheet "BookData", one row per book, the columns of the KU template. The row "Type of Document" is always
"Book" (chapters are not exported). Authors and editors are written as "Last, First (ORCID)" separated by ";",
as the heading of the column asks.

"Link to download title" is the PDF URL of the record (`BookRecord.pdf_url`); it is empty when the source does not have it
(the crawler source does not). The earlier generator called a function that no longer exists for it.
"""

import csv
import warnings
from datetime import date
from pathlib import Path

import openpyxl

from langsci.catalog.export.common import PLACE_OF_PUBLICATION, PUBLISHER, THEMA_LINGUISTICS, bisac, with_digital_isbn
from langsci.catalog.record import BookRecord, Creator

SHEET = "BookData"
XLSX_HEADINGS = [
    "Type of Document (Book or Chapter)",
    "Book Title",
    "Book Subtitle",
    "Chapter Title",
    "Authors - separate with ; - ORCID between ()",
    "Editors  - separate with ; - ORCID between ()",
    "Other Contributors  - separate with ; - ORCID between ()",
    "Thema classification - separate with ;",
    "Keywords (English)",
    "Publisher",
    "Year of publication (YYYY format)",
    "Place of publication",
    "Primary ISBN",
    "Other ISBNs - separate with ;",
    "DOI",
    "Imprint",
    "Series title",
    "Series number",
    "Series ISSN",
    "Abstract (English)",
    "Language(s) of the publication - separate with ; - based on ISO 639-2B",
    "Number of Pages",
    "Licence",
    "Link to web shop",
    "Link to download title",
    "Link to cover file",
    "Funder name",
    "Funding program name",
    "Funding project name",
    "Funding: project acronym",
    "Funding: grant number",
    "Funding: jurisdiction",
    "Collection name",
]

CSV_MAX_CREATORS = 9
_CSV_CREATOR_FIELDS = ("Role", "First_Name", "Last_Name", "Affiliation", "ORCID")  # creators 4-9 have no ORCID column
CSV_HEADINGS = (
    ["Print_ISBN", "Title", "Subtitle", "Series_Title"]
    + [
        f"Creator_{number}_{field}"
        for number in range(1, CSV_MAX_CREATORS + 1)
        for field in _CSV_CREATOR_FIELDS
        if not (field == "ORCID" and number > 3)
    ]
    + "FUNDER_ID FUNDER_NAME PROGRAM_NAME PROJECT_NAME PROJECT_ACRONNYM GRANT_NUMBER Description PRINT_BINDING "
    "EUR_Hardback_Price USD_Hardback_Price EUR_Paperback USD_Paperback_Price Publisher_Name Publication_Date "
    "Place_of_Publication Licence_Boolean Licence_Type Primary_Subject BISAC BIC Manual_Keywords Level DOI Pagination "
    "OA_ISBN".split()
)


def default_collection(today: date | None = None) -> str:
    return f"{PUBLISHER} {(today or date.today()).year}"


def _names(creators: list[Creator]) -> str:
    return "; ".join(creator.inverted + (f" ({creator.orcid})" if creator.orcid else "") for creator in creators)


def xlsx_row(record: BookRecord, collection: str) -> list[str | int]:
    """The values of one row in the order of XLSX_HEADINGS"""
    values = dict.fromkeys(XLSX_HEADINGS, "")
    authors = [creator for creator in record.creators if creator.role == "author"]
    editors = [creator for creator in record.creators if creator.role == "editor"]
    values.update(
        {
            XLSX_HEADINGS[0]: "Book",
            "Book Title": record.title,
            "Book Subtitle": record.subtitle,
            XLSX_HEADINGS[4]: _names(authors),
            XLSX_HEADINGS[5]: _names(editors),
            XLSX_HEADINGS[7]: THEMA_LINGUISTICS,
            "Keywords (English)": "Linguistics",
            "Publisher": PUBLISHER,
            XLSX_HEADINGS[10]: record.year,
            "Place of publication": PLACE_OF_PUBLICATION,
            "Primary ISBN": record.isbn_digital,
            XLSX_HEADINGS[13]: "; ".join(record.print_isbns),
            "DOI": record.doi,
            "Imprint": PUBLISHER,
            "Series title": record.series,
            "Series number": record.series_number,
            "Series ISSN": record.series_issn,
            "Abstract (English)": record.abstract,
            XLSX_HEADINGS[20]: record.language_2b,
            "Number of Pages": "" if record.pages is None else record.pages,
            "Licence": record.license,
            "Link to web shop": record.shop_url,
            "Link to download title": record.pdf_url,
            "Link to cover file": record.cover_url,
            "Collection name": collection,
        }
    )
    return [values[heading] for heading in XLSX_HEADINGS]


def write_ku_xlsx(records, out: str | Path, collection: str | None = None) -> list[BookRecord]:
    """Write the sheet to `out`; returns the books written (those with a digital ISBN, KU's primary ISBN)"""
    collection = default_collection() if collection is None else collection
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = SHEET
    sheet.append(XLSX_HEADINGS)
    written = with_digital_isbn(records)
    for record in written:
        sheet.append(xlsx_row(record, collection))
    workbook.save(out)
    return written


def csv_row(record: BookRecord) -> list[str]:
    """The values of one row in the order of CSV_HEADINGS"""
    values = dict.fromkeys(CSV_HEADINGS, "")
    if len(record.creators) > CSV_MAX_CREATORS:
        warnings.warn(f"book {record.id}: only the first {CSV_MAX_CREATORS} of {len(record.creators)} creators fit the KU csv")
    for number, creator in enumerate(record.creators[:CSV_MAX_CREATORS], start=1):
        values[f"Creator_{number}_Role"] = creator.role
        values[f"Creator_{number}_First_Name"] = creator.first_name
        values[f"Creator_{number}_Last_Name"] = creator.last_name
        if number <= 3:
            values[f"Creator_{number}_ORCID"] = creator.orcid
    hardback = bool(record.isbn_hardcover)
    values.update(
        Print_ISBN=record.isbn_hardcover or record.isbn_softcover,
        Title=record.title,
        Subtitle=record.subtitle,
        Series_Title=record.series,
        Description=record.abstract,
        PRINT_BINDING="Hardback" if hardback else "Paperback",
        Publisher_Name=PUBLISHER,
        Publication_Date=record.publication_date,
        Place_of_Publication=PLACE_OF_PUBLICATION,
        Licence_Boolean="True",
        Licence_Type=record.license_code,
        Primary_Subject="Linguistics",
        BISAC=bisac(record),
        Level="Both",
        DOI=record.doi,
        Pagination="" if record.pages is None else str(record.pages),
        OA_ISBN=record.isbn_digital,
    )
    return [values[heading] for heading in CSV_HEADINGS]


def write_ku_csv(records, out: str | Path) -> list[BookRecord]:
    """Write the csv to `out`; returns the books written (all of them: the digital ISBN is optional here)"""
    written = list(records)
    with open(out, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(CSV_HEADINGS)
        writer.writerows(csv_row(record) for record in written)
    return written
