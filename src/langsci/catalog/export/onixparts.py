"""The consumer profile and one small function per ONIX composite.

All functions here write ONIX **reference names** (`ProductIdentifier`, `TitleDetail`, ...); the short-tag form of ONIX
is made afterwards by `langsci.catalog.export.onixtags.translate`. Every function appends one composite to its parent and
returns it. `Profile` holds what differs between the consumers of the messages (see `langsci.catalog.export.onix`).
"""

import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from langsci.catalog.export.common import (
    CONTACT_EMAIL,
    CONTACT_NAME,
    COUNTRY_OF_PUBLICATION,
    PLACE_OF_PUBLICATION,
    PUBLISHER,
    ROLE_CODES,
    THEMA_LINGUISTICS,
    WEBSITE,
    WGS_LINGUISTICS,
    bisac,
    child,
    onix_date,
)
from langsci.catalog.export.onixtags import REFERENCE, Dialect, namespace
from langsci.catalog.record import BookRecord, Creator

CC_NAME = "Creative Commons license"


@dataclass(frozen=True)
class SubjectScheme:
    """One subject classification of a product. `identifier` is ONIX code list 27, `code` the subject code or a function of the book."""

    identifier: str
    code: str | Callable[[BookRecord], str]
    version: str = ""
    heading: str = ""  # SubjectHeadingText, in the language of the consumer
    source: str = ""  # the attribute `sourcename`

    def code_for(self, record: BookRecord) -> str:
        return self.code(record) if callable(self.code) else self.code


BISAC = SubjectScheme("10", bisac, "2009")
WGS_EBOOK = SubjectScheme("26", WGS_LINGUISTICS, "2.0")  # Warengruppen-Systematik of the German book trade
THEMA = SubjectScheme("93", THEMA_LINGUISTICS)


@dataclass(frozen=True)
class ProductContact:
    """The product contact (ONIX `ProductContact`, code list 198) of the publisher"""

    role: str
    name: str
    person: str
    email: str
    street: str
    city: str
    postal_code: str
    country: str


@dataclass(frozen=True)
class Profile:
    """What a consumer of ONIX messages wants. The defaults describe the plain ONIX 3.0 message of the PDF.

    Release and dialect: `release` is "3.0", "3.1" (ONIX 3) or "2.1"; `dialect` is `REFERENCE` or `SHORT` (ONIX 3 only,
    ONIX 2.1 has reference names). A field that does not apply to a release is ignored (for example `datestamp` in 2.1).
    """

    addressee: str | None = None  # the name in the header; None: no Addressee
    release: str = "3.0"
    dialect: Dialect = REFERENCE
    sender_email: str = CONTACT_EMAIL
    sender_id: tuple[str, str] | None = None  # (code list 44 type, value): sender in the header and the source of the record
    record_source: bool = False  # RecordSourceType/-Identifier/-Name; the identifier comes from `sender_id`
    record_reference_prefix: str = "langsci-press.org/"  # RecordReference = prefix + book ID
    datestamp: bool = False  # the attribute `datestamp` of the product
    identifiers: tuple[tuple[str, str], ...] = (("15", "isbn_digital"), ("06", "doi"))  # (ProductIDType, attribute of BookRecord)
    product_form: str = "ED"  # code list 150
    product_form_detail: str = "E107"  # code list 175, "" for none: E107 is PDF
    measures: tuple[tuple[str, str, str], ...] = ()  # (MeasureType, measurement, unit), for example ("01", "24", "cm")
    epub_license: bool = True  # EpubLicense with the Creative Commons URL
    series: bool = True
    series_issn: bool = True
    series_number_in_title: bool = False  # False: CollectionSequence; True: a second TitleElement with PartNumber
    biographies: bool = True
    orcid: bool = True
    subjects: tuple[SubjectScheme, ...] = (BISAC, WGS_EBOOK)
    audience_code: str = "06"  # code list 28 (06: professional and scholarly), "" for none
    audience_description: str = ""
    open_access_text: str = "Open access. This text is licensed as {license}"  # `{license}`: "CC-BY 4.0"
    cover: bool = True  # the front cover as supporting resource
    imprint: bool = True
    publisher_website: bool = True
    publisher_id: tuple[str, str] | None = None  # (code list 44 type, value) of publisher and supplier
    product_contact: ProductContact | None = None
    copyright: bool = True
    related_print: bool = True

    def __post_init__(self):
        if self.release == "2.1":
            if self.dialect is not REFERENCE:
                raise ValueError("ONIX 2.1 has reference names only, there is no short tag dialect")
        else:
            namespace(self.release, self.dialect)  # ValueError for a release or dialect that does not exist
            if self.product_contact and self.release == "3.0":
                raise ValueError("the postal address of a product contact (StreetAddress, ...) needs ONIX 3.1")


