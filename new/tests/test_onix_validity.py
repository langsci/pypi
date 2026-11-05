"""The ONIX generators against the official EDItEUR schemas, and the profile / dialect mechanism without schemas.

The validity tests need the schemas (`onixvalidate.fetch_schemas()` or the environment variable LANGSCI_ONIX_SCHEMAS), the
package lxml, and for ONIX 2.1 a JDK (`java`); they are skipped otherwise. The tests of the dialect table and of the profiles
do not need any of this.
"""

import dataclasses
import io
import shutil
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pytest

from langsci.catalog import recordsources
from langsci.catalog.export import onix, onixparts, onixtags, onixvalidate
from langsci.catalog.export.common import TRANSLATION_SERIES, serialize
from langsci.catalog.export.onixparts import SubjectScheme
from langsci.catalog.export.onixtags import REFERENCE, SHORT, SHORT_TAGS
from langsci.catalog.export.proquest import PROFILES, PROQUEST_21, PROQUEST_30, write_proquest
from langsci.catalog.export.scopus import SCOPUS, write_scopus
from langsci.catalog.export.vlb import VLB, write_vlb
from langsci.catalog.record import BookRecord

TOY = Path(__file__).parent / "data" / "toy_catalog.csv"
SENT = date(2026, 1, 2)

CONSUMERS = {
    "proquest-3.0": lambda directory, records: write_proquest(records, directory, "3.0", sent=SENT),
    "proquest-2.1": lambda directory, records: write_proquest(records, directory, "2.1", sent=SENT),
    "scopus": lambda directory, records: write_scopus(records, directory, sent=SENT),
    "vlb": lambda directory, records: write_vlb(records, directory, sent=SENT),
}
PROFILES_BY_CONSUMER = {"proquest-3.0": PROQUEST_30, "proquest-2.1": PROQUEST_21, "scopus": SCOPUS, "vlb": VLB}


@pytest.fixture(scope="module")
def records():
    return recordsources.read_csv(TOY)


def edge_cases(records) -> dict[str, BookRecord]:
    """Records with the optional data missing, as far as the generators must cope with it"""
    book = records[0]
    return {
        "only the required data": BookRecord(id=1, title="Bare", isbn_digital="9783999990118"),
        "no creators": dataclasses.replace(book, creators=()),
        "no year": dataclasses.replace(book, year="", publication_date=""),
        "year only": dataclasses.replace(book, publication_date=""),
        "no DOI and no abstract": dataclasses.replace(book, doi="", abstract=""),
        "no series": dataclasses.replace(book, series="", series_number="", series_issn=""),
        "series without number": dataclasses.replace(book, series_number=""),
        "French, CC-BY-SA": dataclasses.replace(book, metalanguage="fra", license="CC-BY-SA 4.0"),
        "orcid and edited volume": records[1],
        "ORCID": records[2],
    }


def require_validator(release: str) -> None:
    pytest.importorskip("lxml", reason="lxml is needed to validate ONIX (extra `onix`)")
    if not onixvalidate.schemas_available():
        pytest.skip(f"ONIX schemas not found in {onixvalidate.default_dir()}: onixvalidate.fetch_schemas() or LANGSCI_ONIX_SCHEMAS")
    if release == "2.1" and shutil.which("java") is None:
        pytest.skip("ONIX 2.1 is validated by the JDK (java 11 or newer); java was not found")


def release_of(consumer: str) -> str:
    return PROFILES_BY_CONSUMER[consumer].release


# --- validity against the schemas ------------------------------------------------------------


@pytest.mark.parametrize("consumer", CONSUMERS)
def test_every_toy_book_is_valid_for_every_consumer(consumer, records, tmp_path):
    require_validator(release_of(consumer))
    written = CONSUMERS[consumer](tmp_path, records)
    assert len(written) == len(records) == 8
    for record in written:
        path = tmp_path / f"{record.isbn_digital}.xml"
        assert onixvalidate.validate_file(path) == [], f"{consumer}: book {record.id}"


