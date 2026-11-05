"""ONIX messages with reference tag names: ONIX 3.0 (ProQuest, Scopus) and ONIX 2.1 (ProQuest).

The XML is built with `xml.etree`, so every text (titles, biographies, abstracts) is escaped by the serializer. The
messages are plausible against the ONIX schemas (element order, required composites) but were not validated against
the official XSDs. The VLB variant with short tags is `langsci.catalog.export.vlb`.

Each message describes the digital (PDF) product and mentions the print editions as related products.
"""

import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from langsci.catalog.export.common import (
    CONTACT_EMAIL,
    CONTACT_NAME,
    COUNTRY_OF_PUBLICATION,
    PLACE_OF_PUBLICATION,
    PUBLISHER,
    PUBLISHER_ISBN_PREFIX,
    ROLE_CODES,
    THEMA_LINGUISTICS,
    WEBSITE,
    WGS_LINGUISTICS,
    bisac,
    child,
    onix_date,
    serialize,
    with_digital_isbn,
)
from langsci.catalog.record import BookRecord

# ONIX code list 150: BB hardback, BC paperback
_PRINT_FORMS = (("isbn_hardcover", "BB"), ("isbn_softcover", "BC"))


def _sent(sent: date | None) -> str:
    return (sent or date.today()).strftime("%Y%m%d")


def _open_access_text(record: BookRecord) -> str:
    return f"Open access. This text is licensed as {record.license}"