# --- helpers ---------------------------------------------------------------------------------


def sent_text(sent: date | None) -> str:
    return (sent or date.today()).strftime("%Y%m%d")


def identifier(parent: ET.Element, tag: str, type_tag: str, id_type: str, value: str) -> ET.Element:
    """A composite of the kind `<tag><type_tag>id_type</type_tag><IDValue>value</IDValue></tag>`: ProductIdentifier,
    SenderIdentifier, PublisherIdentifier, ..."""
    element = child(parent, tag)
    child(element, type_tag, id_type)
    child(element, "IDValue", value)
    return element


def product_identifier(parent: ET.Element, id_type: str, value: str) -> ET.Element:
    return identifier(parent, "ProductIdentifier", "ProductIDType", id_type, value)


def product_identifiers(parent: ET.Element, record: BookRecord, profile: Profile) -> None:
    for id_type, attribute in profile.identifiers:
        if value := getattr(record, attribute):
            product_identifier(parent, id_type, value)


# --- Header ----------------------------------------------------------------------------------


def header(message: ET.Element, profile: Profile, sent: date | None) -> ET.Element:
    """Header with Sender, Addressee and SentDateTime"""
    element = child(message, "Header")
    sender = child(element, "Sender")
    if profile.sender_id:
        identifier(sender, "SenderIdentifier", "SenderIDType", *profile.sender_id)
    child(sender, "SenderName", PUBLISHER)
    child(sender, "ContactName", CONTACT_NAME)
    child(sender, "EmailAddress", profile.sender_email)
    if profile.addressee:
        child(child(element, "Addressee"), "AddresseeName", profile.addressee)
    child(element, "SentDateTime", sent_text(sent))
    return element


def record_source(product: ET.Element, profile: Profile) -> None:
    """RecordSourceType, RecordSourceIdentifier and RecordSourceName"""
    child(product, "RecordSourceType", "01")  # publisher
    if profile.sender_id:
        identifier(product, "RecordSourceIdentifier", "RecordSourceIDType", *profile.sender_id)
    child(product, "RecordSourceName", PUBLISHER)


# --- DescriptiveDetail -----------------------------------------------------------------------


def measure(parent: ET.Element, measure_type: str, value: str, unit: str) -> ET.Element:
    element = child(parent, "Measure")
    child(element, "MeasureType", measure_type)
    child(element, "Measurement", value)
    child(element, "MeasureUnitCode", unit)
    return element


def epub_license(parent: ET.Element, name: str, url: str) -> ET.Element:
    """EpubLicense: a name (required by the schema) and the URL of the license text"""
    element = child(parent, "EpubLicense")
    child(element, "EpubLicenseName", name)
    expression = child(element, "EpubLicenseExpression")
    child(expression, "EpubLicenseExpressionType", "01")  # human readable link
    child(expression, "EpubLicenseExpressionLink", url)
    return element


def title_element(parent: ET.Element, level: str, title: str = "", subtitle: str = "", part: str = "") -> ET.Element:
    """TitleElement of a level (code list 149: 01 product, 02 collection); at least a title or a part number"""
    element = child(parent, "TitleElement")
    child(element, "TitleElementLevel", level)
    if part:
        child(element, "PartNumber", part)
    if title:
        child(element, "TitleText", title)
    if subtitle:
        child(element, "Subtitle", subtitle)
    return element


def title_detail(parent: ET.Element, title: str, subtitle: str = "", level: str = "01", part: str = "") -> ET.Element:
    """TitleDetail (distinctive title) with one TitleElement"""
    element = child(parent, "TitleDetail")
    child(element, "TitleType", "01")
    title_element(element, level, title, subtitle, part)
    return element


