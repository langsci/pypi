"""ONIX messages for distributors, one book per message: ONIX 3.0 and 3.1 (reference tags or short tags) and ONIX 2.1.

The message describes the digital (PDF) product and mentions the print editions as related products. What differs between
consumers is a `Profile` (`langsci.catalog.export.onixparts`); the consumers are tiny modules, `proquest`, `scopus`, `vlb`:
a profile and a `write_*` function. A new consumer is a new profile:

    from langsci.catalog.export.onix import Profile, write_onix
    from langsci.catalog.export.onixtags import SHORT

    EXAMPLE = Profile(addressee="Example Library Service", release="3.1", dialect=SHORT, biographies=False, cover=False)

    write_onix(records, "example_onix", EXAMPLE)              # one <digital ISBN>.xml per book

Layers: `onixparts` (one function per ONIX composite, reference names), `onixtags` (reference names to short tags and the
namespaces), this module (the messages and the files). The XML is built with `xml.etree`, so every text (titles, biographies,
abstracts) is escaped by the serializer. `langsci.catalog.export.onixvalidate` checks the files against the official schemas.
"""

import dataclasses
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from langsci.catalog.export import onixparts as parts
from langsci.catalog.export.common import (
    CONTACT_NAME,
    COUNTRY_OF_PUBLICATION,
    PLACE_OF_PUBLICATION,
    PUBLISHER,
    child,
    onix_date,
    serialize,
    with_digital_isbn,
)
from langsci.catalog.export.onixparts import CC_NAME, Profile
from langsci.catalog.export.onixtags import to_dialect
from langsci.catalog.record import BookRecord


def build_onix3(record: BookRecord, profile: Profile, sent: date | None = None) -> ET.Element:
    """An ONIX 3 message (release 3.0 or 3.1) with one product, in the dialect of the profile"""
    message = ET.Element("ONIXMessage", release=profile.release)
    parts.header(message, profile, sent)
    product = child(message, "Product", **({"datestamp": parts.sent_text(sent)} if profile.datestamp else {}))
    child(product, "RecordReference", f"{profile.record_reference_prefix}{record.id}")
    child(product, "NotificationType", "03")  # confirmed record
    if profile.record_source:
        parts.record_source(product, profile)
    parts.product_identifiers(product, record, profile)

    detail = child(product, "DescriptiveDetail")
    child(detail, "ProductComposition", "00")  # single-item product
    child(detail, "ProductForm", profile.product_form)
    if profile.product_form_detail:
        child(detail, "ProductFormDetail", profile.product_form_detail)
    for measure_type, value, unit in profile.measures:
        parts.measure(detail, measure_type, value, unit)
    if profile.epub_license:
        parts.epub_license(detail, f"{CC_NAME} {record.license}", record.license_url)
    if profile.series and record.series:
        parts.collection(detail, record, profile)
    parts.title_detail(detail, record.title, record.subtitle)
    for number, creator in enumerate(record.creators, start=1):
        parts.contributor(detail, number, creator, profile)
    child(detail, "EditionNumber", str(record.edition))
    parts.language(detail, record.language_2b)
    if record.pages is not None:
        parts.extent(detail, record.pages)
    for scheme in profile.subjects:
        parts.subject(detail, scheme, record)
    parts.audience(detail, profile)

    collateral = child(product, "CollateralDetail")
    if record.abstract:
        parts.text_content(collateral, "03", record.abstract, record.language_2b)
    parts.text_content(collateral, "20", profile.open_access_text.format(license=record.license))
    if profile.cover:
        parts.supporting_resource(collateral, record.cover_url)

    parts.publishing_detail(product, record, profile)
    if profile.related_print:
        parts.related_material(product, record)
    parts.supply_detail(product, profile)
    return to_dialect(message, profile.release, profile.dialect)


