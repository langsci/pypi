"""Constants and helpers shared by the distributor exports."""

import xml.etree.ElementTree as ET
from collections.abc import Iterable

from langsci.catalog.record import BookRecord

PUBLISHER = "Language Science Press"
PLACE_OF_PUBLICATION = "Berlin"
COUNTRY_OF_PUBLICATION = "DE"
WEBSITE = "https://www.langsci-press.org"
CONTACT_NAME = "Sebastian Nordhoff"
CONTACT_EMAIL = "support@langsci-press.org"
PUBLISHER_ISBN_PREFIX = "978-3-98554"  # the ONIX sender / publisher ID of Language Science Press at ProQuest

BISAC_LINGUISTICS = "LAN009000"
BISAC_TRANSLATION = "LAN023000"
TRANSLATION_SERIES = "Translation and Multilingual Natural Language Processing"
WGS_LINGUISTICS = "9561"  # Warengruppen-Systematik of the German book trade
THEMA_LINGUISTICS = "CF"

ROLE_CODES = {"author": "A01", "editor": "B01"}  # ONIX code list 17


def bisac(record: BookRecord) -> str:
    """The BISAC subject code: linguistics, except for the series on translation and NLP"""
    return BISAC_TRANSLATION if record.series == TRANSLATION_SERIES else BISAC_LINGUISTICS


def onix_date(record: BookRecord) -> tuple[str, str]:
    """(ONIX date format code, date): YYYYMMDD (format 00) if the day is known, else the year (format 05)"""
    digits = record.publication_date.replace("-", "")
    if len(digits) == 8 and digits.isdigit():
        return "00", digits
    return "05", record.year


def with_digital_isbn(records: Iterable[BookRecord]) -> list[BookRecord]:
    """The records an export can use: the digital ISBN is the identifier of every distributor format"""
    return [record for record in records if record.isbn_digital]


def serialize(root: ET.Element) -> bytes:
    """An XML document with declaration, UTF-8, indented"""
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def child(parent: ET.Element, tag: str, text: str | None = None, **attributes: str) -> ET.Element:
    """Append `<tag attributes>text</tag>` to parent; the text is escaped by the serializer"""
    element = ET.SubElement(parent, tag, attributes)
    if text is not None:
        element.text = text
    return element
