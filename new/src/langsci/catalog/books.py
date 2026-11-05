"""Per-book data that is not part of the catalog crawl: metalanguage, object language, editions, license.

The data lives in `data/books.toml` next to this module; edit that file, not Python code. Books that are not
listed there have the defaults (English, no single object language, not superseded, CC-BY 4.0).

    >>> from langsci.catalog.books import book
    >>> book(101).metalanguage
    'deu'
    >>> book(17).object_language.name
    'Pite Saami'

- `metalanguage`: ISO 639-3 code of the language the book is written in. The glosses and translations of the
  examples are in this language.
- `object_language`: set for books that treat exactly one language ("A grammar of Turkish"). All examples of such
  a book are assumed to be in that language.
- `superseded` / `superseded_by`: a newer edition exists; `superseded_by` names it when it is known.
- `license`: one of the license strings used in the catalog.
"""

import tomllib
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

DEFAULT_METALANGUAGE = "eng"
DEFAULT_LICENSE = "CC-BY 4.0"

_BOOK_KEYS = {"metalanguage", "object_language", "superseded", "superseded_by", "license"}
_LANGUAGE_KEYS = {"iso", "glottocode", "name"}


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

    @property
    def one_language(self) -> bool:
        return self.object_language is not None

    @property
    def cc_by(self) -> bool:
        """Whether the license is plain CC-BY (the only one that permits harvesting the examples)"""
        return self.license == DEFAULT_LICENSE


def _parse(raw: dict) -> dict[int, Book]:
    books = {}
    for key, fields in raw.get("books", {}).items():
        unknown = set(fields) - _BOOK_KEYS
        if unknown:
            raise ValueError(f"books.{key}: unknown keys {sorted(unknown)}")
        language = fields.get("object_language")
        if language is not None:
            unknown = set(language) - _LANGUAGE_KEYS
            if unknown:
                raise ValueError(f"books.{key}.object_language: unknown keys {sorted(unknown)}")
            language = Language(**language)
        superseded_by = fields.get("superseded_by")
        books[int(key)] = Book(
            id=int(key),
            metalanguage=fields.get("metalanguage", DEFAULT_METALANGUAGE),
            object_language=language,
            superseded=bool(fields.get("superseded", False)) or superseded_by is not None,
            superseded_by=superseded_by,
            license=fields.get("license", DEFAULT_LICENSE),
        )
    return books


@cache
def _raw() -> dict:
    with files("langsci.catalog").joinpath("data/books.toml").open("rb") as datafile:
        return tomllib.load(datafile)


@cache
def listed_books() -> dict[int, Book]:
    """The books of `books.toml`, by ID. Do not modify the result."""
    return _parse(_raw())


def metalanguage(iso: str) -> Language:
    """Glottocode and name of a metalanguage given by its ISO 639-3 code (`book(ID).metalanguage`)"""
    return Language(iso=iso, **_raw()["metalanguages"][iso])


def book(book_id: int) -> Book:
    """The data of a book; a book that is not listed has the defaults."""
    book_id = int(book_id)
    return listed_books().get(book_id) or Book(id=book_id)