def build_onix21(record: BookRecord, profile: Profile, sent: date | None = None) -> ET.Element:
    """An ONIX 2.1 message with one product: flat, no composites for descriptive detail (no namespace, DTD)"""
    message = ET.Element("ONIXMessage", release="2.1")
    header = child(message, "Header")
    child(header, "FromCompany", PUBLISHER)
    child(header, "FromPerson", CONTACT_NAME)
    child(header, "FromEmail", profile.sender_email)
    if profile.addressee:
        child(header, "ToCompany", profile.addressee)
    child(header, "SentDate", parts.sent_text(sent))

    product = child(message, "Product")
    child(product, "RecordReference", f"{profile.record_reference_prefix}{record.id}")
    child(product, "NotificationType", "03")
    parts.product_identifiers(product, record, profile)
    child(product, "ProductForm", "DG")  # electronic book text in digital format
    child(product, "EpubType", "002")  # PDF
    if profile.series and record.series:
        series = child(product, "Series")
        if profile.series_issn and record.series_issn:
            parts.identifier(series, "SeriesIdentifier", "SeriesIDType", "02", record.series_issn)
        child(series, "TitleOfSeries", record.series)
        if record.series_number:
            child(series, "NumberWithinSeries", record.series_number)
    title = child(product, "Title")
    child(title, "TitleType", "01")
    child(title, "TitleText", record.title)
    if record.subtitle:
        child(title, "Subtitle", record.subtitle)
    no_orcid = dataclasses.replace(profile, orcid=False)  # 2.1 has no NameIdentifier
    for number, creator in enumerate(record.creators, start=1):
        parts.contributor(product, number, creator, no_orcid)
    child(product, "EditionNumber", str(record.edition))
    parts.language(product, record.language_2b)
    if record.pages is not None:
        child(product, "NumberOfPages", str(record.pages))
    for scheme in profile.subjects:
        if scheme.identifier == parts.BISAC.identifier:
            child(product, "BASICMainSubject", scheme.code_for(record))
        else:
            subject = child(product, "Subject")
            child(subject, "SubjectSchemeIdentifier", scheme.identifier)
            if scheme.version:
                child(subject, "SubjectSchemeVersion", scheme.version)
            child(subject, "SubjectCode", scheme.code_for(record))
    if profile.audience_code:
        child(product, "AudienceCode", profile.audience_code)
    if record.abstract:
        text = child(product, "OtherText")
        child(text, "TextTypeCode", "03")
        child(text, "TextFormat", "06")
        child(text, "Text", record.abstract)
    text = child(product, "OtherText")
    child(text, "TextTypeCode", "47")  # open access statement (code list 33)
    child(text, "TextFormat", "06")
    child(text, "Text", profile.open_access_text.format(license=record.license))
    if profile.cover:
        cover = child(product, "MediaFile")
        child(cover, "MediaFileTypeCode", "04")  # front cover
        child(cover, "MediaFileLinkTypeCode", "01")  # URL
        child(cover, "MediaFileLink", record.cover_url)
    if profile.imprint:
        child(child(product, "Imprint"), "ImprintName", PUBLISHER)
    publisher = child(product, "Publisher")
    child(publisher, "PublishingRole", "01")
    child(publisher, "PublisherName", PUBLISHER)
    child(product, "CityOfPublication", PLACE_OF_PUBLICATION)
    child(product, "CountryOfPublication", COUNTRY_OF_PUBLICATION)
    child(product, "PublishingStatus", "04")
    _, publication_date = onix_date(record)  # 2.1 has no attribute `dateformat` here: 4 or 8 digits tell the format
    if publication_date:
        child(product, "PublicationDate", publication_date)
    if profile.copyright and record.year and record.creators:
        statement = child(product, "CopyrightStatement")
        child(statement, "CopyrightYear", record.year)
        for creator in record.creators:  # the owner is required in 2.1; the authors keep the copyright of an open access book
            child(child(statement, "CopyrightOwner"), "PersonName", creator.display)
    if profile.related_print:
        for attribute, form in parts.PRINT_FORMS:
            if isbn := getattr(record, attribute):
                related = child(product, "RelatedProduct")
                child(related, "RelationCode", "13")
                parts.product_identifier(related, "15", isbn)
                child(related, "ProductForm", form)
    supply = child(product, "SupplyDetail")
    child(supply, "SupplierName", PUBLISHER)
    child(supply, "AvailabilityCode", "IP")
    child(supply, "UnpricedItemType", "01")
    return message


def build_onix(record: BookRecord, profile: Profile, sent: date | None = None) -> ET.Element:
    """The message of the profile's release for one book"""
    return build_onix21(record, profile, sent) if profile.release == "2.1" else build_onix3(record, profile, sent)


def write_onix(records, directory: str | Path, profile: Profile, sent: date | None = None) -> list[BookRecord]:
    """Write one `<digital ISBN>.xml` per record into the directory (created if missing). Records without digital ISBN
    cannot be named or identified and are skipped. Returns the written records."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for record in with_digital_isbn(records):
        (directory / f"{record.isbn_digital}.xml").write_bytes(serialize(build_onix(record, profile, sent)))
        written.append(record)
    return written