def build_onix30(record: BookRecord, addressee: str, sent: date | None = None) -> ET.Element:
    """An ONIX 3.0 message with one product, addressed to `addressee` ("ProQuest", "Scopus")"""
    message = ET.Element("ONIXMessage", release="3.0")
    header = child(message, "Header")
    sender = child(header, "Sender")
    identifier = child(sender, "SenderIdentifier")
    child(identifier, "SenderIDType", "05")
    child(identifier, "IDValue", PUBLISHER_ISBN_PREFIX)
    child(sender, "SenderName", PUBLISHER)
    child(sender, "ContactName", CONTACT_NAME)
    child(sender, "EmailAddress", CONTACT_EMAIL)
    child(child(header, "Addressee"), "AddresseeName", addressee)
    child(header, "SentDateTime", _sent(sent))

    product = child(message, "Product")
    child(product, "RecordReference", f"langsci-press.org/{record.id}")
    child(product, "NotificationType", "03")
    child(product, "RecordSourceType", "01")
    source = child(product, "RecordSourceIdentifier")
    child(source, "RecordSourceIDType", "05")
    child(source, "IDValue", PUBLISHER_ISBN_PREFIX)
    child(product, "RecordSourceName", PUBLISHER)
    for id_type, value in (("15", record.isbn_digital), ("06", record.doi)):
        if value:
            identifier = child(product, "ProductIdentifier")
            child(identifier, "ProductIDType", id_type)
            child(identifier, "IDValue", value)

    detail = child(product, "DescriptiveDetail")
    child(detail, "ProductComposition", "00")
    child(detail, "ProductForm", "ED")
    child(detail, "ProductFormDetail", "E107")  # PDF
    license_ = child(detail, "EpubLicense")
    expression = child(license_, "EpubLicenseExpression")
    child(expression, "EpubLicenseExpressionType", "01")
    child(expression, "EpubLicenseExpressionLink", record.license_url)
    if record.series:
        collection = child(detail, "Collection")
        child(collection, "CollectionType", "10")
        if record.series_issn:
            collection_id = child(collection, "CollectionIdentifier")
            child(collection_id, "CollectionIDType", "02")
            child(collection_id, "IDValue", record.series_issn)
        if record.series_number:
            sequence = child(collection, "CollectionSequence")
            child(sequence, "CollectionSequenceType", "02")
            child(sequence, "CollectionSequenceNumber", record.series_number)
        series_title = child(collection, "TitleDetail")
        child(series_title, "TitleType", "01")
        element = child(series_title, "TitleElement")
        child(element, "TitleElementLevel", "02")
        child(element, "TitleText", record.series)
    title = child(detail, "TitleDetail")
    child(title, "TitleType", "01")
    element = child(title, "TitleElement")
    child(element, "TitleElementLevel", "01")
    child(element, "TitleText", record.title)
    if record.subtitle:
        child(element, "Subtitle", record.subtitle)
    for number, creator in enumerate(record.creators, start=1):
        contributor = child(detail, "Contributor")
        child(contributor, "SequenceNumber", str(number))
        child(contributor, "ContributorRole", ROLE_CODES[creator.role])
        if creator.orcid:
            name_id = child(contributor, "NameIdentifier")
            child(name_id, "NameIDType", "21")  # ORCID
            child(name_id, "IDValue", creator.orcid)
        child(contributor, "PersonName", creator.display)
        child(contributor, "PersonNameInverted", creator.inverted)
        if creator.first_name:
            child(contributor, "NamesBeforeKey", creator.first_name)
        child(contributor, "KeyNames", creator.last_name)
        if creator.biosketch:
            child(contributor, "BiographicalNote", creator.biosketch)
    child(detail, "EditionNumber", str(record.edition))
    language = child(detail, "Language")
    child(language, "LanguageRole", "01")
    child(language, "LanguageCode", record.language_2b)
    if record.pages is not None:
        extent = child(detail, "Extent")
        child(extent, "ExtentType", "11")
        child(extent, "ExtentValue", str(record.pages))
        child(extent, "ExtentUnit", "03")
    for scheme, version, code in (("10", "2009", bisac(record)), ("26", "2.0", WGS_LINGUISTICS)):
        subject = child(detail, "Subject")
        child(subject, "MainSubject")
        child(subject, "SubjectSchemeIdentifier", scheme)
        child(subject, "SubjectSchemeVersion", version)
        child(subject, "SubjectCode", code)
    child(detail, "AudienceCode", "06")

    collateral = child(product, "CollateralDetail")
    if record.abstract:
        text = child(collateral, "TextContent")
        child(text, "TextType", "03")
        child(text, "ContentAudience", "00")
        child(text, "Text", record.abstract, textformat="06")
    license_text = child(collateral, "TextContent")
    child(license_text, "TextType", "20")
    child(license_text, "ContentAudience", "00")
    child(license_text, "Text", _open_access_text(record))
    resource = child(collateral, "SupportingResource")
    child(resource, "ResourceContentType", "01")  # front cover
    child(resource, "ContentAudience", "00")
    child(resource, "ResourceMode", "03")  # image
    version = child(resource, "ResourceVersion")
    child(version, "ResourceForm", "02")  # downloadable file
    feature = child(version, "ResourceVersionFeature")
    child(feature, "ResourceVersionFeatureType", "01")
    child(feature, "FeatureValue", "D503")
    child(version, "ResourceLink", record.cover_url)

    publishing = child(product, "PublishingDetail")
    child(child(publishing, "Imprint"), "ImprintName", PUBLISHER)
    publisher = child(publishing, "Publisher")
    child(publisher, "PublishingRole", "01")
    child(publisher, "PublisherName", PUBLISHER)
    website = child(publisher, "Website")
    child(website, "WebsiteRole", "01")
    child(website, "WebsiteLink", WEBSITE)
    child(publishing, "CityOfPublication", PLACE_OF_PUBLICATION)
    child(publishing, "CountryOfPublication", COUNTRY_OF_PUBLICATION)
    child(publishing, "PublishingStatus", "04")
    date_format, publication_date = onix_date(record)
    if publication_date:
        publishing_date = child(publishing, "PublishingDate")
        child(publishing_date, "PublishingDateRole", "01")
        child(publishing_date, "DateFormat", date_format)
        child(publishing_date, "Date", publication_date)
    if record.year:
        copyright_ = child(publishing, "CopyrightStatement")
        child(copyright_, "CopyrightType", "C")
        child(copyright_, "CopyrightYear", record.year)

    print_forms = [(getattr(record, field), form) for field, form in _PRINT_FORMS if getattr(record, field)]
    if print_forms:
        related = child(product, "RelatedMaterial")
        for isbn, form in print_forms:
            related_product = child(related, "RelatedProduct")
            child(related_product, "ProductRelationCode", "13")  # epublication based on print product
            related_id = child(related_product, "ProductIdentifier")
            child(related_id, "ProductIDType", "15")
            child(related_id, "IDValue", isbn)
            child(related_product, "ProductForm", form)

    supply = child(child(product, "ProductSupply"), "SupplyDetail")
    supplier = child(supply, "Supplier")
    child(supplier, "SupplierRole", "01")
    child(supplier, "SupplierName", PUBLISHER)
    child(supply, "ProductAvailability", "20")
    child(supply, "UnpricedItemType", "01")  # free of charge
    return message