def collection(parent: ET.Element, record: BookRecord, profile: Profile) -> ET.Element:
    """Collection of type series (code list 148: 10) with ISSN, number and title"""
    element = child(parent, "Collection")
    child(element, "CollectionType", "10")
    if profile.series_issn and record.series_issn:
        identifier(element, "CollectionIdentifier", "CollectionIDType", "02", record.series_issn)  # ISSN
    if record.series_number and not profile.series_number_in_title:
        sequence = child(element, "CollectionSequence")
        child(sequence, "CollectionSequenceType", "02")  # title order
        child(sequence, "CollectionSequenceNumber", record.series_number)
    detail = title_detail(element, record.series, level="02")
    if record.series_number and profile.series_number_in_title:
        title_element(detail, "01", part=record.series_number)
    return element


def contributor(parent: ET.Element, number: int, creator: Creator, profile: Profile) -> ET.Element:
    """Contributor: role (author, editor), name in both forms, split name, ORCID and biography as the profile wants them"""
    element = child(parent, "Contributor")
    child(element, "SequenceNumber", str(number))
    child(element, "ContributorRole", ROLE_CODES[creator.role])
    if profile.orcid and creator.orcid:
        identifier(element, "NameIdentifier", "NameIDType", "21", creator.orcid)  # ORCID
    child(element, "PersonName", creator.display)
    child(element, "PersonNameInverted", creator.inverted)
    if creator.first_name:
        child(element, "NamesBeforeKey", creator.first_name)
    child(element, "KeyNames", creator.last_name)
    if profile.biographies and creator.biosketch:
        child(element, "BiographicalNote", creator.biosketch)
    return element


def language(parent: ET.Element, code: str, role: str = "01") -> ET.Element:
    """Language of the text (role 01), `code` is ISO 639-2/B"""
    element = child(parent, "Language")
    child(element, "LanguageRole", role)
    child(element, "LanguageCode", code)
    return element


def extent(parent: ET.Element, pages: int) -> ET.Element:
    """Extent: the page count (type 11 content page count, unit 03 pages)"""
    element = child(parent, "Extent")
    child(element, "ExtentType", "11")
    child(element, "ExtentValue", str(pages))
    child(element, "ExtentUnit", "03")
    return element


def subject(parent: ET.Element, scheme: SubjectScheme, record: BookRecord) -> ET.Element:
    """Subject (main subject of its scheme) with scheme, version, code and heading"""
    attributes = {"sourcename": scheme.source} if scheme.source else {}
    element = child(parent, "Subject", **attributes)
    child(element, "MainSubject")
    child(element, "SubjectSchemeIdentifier", scheme.identifier)
    if scheme.version:
        child(element, "SubjectSchemeVersion", scheme.version)
    child(element, "SubjectCode", scheme.code_for(record))
    if scheme.heading:
        child(element, "SubjectHeadingText", scheme.heading)
    return element


def audience(parent: ET.Element, profile: Profile) -> None:
    """Audience (code list 29 type 01 = ONIX audience codes) and AudienceDescription, as far as the profile has them"""
    if profile.audience_code:
        element = child(parent, "Audience")
        child(element, "AudienceCodeType", "01")
        child(element, "AudienceCodeValue", profile.audience_code)
    if profile.audience_description:
        child(parent, "AudienceDescription", profile.audience_description)


# --- CollateralDetail ------------------------------------------------------------------------


def text_content(parent: ET.Element, text_type: str, text: str, language_code: str = "") -> ET.Element:
    """TextContent for everybody (ContentAudience 00): `text_type` is code list 153 (03 description, 20 open access statement);
    plain text; the attribute `language` is the language of the text if given"""
    element = child(parent, "TextContent")
    child(element, "TextType", text_type)
    child(element, "ContentAudience", "00")
    attributes = {"textformat": "06", **({"language": language_code} if language_code else {})}
    child(element, "Text", text, **attributes)
    return element


def supporting_resource(parent: ET.Element, url: str) -> ET.Element:
    """SupportingResource: the front cover (content type 01) as downloadable image (mode 03, form 02) at `url`"""
    element = child(parent, "SupportingResource")
    child(element, "ResourceContentType", "01")
    child(element, "ContentAudience", "00")
    child(element, "ResourceMode", "03")
    version = child(element, "ResourceVersion")
    child(version, "ResourceForm", "02")
    feature = child(version, "ResourceVersionFeature")
    child(feature, "ResourceVersionFeatureType", "01")  # file format
    child(feature, "FeatureValue", "D503")  # PNG
    child(version, "ResourceLink", url)
    return element


