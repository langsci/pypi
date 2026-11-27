"""VLB (Verzeichnis lieferbarer Bücher): one ONIX 3.1 file per book, short tag names.

The profile follows `vlb-onix-langsci.xml` of the old export directory, which the press submitted to the VLB, including
its quirks: the product form is BB (hardback, 18 x 24.5 cm) while the identifiers are the DIGITAL ISBN (the same ISBN as
GTIN-13 and as ISBN-13), the series number is a second title element, the audience is the text "Wissenschaft".
Changes against the old generator: each contributor gets the role of the creator (A01 author, B01 editor; the old
generator wrote A01 for editors too), the blurb is marked with the language of the book, the series number is only written
when known, the message has the namespace of ONIX 3.1 short and only elements of the schema (the license is an
`epublicense` with a name, the free-of-charge marker is `j192`, the open access statement is plain text).
"""

from datetime import date
from pathlib import Path

from langsci.catalog.export.common import CONTACT_NAME, COUNTRY_OF_PUBLICATION, PLACE_OF_PUBLICATION, THEMA_LINGUISTICS
from langsci.catalog.export.onix import write_onix
from langsci.catalog.export.onixparts import ProductContact, Profile, SubjectScheme
from langsci.catalog.export.onixtags import SHORT
from langsci.catalog.record import BookRecord

VLB_EMAIL = "sebastian.nordhoff@langsci-press.org"
VLB_ID = ("05", "5295526")  # the VLB number of the press (code list 44: 05 German ISBN agency), publisher and supplier identifier

VLB = Profile(
    release="3.1",
    dialect=SHORT,
    sender_email=VLB_EMAIL,
    record_reference_prefix="",
    datestamp=True,
    identifiers=(("03", "isbn_digital"), ("06", "doi"), ("15", "isbn_digital")),  # GTIN-13, DOI, ISBN-13
    product_form="BB",
    product_form_detail="",
    measures=(("01", "18", "cm"), ("02", "24.5", "cm")),
    series_issn=False,
    series_number_in_title=True,
    orcid=False,
    subjects=(
        SubjectScheme("26", "1560", "2.0", "Hardcover, Softcover / Sprachwissenschaft, Literaturwissenschaft"),
        SubjectScheme("93", THEMA_LINGUISTICS, "1.6", "Sprachwissenschaft, Linguistik", source="Publisher"),
    ),
    audience_code="",
    audience_description="Wissenschaft",
    open_access_text="Der Titel ist Open Access unter der Creative Commons Lizenz {license} lizensiert",
    cover=False,
    imprint=False,
    publisher_website=False,
    publisher_id=VLB_ID,
    product_contact=ProductContact(
        "10", "LangSci Press gUG", CONTACT_NAME, VLB_EMAIL, "Bänschstr. 29", PLACE_OF_PUBLICATION, "10247", COUNTRY_OF_PUBLICATION
    ),  # role 10: the product safety contact (GPSR)
    copyright=False,
    related_print=False,
)


def write_vlb(records, directory: str | Path, sent: date | None = None) -> list[BookRecord]:
    """Write `<digital ISBN>.xml` per book into `directory`; returns the books written"""
    return write_onix(records, directory, VLB, sent)