@pytest.mark.parametrize("consumer", CONSUMERS)
def test_books_with_missing_optional_data_are_valid(consumer, records):
    require_validator(release_of(consumer))
    profile = PROFILES_BY_CONSUMER[consumer]
    for name, record in edge_cases(records).items():
        assert onixvalidate.validate_bytes(serialize(onix.build_onix(record, profile, SENT))) == [], f"{consumer}: {name}"


def validate_with_xsd(data: bytes, xsd: Path) -> list[str]:
    from lxml import etree

    schema = etree.XMLSchema(etree.parse(str(xsd)))
    schema.validate(etree.parse(io.BytesIO(data)))
    return [f"line {error.line}: {error.message}" for error in schema.error_log]


@pytest.mark.parametrize(
    "release, dialect, xsd",
    [
        ("3.0", SHORT, "3.0/ONIX_BookProduct_3.0_short.xsd"),
        ("3.1", REFERENCE, "3.1/ONIX_BookProduct_3.1_reference.xsd"),
        ("3.1", SHORT, "3.1/ONIX_BookProduct_3.1_short.xsd"),
        ("3.0", REFERENCE, "3.0/ONIX_BookProduct_3.0_reference.xsd"),
    ],
    ids=["3.0-short", "3.1-reference", "3.1-short", "3.0-reference"],
)
def test_every_release_and_dialect_of_the_dialect_layer_is_valid(release, dialect, xsd, records):
    """All four combinations, not only those the consumers use (`onixvalidate` knows three of them), with the XSD itself"""
    require_validator(release)
    path = onixvalidate.schema_dir() / xsd
    if not path.is_file():
        pytest.skip(f"{path} not found")
    profile = dataclasses.replace(PROQUEST_30, release=release, dialect=dialect)
    cases = [*records, *edge_cases(records).values()]
    for record in cases:
        assert validate_with_xsd(serialize(onix.build_onix(record, profile, SENT)), path) == [], record.title


def test_the_short_tag_table_agrees_with_the_schemas():
    """`SHORT_TAGS` against the attributes `refname` and `shortname` that the EDItEUR schema declares for every element"""
    require_validator("3.1")
    from lxml import etree

    xs = "{http://www.w3.org/2001/XMLSchema}"
    root = etree.parse(str(onixvalidate.schema_dir() / "3.1" / "ONIX_BookProduct_3.1_reference.xsd")).getroot()
    declared = {}
    for node in root.iter(f"{xs}element", f"{xs}complexType"):
        names = {
            attribute.get("name"): next(iter(attribute.iter(f"{xs}enumeration"))).get("value")
            for attribute in node.iter(f"{xs}attribute")
            if attribute.get("name") in ("refname", "shortname")
        }
        if len(names) == 2:
            declared[names["refname"]] = names["shortname"]
    assert len(declared) > 400  # the whole schema
    assert {name: tag for name, tag in SHORT_TAGS.items() if declared.get(name) != tag} == {}


# --- the dialect table (no schemas needed) ---------------------------------------------------


def reference_tags(profile, records) -> set[str]:
    """Every element name the builders write for the profile, in reference names"""
    plain = dataclasses.replace(profile, dialect=REFERENCE)
    return {element.tag for record in records for element in onix.build_onix(record, plain, SENT).iter()}


def test_every_reference_name_the_builders_write_has_a_short_tag(records):
    used = set()
    for profile in (PROQUEST_30, SCOPUS, VLB):
        # a profile with everything switched on, to reach every composite
        full = dataclasses.replace(profile, release="3.1", product_contact=VLB.product_contact, cover=True, imprint=True, orcid=True)
        used |= reference_tags(full, [*records, *edge_cases(records).values()])
    assert used - set(SHORT_TAGS) == set()
    assert set(SHORT_TAGS) - used == set(), "the table lists elements nobody writes"
    assert len(set(SHORT_TAGS.values())) == len(SHORT_TAGS)  # a short tag stands for one reference name only