# --- PublishingDetail ------------------------------------------------------------------------


def imprint(parent: ET.Element, name: str) -> ET.Element:
    element = child(parent, "Imprint")
    child(element, "ImprintName", name)
    return element


def publisher(parent: ET.Element, name: str, publisher_id: tuple[str, str] | None = None, website: str = "") -> ET.Element:
    """Publisher (role 01) with an identifier and a website if given"""
    element = child(parent, "Publisher")
    child(element, "PublishingRole", "01")
    if publisher_id:
        identifier(element, "PublisherIdentifier", "PublisherIDType", *publisher_id)
    child(element, "PublisherName", name)
    if website:
        site = child(element, "Website")
        child(site, "WebsiteRole", "01")  # publisher's corporate website
        child(site, "WebsiteLink", website)
    return element


def product_contact(parent: ET.Element, contact: ProductContact) -> ET.Element:
    element = child(parent, "ProductContact")
    child(element, "ProductContactRole", contact.role)
    child(element, "ProductContactName", contact.name)
    child(element, "ContactName", contact.person)
    child(element, "EmailAddress", contact.email)
    child(element, "StreetAddress", contact.street)
    child(element, "LocationName", contact.city)
    child(element, "PostalCode", contact.postal_code)
    child(element, "CountryCode", contact.country)
    return element


def publishing_date(parent: ET.Element, record: BookRecord) -> ET.Element | None:
    """PublishingDate (role 01, publication date): YYYYMMDD if the day is known, else the year; None without a year"""
    date_format, value = onix_date(record)
    if not value:
        return None
    element = child(parent, "PublishingDate")
    child(element, "PublishingDateRole", "01")
    child(element, "Date", value, dateformat=date_format)
    return element


def copyright_statement(parent: ET.Element, year: str) -> ET.Element:
    element = child(parent, "CopyrightStatement")
    child(element, "CopyrightType", "C")
    child(element, "CopyrightYear", year)
    return element


def publishing_detail(product: ET.Element, record: BookRecord, profile: Profile) -> ET.Element:
    """PublishingDetail: imprint, publisher, place, contact, status, date, copyright"""
    element = child(product, "PublishingDetail")
    if profile.imprint:
        imprint(element, PUBLISHER)
    publisher(element, PUBLISHER, profile.publisher_id, WEBSITE if profile.publisher_website else "")
    child(element, "CityOfPublication", PLACE_OF_PUBLICATION)
    child(element, "CountryOfPublication", COUNTRY_OF_PUBLICATION)
    if profile.product_contact:
        product_contact(element, profile.product_contact)
    child(element, "PublishingStatus", "04")  # active
    publishing_date(element, record)
    if profile.copyright and record.year:
        copyright_statement(element, record.year)
    return element


# --- RelatedMaterial and ProductSupply -------------------------------------------------------


# ONIX code list 150: BB hardback, BC paperback
PRINT_FORMS = (("isbn_hardcover", "BB"), ("isbn_softcover", "BC"))


def related_product(parent: ET.Element, isbn: str, form: str) -> ET.Element:
    """RelatedProduct of relation 13: the product is an epublication based on this print product"""
    element = child(parent, "RelatedProduct")
    child(element, "ProductRelationCode", "13")
    product_identifier(element, "15", isbn)
    child(element, "ProductForm", form)
    return element


def related_material(product: ET.Element, record: BookRecord) -> ET.Element | None:
    """RelatedMaterial with the print editions that exist; None if there are none"""
    prints = [(getattr(record, attribute), form) for attribute, form in PRINT_FORMS if getattr(record, attribute)]
    if not prints:
        return None
    element = child(product, "RelatedMaterial")
    for isbn, form in prints:
        related_product(element, isbn, form)
    return element


def supply_detail(product: ET.Element, profile: Profile) -> ET.Element:
    """ProductSupply/SupplyDetail: the publisher supplies the product, available, free of charge"""
    element = child(child(product, "ProductSupply"), "SupplyDetail")
    supplier = child(element, "Supplier")
    child(supplier, "SupplierRole", "01")  # publisher
    if profile.publisher_id:
        identifier(supplier, "SupplierIdentifier", "SupplierIDType", *profile.publisher_id)
    child(supplier, "SupplierName", PUBLISHER)
    child(element, "ProductAvailability", "20")  # available
    child(element, "UnpricedItemType", "01")  # free of charge
    return element
