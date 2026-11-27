"""One source-independent metadata record per book, consumed by every exporter in `langsci.catalog.export`.

The record is filled by a source (`langsci.catalog.recordsources`: the langsci-press.org crawler or a CSV file);
the exporters (EBSCO, KU, ProQuest, Scopus, VLB, catalog table) only read it. ISBNs are stored without hyphens.

    >>> from langsci.catalog.record import is_valid_isbn13, isbn13_check_digit
    >>> isbn13_check_digit("978399999001")
    '9'
    >>> is_valid_isbn13("9783999990019"), is_valid_isbn13("9783999990018")
    (True, False)
"""

import re
from dataclasses import dataclass

AUTHOR = "author"
EDITOR = "editor"
ROLES = (AUTHOR, EDITOR)

DEFAULT_METALANGUAGE = "eng"
DEFAULT_LICENSE = "CC-BY 4.0"

_LICENSE = re.compile(r"CC[- ](?P<terms>BY(?:-[A-Z]{2})*)\s+(?P<version>[0-9]\.[0-9])")

# ISO 639-2/B codes that differ from the ISO 639-3 code (the bibliographic codes of ISO 639-2). Book metalanguages are
# ISO 639-3 (`langsci.catalog.books`), the distributors want ISO 639-2/B (KU, EBSCO language sheet, ONIX code list 74).
# Mandarin (cmn) is a member of the 639-2 macrolanguage "chi".
ISO639_3_TO_2B = {
    "sqi": "alb", "hye": "arm", "eus": "baq", "mya": "bur", "zho": "chi", "ces": "cze", "nld": "dut", "fra": "fre",
    "kat": "geo", "deu": "ger", "ell": "gre", "isl": "ice", "mkd": "mac", "mri": "mao", "msa": "may", "fas": "per",
    "ron": "rum", "slk": "slo", "bod": "tib", "cym": "wel", "cmn": "chi",
}  # fmt: skip


def iso639_2b(iso639_3: str) -> str:
    """The ISO 639-2/B code of an ISO 639-3 language code (the code itself if the two are identical)"""
    return ISO639_3_TO_2B.get(iso639_3, iso639_3)


def isbn13_check_digit(first12: str) -> str:
    """The check digit for the first 12 digits of an ISBN-13"""
    if not re.fullmatch(r"[0-9]{12}", first12):
        raise ValueError(f"expected 12 digits, got {first12!r}")
    total = sum(int(digit) * (3 if position % 2 else 1) for position, digit in enumerate(first12))
    return str((10 - total % 10) % 10)


def is_valid_isbn13(isbn: str) -> bool:
    """Whether the text is 13 digits (no hyphens) with a correct check digit"""
    return bool(re.fullmatch(r"[0-9]{13}", isbn)) and isbn13_check_digit(isbn[:12]) == isbn[12]


def split_name(name: str) -> tuple[str, str]:
    """(first names, last name) of a display name "Jane Q. Doe": the last word is the last name. Multi-word last
    names ("De Smet") cannot be told apart; give the creators of the record explicitly if that matters."""
    words = name.split()
    return " ".join(words[:-1]), words[-1] if words else ""


@dataclass(frozen=True)
class Creator:
    first_name: str
    last_name: str
    role: str = AUTHOR  # AUTHOR or EDITOR
    biosketch: str = ""
    orcid: str = ""  # 0000-0002-1825-0097

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError(f"role {self.role!r} is not one of {ROLES}")

    @property
    def inverted(self) -> str:
        """"Doe, Jane" """
        return f"{self.last_name}, {self.first_name}" if self.first_name else self.last_name

    @property
    def display(self) -> str:
        """"Jane Doe" """
        return f"{self.first_name} {self.last_name}" if self.first_name else self.last_name


@dataclass(frozen=True)
class Chapter:
    title: str
    authors: tuple[str, ...] = ()


@dataclass(frozen=True)
class BookRecord:
    id: int
    title: str
    subtitle: str = ""
    creators: tuple[Creator, ...] = ()
    year: str = ""  # publication year of this edition, YYYY
    publication_date: str = ""  # YYYY-MM-DD, empty if unknown
    edition: int = 1
    isbn_digital: str = ""  # PDF; every exporter except the catalog table needs it
    isbn_softcover: str = ""
    isbn_hardcover: str = ""
    doi: str = ""
    series: str = ""
    series_number: str = ""
    series_issn: str = ""
    pages: int | None = None
    abstract: str = ""
    pdf_url: str = ""  # direct link to the open access PDF
    chapters: tuple[Chapter, ...] = ()
    metalanguage: str = DEFAULT_METALANGUAGE  # ISO 639-3, see langsci.catalog.books
    object_language: str = ""  # glottocode; set only for books that treat exactly ONE language
    license: str = DEFAULT_LICENSE
    superseded: bool = False
    superseded_by: int | None = None  # ID of the next edition

    @property
    def edited(self) -> bool:
        """An edited volume: the first creator is an editor"""
        return bool(self.creators) and self.creators[0].role == EDITOR

    @property
    def full_title(self) -> str:
        return f"{self.title}: {self.subtitle}" if self.subtitle else self.title

    @property
    def published_year(self) -> int | None:
        """The year of publication: from the publication date, else the year; None for "Forthcoming" and unknown"""
        for text in (self.publication_date, self.year):
            if re.match(r"[0-9]{4}", text):
                return int(text[:4])
        return None

    @property
    def print_isbns(self) -> tuple[str, ...]:
        return tuple(isbn for isbn in (self.isbn_softcover, self.isbn_hardcover) if isbn)

    @property
    def language_2b(self) -> str:
        """The metalanguage as ISO 639-2/B code"""
        return iso639_2b(self.metalanguage)

    @property
    def shop_url(self) -> str:
        return f"https://langsci-press.org/catalog/book/{self.id}"

    @property
    def cover_url(self) -> str:
        return f"https://langsci-press.org/$$$call$$$/submission/cover/cover?submissionId={self.id}"

    @property
    def license_code(self) -> str:
        """"CC-BY-SA" for "CC-BY-SA 4.0" """
        return self.license.rsplit(" ", 1)[0] if _LICENSE.fullmatch(self.license) else self.license

    @property
    def license_url(self) -> str:
        """"https://creativecommons.org/licenses/by-sa/4.0" for "CC-BY-SA 4.0" """
        match = _LICENSE.fullmatch(self.license)
        if match is None:
            raise ValueError(f"book {self.id}: cannot make a Creative Commons URL from the license {self.license!r}")
        return f"https://creativecommons.org/licenses/{match['terms'].lower()}/{match['version']}"

    def problems(self) -> list[str]:
        """What is wrong with the record, as readable messages. Missing optional data is not a problem."""
        found = []
        if not self.title:
            found.append("no title")
        if not self.creators:
            found.append("no creators")
        for label, isbn in (("digital", self.isbn_digital), ("softcover", self.isbn_softcover), ("hardcover", self.isbn_hardcover)):
            if isbn and not is_valid_isbn13(isbn):
                found.append(f"{label} ISBN {isbn!r} is not a valid ISBN-13")
        if not self.isbn_digital:
            found.append("no digital ISBN")
        if self.license != "" and not _LICENSE.fullmatch(self.license):
            found.append(f"license {self.license!r} is not of the form 'CC-BY 4.0'")
        return found