def build_onix21(record: BookRecord, addressee: str, sent: date | None = None) -> ET.Element:
    """An ONIX 2.1 message with one product (no namespace, as in the DTD form of 2.1)"""
    message = ET.Element("ONIXMessage", release="2.1")
    header = child(message, "Header")
    child(header, "FromCompany", PUBLISHER)
    child(header, "FromPerson", CONTACT_NAME)
    child(header, "FromEmail", CONTACT_EMAIL)
    child(header, "ToCompany", addressee)
    child(header, "SentDate", _sent(sent))

    product = child(message, "Product")
    child(product, "RecordReference", f"langsci-press.org/{record.id}")
    child(product, "NotificationType", "03")
    for id_type, value in (("15", record.isbn_digital), ("06", record.doi)):
        if value:
            identifier = child(product, "ProductIdentifier")
            child(identifier, "ProductIDType", id_type)
            child(identifier, "IDValue", value)
    child(product, "ProductForm", "DG")
    child(product, "EpubType", "002")  # PDF
    if record.series:
        series = child(product, "Series")
        if record.series_issn:
            series_id = child(series, "SeriesIdentifier")
            child(series_id, "SeriesIDType", "02")
            child(series_id, "IDValue", record.series_issn)
        child(series, "TitleOfSeries", record.series)
        if record.series_number:
            child(series, "NumberWithinSeries", record.series_number)
    title = child(product, "Title")
    child(title, "TitleType", "01")
    child(title, "TitleText", record.title)
    if record.subtitle:
        child(title, "Subtitle", record.subtitle)
    for number, creator in enumerate(record.creators, start=1):
        contributor = child(product, "Contributor")
        child(contributor, "SequenceNumber", str(number))
        child(contributor, "ContributorRole", ROLE_CODES[creator.role])
        child(contributor, "PersonName", creator.display)
        child(contributor, "PersonNameInverted", creator.inverted)
        if creator.first_name:
            child(contributor, "NamesBeforeKey", creator.first_name)
        child(contributor, "KeyNames", creator.last_name)
        if creator.biosketch:
            child(contributor, "BiographicalNote", creator.biosketch)
    child(product, "EditionNumber", str(record.edition))
    language = child(product, "Language")
    child(language, "LanguageRole", "01")
    child(language, "LanguageCode", record.language_2b)
    if record.pages is not None:
        child(product, "NumberOfPages", str(record.pages))
    child(product, "BASICMainSubject", bisac(record))
    subject = child(product, "Subject")
    child(subject, "SubjectSchemeIdentifier", "26")
    child(subject, "SubjectSchemeVersion", "2.0")
    child(subject, "SubjectCode", WGS_LINGUISTICS)
    subject = child(product, "Subject")
    child(subject, "SubjectSchemeIdentifier", "93")  # Thema
    child(subject, "SubjectCode", THEMA_LINGUISTICS)
    child(product, "AudienceCode", "06")
    if record.abstract:
        text = child(product, "OtherText")
        child(text, "TextTypeCode", "03")
        child(text, "TextFormat", "06")
        child(text, "Text", record.abstract)
    text = child(product, "OtherText")
    child(text, "TextTypeCode", "47")
    child(text, "TextFormat", "06")
    child(text, "Text", _open_access_text(record))
    cover = child(product, "MediaFile")
    child(cover, "MediaFileTypeCode", "04")  # front cover
    child(cover, "MediaFileLinkTypeCode", "01")  # URL
    child(cover, "MediaFileLink", record.cover_url)
    child(child(product, "Imprint"), "ImprintName", PUBLISHER)
    publisher = child(product, "Publisher")
    child(publisher, "PublishingRole", "01")
    child(publisher, "PublisherName", PUBLISHER)
    child(product, "CityOfPublication", PLACE_OF_PUBLICATION)
    child(product, "CountryOfPublication", COUNTRY_OF_PUBLICATION)
    child(product, "PublishingStatus", "04")
    date_format, publication_date = onix_date(record)
    if publication_date:
        child(product, "PublicationDate", publication_date, **({"dateformat": date_format} if date_format != "00" else {}))
    if record.year:
        child(child(product, "CopyrightStatement"), "CopyrightYear", record.year)
    for field, form in _PRINT_FORMS:
        if getattr(record, field):
            related = child(product, "RelatedProduct")
            child(related, "RelationCode", "13")
            related_id = child(related, "ProductIdentifier")
            child(related_id, "ProductIDType", "15")
            child(related_id, "IDValue", getattr(record, field))
            child(related, "ProductForm", form)
    supply = child(product, "SupplyDetail")
    child(supply, "SupplierName", PUBLISHER)
    child(supply, "AvailabilityCode", "IP")
    child(supply, "UnpricedItemType", "01")
    return message


def write_onix_files(records, directory: str | Path, build) -> list[BookRecord]:
    """Write one `<digital ISBN>.xml` per record into the directory (created if missing); `build(record)` makes the
    message. Records without digital ISBN cannot be named or identified and are skipped. Returns the written records."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for record in with_digital_isbn(records):
        (directory / f"{record.isbn_digital}.xml").write_bytes(serialize(build(record)))
        written.append(record)
    return written
