"""Per-book data that is not part of the catalog crawl: metalanguage, object language, editions, license.

The data lives in two CSV files in `data/` next to this module (UTF-8, header row; edit them in a spreadsheet or
a text editor, not in Python code):

`books.csv`, one row per book that differs from the defaults (English, no single object language, not
superseded, CC-BY 4.0). Empty cells mean "default".

    id                 book ID of langsci-press.org
    metalanguage       ISO 639-3 code of the language the book is written in (default: eng)
    object_iso         the three object_* columns are filled only for books that treat exactly ONE language
    object_glottocode  ("A grammar of Turkish"); all examples of such a book are assumed to be in that language.
    object_name        object_iso stays empty when the language has no ISO code of its own (e.g. a family)
    superseded         "yes" if a newer edition exists but is not recorded in superseded_by
    superseded_by      ID of the next edition (implies superseded)
    license            e.g. "CC-BY-SA 4.0" (default: CC-BY 4.0)
    note               free text
    series             "Open Text Collections" for the volumes of that series (their examples are not harvested from the TeX
                       sources, see `Book.otc`); empty for all other books

`metalanguages.csv`: the metalanguages in use, ISO 639-3 -> glottocode and name.

    >>> from langsci.catalog.books import book
    >>> book(101).metalanguage
    'deu'
    >>> book(17).object_language.name
    'Pite Saami'
"""

import csv
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

DEFAULT_METALANGUAGE = "eng"
DEFAULT_LICENSE = "CC-BY 4.0"
OTC_SERIES = "Open Text Collections"  # the series that has its own route into IMTVault (the OTC route, not the LangSci route)

_BOOK_COLUMNS = [
    "id",
    "metalanguage",
    "object_iso",
    "object_glottocode",
    "object_name",
    "superseded",
    "superseded_by",
    "license",
    "note",
    "series",
]
_METALANGUAGE_COLUMNS = ["iso", "glottocode", "name"]


@dataclass(frozen=True)
class Language:
    glottocode: str
    name: str
    iso: str | None = None  # None: the language has no ISO 639-3 code of its own (e.g. a family)


@dataclass(frozen=True)
class Book:
    id: int
    metalanguage: str = DEFAULT_METALANGUAGE
    object_language: Language | None = None
    superseded: bool = False
    superseded_by: int | None = None
    license: str = DEFAULT_LICENSE
    series: str = ""  # only the series that matter for the processing are recorded here, see `OTC_SERIES`

    @property
    def one_language(self) -> bool:
        return self.object_language is not None

    @property
    def cc_by(self) -> bool:
        """Whether the license is plain CC-BY (the only one that permits harvesting the examples)"""
        return self.license == DEFAULT_LICENSE

    @property
    def otc(self) -> bool:
        """Whether the book is a volume of Open Text Collections: its examples reach IMTVault through the OTC route only"""
        return self.series == OTC_SERIES


def _rows(lines, columns: list[str], name: str) -> list[dict[str, str]]:
    reader = csv.DictReader(lines)
    if reader.fieldnames != columns:
        raise ValueError(f"{name}: expected the columns {columns}, found {reader.fieldnames}")
    rows = []
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"{name}: line {reader.line_num} does not have {len(columns)} cells")
        rows.append({key: value.strip() for key, value in row.items()})
    return rows


def _parse_books(rows: list[dict[str, str]]) -> dict[int, Book]:
    books = {}
    for row in rows:
        book_id = int(row["id"])
        if book_id in books:
            raise ValueError(f"books.csv: book {book_id} is listed twice")
        language = None
        if row["object_glottocode"] or row["object_name"] or row["object_iso"]:
            if not (row["object_glottocode"] and row["object_name"]):
                raise ValueError(f"books.csv: book {book_id}: object language needs a glottocode and a name")
            language = Language(row["object_glottocode"], row["object_name"], row["object_iso"] or None)
        superseded_by = int(row["superseded_by"]) if row["superseded_by"] else None
        books[book_id] = Book(
            id=book_id,
            metalanguage=row["metalanguage"] or DEFAULT_METALANGUAGE,
            object_language=language,
            superseded=bool(row["superseded"]) or superseded_by is not None,
            superseded_by=superseded_by,
            license=row["license"] or DEFAULT_LICENSE,
            series=row["series"],
        )
    return books


def _read(name: str, columns: list[str]) -> list[dict[str, str]]:
    with files("langsci.catalog").joinpath("data", name).open(encoding="utf-8", newline="") as datafile:
        return _rows(datafile, columns, name)


@cache
def listed_books() -> dict[int, Book]:
    """The books of `books.csv`, by ID. Do not modify the result."""
    return _parse_books(_read("books.csv", _BOOK_COLUMNS))


@cache
def _metalanguages() -> dict[str, Language]:
    return {
        row["iso"]: Language(glottocode=row["glottocode"], name=row["name"], iso=row["iso"])
        for row in _read("metalanguages.csv", _METALANGUAGE_COLUMNS)
    }


def metalanguage(iso: str) -> Language:
    """Glottocode and name of a metalanguage given by its ISO 639-3 code (`book(ID).metalanguage`)"""
    return _metalanguages()[iso]


def book(book_id: int) -> Book:
    """The data of a book; a book that is not listed has the defaults."""
    book_id = int(book_id)
    return listed_books().get(book_id) or Book(id=book_id)


def edition_chains() -> list[tuple[int, ...]]:
    """The editions of every book that has a new edition, oldest first: `(25, 195, 255, 287, 380)`, from `superseded_by` in `books.csv`.
    Sorted by the ID of the first edition. A book that is the successor of two books, or a circle, is an error in the data."""
    successor = {b.id: b.superseded_by for b in listed_books().values() if b.superseded_by is not None}
    later = list(successor.values())
    if len(later) != len(set(later)):
        raise ValueError(f"books.csv: a book is the new edition of two books: {sorted(i for i in later if later.count(i) > 1)}")
    chains = []
    for first in sorted(set(successor) - set(later)):  # a book that is nobody's successor starts a chain
        chain = [first]
        while chain[-1] in successor:
            chain.append(successor[chain[-1]])
            if len(chain) > len(successor) + 1:
                raise ValueError(f"books.csv: editions of book {first} go in a circle")
        chains.append(tuple(chain))
    if sum(len(chain) - 1 for chain in chains) != len(successor):
        raise ValueError("books.csv: editions go in a circle")  # a chain without a first edition
    return chains