def test_the_short_message_is_the_reference_message_in_other_tags(records):
    """One builder for both dialects: the two trees have the same shape, text and attributes; only the tags differ"""
    long_form = dataclasses.replace(VLB, dialect=REFERENCE)
    inverse = {tag: name for name, tag in SHORT_TAGS.items()}
    for record in records:
        reference = onix.build_onix(record, long_form, SENT)
        short = onix.build_onix(record, VLB, SENT)
        assert [e.tag for e in reference.iter()] == [inverse[e.tag] for e in short.iter()]
        assert [(e.text, sorted(a for a in e.attrib.items() if a[0] != "xmlns")) for e in reference.iter()] == [
            (e.text, sorted(a for a in e.attrib.items() if a[0] != "xmlns")) for e in short.iter()
        ]


def test_dialects_and_namespaces():
    assert REFERENCE.tag("ProductIdentifier") == "ProductIdentifier"
    assert SHORT.tag("ProductIdentifier") == "productidentifier" and SHORT.tag("IDValue") == "b244"
    with pytest.raises(KeyError):
        SHORT.tag("NoSuchElement")
    assert onixtags.namespace("3.0", REFERENCE) == "http://ns.editeur.org/onix/3.0/reference"
    assert onixtags.namespace("3.1", SHORT) == "http://ns.editeur.org/onix/3.1/short"
    with pytest.raises(ValueError, match="no ONIX 4.0 message"):
        onixtags.namespace("4.0", SHORT)


def test_to_dialect_renames_in_place_and_declares_the_namespace():
    root = ET.fromstring("<ONIXMessage release='3.1'><Header><SentDateTime>20260102</SentDateTime></Header></ONIXMessage>")
    assert onixtags.to_dialect(root, "3.1", SHORT) is root
    assert ET.tostring(root, encoding="unicode") == (
        '<ONIXmessage release="3.1" xmlns="http://ns.editeur.org/onix/3.1/short"><header><x307>20260102</x307></header></ONIXmessage>'
    )
    with pytest.raises(KeyError):
        onixtags.to_dialect(ET.fromstring("<ONIXMessage><Bogus/></ONIXMessage>"), "3.1", SHORT)


# --- profiles (no schemas needed) ------------------------------------------------------------


def addressee(root: ET.Element) -> str | None:
    return onix_text(root, "AddresseeName")


def onix_text(root: ET.Element, name: str) -> str | None:
    """Text of the first element with the reference `name` in a tree built with reference names"""
    element = root.find(f".//{name}")
    return None if element is None else element.text


def test_a_new_consumer_is_a_profile(records, tmp_path):
    """The example of the module docstring of `langsci.catalog.export.onix`"""
    example = onixparts.Profile(addressee="Example Library Service", release="3.1", dialect=SHORT, biographies=False, cover=False)
    written = onix.write_onix(records, tmp_path / "example_onix", example, SENT)
    assert len(written) == 8 and len(list((tmp_path / "example_onix").glob("*.xml"))) == 8
    root = ET.parse(tmp_path / "example_onix" / "9783999990415.xml").getroot()
    ns = "{http://ns.editeur.org/onix/3.1/short}"
    assert root.tag == f"{ns}ONIXmessage"
    assert root.findtext(f"./{ns}header/{ns}addressee/{ns}x300") == "Example Library Service"
    assert root.find(f".//{ns}b044") is None  # no biographies
    assert root.find(f".//{ns}supportingresource") is None  # no cover


