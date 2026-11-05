"""Tag dialects of ONIX 3: reference names and short tags.

ONIX 3 has two spellings of the same message: with reference names (`<ProductIdentifier><ProductIDType>`) and with short
tags (`<productidentifier><b221>`). The generators write reference names; `to_dialect` renames the elements for the
dialect of the consumer and declares the namespace of the release. `SHORT_TAGS` lists the elements the generators use; it
is taken from the `shortname` attributes of the EDItEUR schema and checked against it by the tests.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass(frozen=True)
class Dialect:
    name: str
    tags: dict[str, str] | None = None  # reference name -> tag; None: the reference names themselves

    def tag(self, reference_name: str) -> str:
        """The tag of an element in this dialect; KeyError for a reference name without short tag"""
        return reference_name if self.tags is None else self.tags[reference_name]


SHORT_TAGS: dict[str, str] = {
    "Addressee": "addressee", "AddresseeName": "x300", "Audience": "audience", "AudienceCodeType": "b204",
    "AudienceCodeValue": "b206", "AudienceDescription": "b207", "BiographicalNote": "b044",
    "CityOfPublication": "b209", "CollateralDetail": "collateraldetail", "Collection": "collection",
    "CollectionIDType": "x344", "CollectionIdentifier": "collectionidentifier",
    "CollectionSequence": "collectionsequence", "CollectionSequenceNumber": "x481", "CollectionSequenceType": "x479",
    "CollectionType": "x329", "ContactName": "x299", "ContentAudience": "x427", "Contributor": "contributor",
    "ContributorRole": "b035", "CopyrightStatement": "copyrightstatement", "CopyrightType": "x512",
    "CopyrightYear": "b087", "CountryCode": "b251", "CountryOfPublication": "b083", "Date": "b306",
    "DescriptiveDetail": "descriptivedetail", "EditionNumber": "b057", "EmailAddress": "j272",
    "EpubLicense": "epublicense", "EpubLicenseExpression": "epublicenseexpression",
    "EpubLicenseExpressionLink": "x510", "EpubLicenseExpressionType": "x508", "EpubLicenseName": "x511",
    "Extent": "extent", "ExtentType": "b218", "ExtentUnit": "b220", "ExtentValue": "b219", "FeatureValue": "x439",
    "Header": "header", "IDValue": "b244", "Imprint": "imprint", "ImprintName": "b079", "KeyNames": "b040",
    "Language": "language", "LanguageCode": "b252", "LanguageRole": "b253", "LocationName": "j349",
    "MainSubject": "x425", "Measure": "measure", "MeasureType": "x315", "MeasureUnitCode": "c095",
    "Measurement": "c094", "NameIDType": "x415", "NameIdentifier": "nameidentifier", "NamesBeforeKey": "b039",
    "NotificationType": "a002", "ONIXMessage": "ONIXmessage", "PartNumber": "x410", "PersonName": "b036",
    "PersonNameInverted": "b037", "PostalCode": "x590", "Product": "product", "ProductAvailability": "j396",
    "ProductComposition": "x314", "ProductContact": "productcontact", "ProductContactName": "x484",
    "ProductContactRole": "x482", "ProductForm": "b012", "ProductFormDetail": "b333", "ProductIDType": "b221",
    "ProductIdentifier": "productidentifier", "ProductRelationCode": "x455", "ProductSupply": "productsupply",
    "Publisher": "publisher", "PublisherIDType": "x447", "PublisherIdentifier": "publisheridentifier",
    "PublisherName": "b081", "PublishingDate": "publishingdate", "PublishingDateRole": "x448",
    "PublishingDetail": "publishingdetail", "PublishingRole": "b291", "PublishingStatus": "b394",
    "RecordReference": "a001", "RecordSourceIDType": "x311", "RecordSourceIdentifier": "recordsourceidentifier",
    "RecordSourceName": "a197", "RecordSourceType": "a194", "RelatedMaterial": "relatedmaterial",
    "RelatedProduct": "relatedproduct", "ResourceContentType": "x436", "ResourceForm": "x441",
    "ResourceLink": "x435", "ResourceMode": "x437", "ResourceVersion": "resourceversion",
    "ResourceVersionFeature": "resourceversionfeature", "ResourceVersionFeatureType": "x442", "Sender": "sender",
    "SenderIDType": "m379", "SenderIdentifier": "senderidentifier", "SenderName": "x298", "SentDateTime": "x307",
    "SequenceNumber": "b034", "StreetAddress": "x552", "Subject": "subject", "SubjectCode": "b069",
    "SubjectHeadingText": "b070", "SubjectSchemeIdentifier": "b067", "SubjectSchemeVersion": "b068",
    "Subtitle": "b029", "Supplier": "supplier", "SupplierIDType": "j345", "SupplierIdentifier": "supplieridentifier",
    "SupplierName": "j137", "SupplierRole": "j292", "SupplyDetail": "supplydetail",
    "SupportingResource": "supportingresource", "Text": "d104", "TextContent": "textcontent", "TextType": "x426",
    "TitleDetail": "titledetail", "TitleElement": "titleelement", "TitleElementLevel": "x409", "TitleText": "b203",
    "TitleType": "b202", "UnpricedItemType": "j192", "Website": "website", "WebsiteLink": "b295",
    "WebsiteRole": "b367",
}  # fmt: skip

REFERENCE = Dialect("reference")
SHORT = Dialect("short", SHORT_TAGS)

# (release, dialect) -> XML namespace of the root element
NAMESPACES = {
    ("3.0", "reference"): "http://ns.editeur.org/onix/3.0/reference",
    ("3.0", "short"): "http://ns.editeur.org/onix/3.0/short",
    ("3.1", "reference"): "http://ns.editeur.org/onix/3.1/reference",
    ("3.1", "short"): "http://ns.editeur.org/onix/3.1/short",
}


def namespace(release: str, dialect: Dialect) -> str:
    """The namespace of an ONIX 3 message; ValueError for a release or dialect that does not exist"""
    try:
        return NAMESPACES[release, dialect.name]
    except KeyError:
        raise ValueError(f"no ONIX {release} message in the dialect {dialect.name!r}") from None


def to_dialect(root: ET.Element, release: str, dialect: Dialect) -> ET.Element:
    """Rename every element of a tree written with reference names for the dialect and declare the namespace (in place)"""
    ns = namespace(release, dialect)
    for element in root.iter():
        element.tag = dialect.tag(element.tag)
    root.set("xmlns", ns)
    return root
