"""VLB (Verzeichnis lieferbarer Bücher): one ONIX 3.1 file per book, short tag names.

The structure follows `vlb-onix-langsci.xml` of the old export directory, which the press submitted to the VLB, including
its quirks: the product form is BB (hardback, 18 x 24.5 cm) while the identifiers are the DIGITAL ISBN, and the license
elements use reference names inside the short-tag document. Changes against the old generator: each contributor
gets the role of the creator (A01 author, B01 editor; the old generator wrote A01 for editors too), the blurb is marked
with the language of the book, the series number is only written when known.
"""

import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from langsci.catalog.export.common import (
    CONTACT_NAME,
    COUNTRY_OF_PUBLICATION,
    PLACE_OF_PUBLICATION,
    PUBLISHER,
    ROLE_CODES,
    THEMA_LINGUISTICS,
    child,
    onix_date,
)
from langsci.catalog.export.onix import write_onix_files
from langsci.catalog.record import BookRecord

VLB_EMAIL = "sebastian.nordhoff@langsci-press.org"
VLB_ID = "5295526"  # the VLB number of the press, used as publisher and supplier identifier


def build_vlb(record: BookRecord, sent: date | None = None) -> ET.Element:
    """An ONIX 3.1 message (short tags) with one product"""
    sent_text = (sent or date.today()).strftime("%Y%m%d")
    message = ET.Element("ONIXmessage", release="3.1")
    header = child(message, "header")
    sender = child(header, "sender")
    child(sender, "x298", PUBLISHER)
    child(sender, "x299", CONTACT_NAME)
    child(sender, "j272", VLB_EMAIL)
    child(header, "x307", sent_text)

    product = child(message, "product", datestamp=sent_text)
    child(product, "a001", str(record.id))
    child(product, "a002", "03")  # notification type
    for id_type, value in (("03", record.isbn_digital), ("06", record.doi), ("15", record.isbn_digital)):
        if value:
            identifier = child(product, "productidentifier")
            child(identifier, "b221", id_type)
            child(identifier, "b244", value)

    detail = child(product, "descriptivedetail")
    child(detail, "x314", "00")  # single-item product
    child(detail, "b012", "BB")
    for measure_type, value in (("01", "18"), ("02", "24.5")):
        measure = child(detail, "measure")
        child(measure, "x315", measure_type)
        child(measure, "c094", value)
        child(measure, "c095", "cm")
    if record.series:
        collection = child(detail, "collection")
        child(collection, "x329", "10")  # collection is a series
        titledetail = child(collection, "titledetail")
        child(titledetail, "b202", "01")
        element = child(titledetail, "titleelement")
        child(element, "x409", "02")
        child(element, "b203", record.series)
        if record.series_number:
            element = child(titledetail, "titleelement")
            child(element, "x409", "01")
            child(element, "x410", record.series_number)
    titledetail = child(detail, "titledetail")
    child(titledetail, "b202", "01")
    element = child(titledetail, "titleelement")
    child(element, "x409", "01")
    child(element, "b203", record.title)
    if record.subtitle:
        child(element, "b029", record.subtitle)
    for number, creator in enumerate(record.creators, start=1):
        contributor = child(detail, "contributor")
        child(contributor, "b034", str(number))
        child(contributor, "b035", ROLE_CODES[creator.role])
        child(contributor, "b036", creator.display)
        child(contributor, "b037", creator.inverted)
        if creator.first_name:
            child(contributor, "b039", creator.first_name)
        child(contributor, "b040", creator.last_name)
        if creator.biosketch:
            child(contributor, "b044", creator.biosketch)
    child(detail, "b057", str(record.edition))
    language = child(detail, "language")
    child(language, "b253", "01")
    child(language, "b252", record.language_2b)
    if record.pages is not None:
        extent = child(detail, "extent")
        child(extent, "b218", "11")
        child(extent, "b219", str(record.pages))
        child(extent, "b220", "03")
    subject = child(detail, "subject")
    child(subject, "x425")
    child(subject, "b067", "26")  # Warengruppen-Systematik
    child(subject, "b068", "2.0")
    child(subject, "b069", "1560")
    child(subject, "b070", "Hardcover, Softcover / Sprachwissenschaft, Literaturwissenschaft")
    subject = child(detail, "subject", sourcename="Publisher")
    child(subject, "x425")
    child(subject, "b067", "93")  # Thema
    child(subject, "b068", "1.6")
    child(subject, "b069", THEMA_LINGUISTICS)
    child(subject, "b070", "Sprachwissenschaft, Linguistik")
    child(detail, "b207", "Wissenschaft")
    license_ = child(detail, "EpubLicense")
    child(child(license_, "EpubLicenseExpression"), "EpubLicenseExpressionLink", record.license_url)

    collateral = child(product, "collateraldetail")
    if record.abstract:
        text = child(collateral, "textcontent")
        child(text, "x426", "03")  # description
        child(text, "x427", "00")
        child(text, "d104", record.abstract, textformat="06", language=record.language_2b)
    text = child(collateral, "textcontent")
    child(text, "x426", "20")  # open access statement
    child(text, "d103", "06")
    child(text, "d104", f"Der Titel ist Open Access unter der Creative Commons Lizenz {record.license} lizensiert")

    publishing = child(product, "publishingdetail")
    publisher = child(publishing, "publisher")
    child(publisher, "b291", "01")
    identifier = child(publisher, "publisheridentifier")
    child(identifier, "x447", "05")
    child(identifier, "b244", VLB_ID)
    child(publisher, "b081", PUBLISHER)
    child(publishing, "b209", PLACE_OF_PUBLICATION)
    child(publishing, "b083", COUNTRY_OF_PUBLICATION)
    contact = child(publishing, "productcontact")
    child(contact, "x482", "10")
    child(contact, "x484", "LangSci Press gUG")
    child(contact, "x299", CONTACT_NAME)
    child(contact, "j272", VLB_EMAIL)
    child(contact, "x552", "Bänschstr. 29")
    child(contact, "j349", PLACE_OF_PUBLICATION)
    child(contact, "x590", "10247")
    child(contact, "b251", COUNTRY_OF_PUBLICATION)
    child(publishing, "b394", "04")  # active
    date_format, publication_date = onix_date(record)
    if publication_date:
        publishing_date = child(publishing, "publishingdate")
        child(publishing_date, "x448", "01")
        child(publishing_date, "b306", publication_date, dateformat=date_format)

    supply = child(child(product, "productsupply"), "supplydetail")
    supplier = child(supply, "supplier")
    child(supplier, "j292", "01")
    identifier = child(supplier, "supplieridentifier")
    child(identifier, "j345", "05")
    child(identifier, "b244", VLB_ID)
    child(supplier, "j137", PUBLISHER)
    child(supply, "j396", "20")  # availability
    child(supply, "UnpricedItemType", "01")
    return message


def write_vlb(records, directory: str | Path, sent: date | None = None) -> list[BookRecord]:
    """Write `<digital ISBN>.xml` per book into `directory`; returns the books written"""
    return write_onix_files(records, directory, lambda record: build_vlb(record, sent))