def test_profiles_change_the_message_where_the_consumers_differ(records):
    book = records[0]
    base = onix.build_onix(book, PROQUEST_30, SENT)
    assert addressee(base) == "ProQuest"
    assert addressee(onix.build_onix(book, dataclasses.replace(PROQUEST_30, addressee="Elsewhere"), SENT)) == "Elsewhere"
    assert addressee(onix.build_onix(book, dataclasses.replace(PROQUEST_30, addressee=None), SENT)) is None
    assert addressee(onix.build_onix(book, SCOPUS, SENT)) == "Scopus"
    # the two real consumers of ONIX 3.0 differ in the addressee only
    assert [e.tag for e in base.iter()] == [e.tag for e in onix.build_onix(book, SCOPUS, SENT).iter()]
    assert base.find(".//Contributor/BiographicalNote") is not None
    no_bio = onix.build_onix(book, dataclasses.replace(PROQUEST_30, biographies=False), SENT)
    assert no_bio.find(".//BiographicalNote") is None
    assert base.find(".//SupportingResource") is not None
    assert onix.build_onix(book, dataclasses.replace(PROQUEST_30, cover=False), SENT).find(".//SupportingResource") is None


def test_profile_choices_reach_the_message(records):
    book = records[0]
    custom = dataclasses.replace(
        PROQUEST_30,
        product_form="EA",
        product_form_detail="E101",
        subjects=(SubjectScheme("93", "CF", "1.6", "Linguistics", source="Publisher"),),
        audience_code="",
        audience_description="scholars",
        open_access_text="Free: {license}",
        identifiers=(("15", "isbn_digital"),),
        record_reference_prefix="x-",
        datestamp=True,
        series_number_in_title=True,
    )
    root = onix.build_onix(book, custom, SENT)
    assert onix_text(root, "ProductForm") == "EA" and onix_text(root, "ProductFormDetail") == "E101"
    assert [(e.find("SubjectSchemeIdentifier").text, e.find("SubjectHeadingText").text, e.get("sourcename")) for e in root.iter("Subject")] == [
        ("93", "Linguistics", "Publisher")
    ]
    assert root.find(".//Audience") is None and onix_text(root, "AudienceDescription") == "scholars"
    assert [e.find("Text").text for e in root.iter("TextContent")][-1] == "Free: CC-BY 4.0"
    assert [e.text for e in root.findall("./Product/ProductIdentifier/IDValue")] == [book.isbn_digital]
    assert onix_text(root, "RecordReference") == "x-9001" and root.find("./Product").get("datestamp") == "20260102"
    assert root.find(".//Collection/CollectionSequence") is None  # the number is a title element of its own
    assert [e.text for e in root.findall(".//Collection/TitleDetail/TitleElement/PartNumber")] == ["98"]


def test_the_subject_code_may_depend_on_the_book(records):
    translation = dataclasses.replace(records[0], series=TRANSLATION_SERIES)

    def codes(book):
        return [e.text for e in onix.build_onix(book, PROQUEST_30, SENT).iter("SubjectCode")]

    assert codes(records[0]) == ["LAN009000", "9561"] and codes(translation) == ["LAN023000", "9561"]


def test_a_profile_that_cannot_exist_is_refused():
    with pytest.raises(ValueError, match="no ONIX 3.2 message"):
        onixparts.Profile(release="3.2")
    with pytest.raises(ValueError, match="2.1 has reference names only"):
        onixparts.Profile(release="2.1", dialect=SHORT)
    with pytest.raises(ValueError, match="needs ONIX 3.1"):
        onixparts.Profile(release="3.0", product_contact=VLB.product_contact)


def test_consumer_profiles_state_their_release_and_dialect():
    assert (PROQUEST_30.release, PROQUEST_30.dialect) == ("3.0", REFERENCE) and PROQUEST_21.release == "2.1"
    assert (SCOPUS.release, SCOPUS.dialect) == ("3.0", REFERENCE) and (VLB.release, VLB.dialect) == ("3.1", SHORT)
    assert PROFILES == {"3.0": PROQUEST_30, "2.1": PROQUEST_21}
    with pytest.raises(KeyError):
        write_proquest([], "unused", "9.9")
