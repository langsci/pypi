"""The per-book data in catalog/data/books.toml and its loader."""

import re

import pytest

from langsci.catalog import books
from langsci.catalog.books import Language, book, listed_books, metalanguage


def test_unlisted_book_has_the_defaults():
    unlisted = book(999999)
    assert unlisted == books.Book(id=999999)
    assert (unlisted.metalanguage, unlisted.object_language, unlisted.superseded, unlisted.license) == (
        "eng",
        None,
        False,
        "CC-BY 4.0",
    )


def test_id_may_be_given_as_text():
    # the scripts take the book ID from the command line
    assert book("101") == book(101)
    assert book("101").metalanguage == "deu"


def test_one_language_book():
    pite_saami = book(17)
    assert pite_saami.one_language
    assert pite_saami.object_language == Language(glottocode="pite1240", name="Pite Saami", iso="sje")
    assert not book(101).one_language


def test_language_without_iso_code():
    celtic = book(483).object_language
    assert celtic.iso is None and celtic.glottocode == "celt1248" and celtic.name == "Celtic"


def test_editions():
    assert book(22).superseded and book(22).superseded_by == 157
    assert not book(157).superseded
    # superseded, successor not recorded
    assert book(109).superseded and book(109).superseded_by is None


def test_non_cc_by_license():
    assert not book(148).cc_by and book(148).license == "CC-BY-SA 4.0"
    assert book(1).cc_by


def test_metalanguage_has_glottocode_and_name():
    assert metalanguage("deu") == Language(iso="deu", glottocode="stan1295", name="German")


def test_every_metalanguage_in_use_is_described():
    for listed in listed_books().values():
        metalanguage(listed.metalanguage)


def test_data_is_well_formed():
    for book_id, listed in listed_books().items():
        if listed.object_language:
            language = listed.object_language
            assert re.fullmatch(r"[a-z]{4}[0-9]{4}", language.glottocode), book_id
            assert language.iso is None or re.fullmatch(r"[a-z]{3}", language.iso), book_id
            assert language.name == language.name.strip() and language.name, book_id
        assert re.fullmatch(r"[a-z]{3}", listed.metalanguage), book_id
        if listed.superseded_by is not None:
            assert listed.superseded
            assert listed.superseded_by != book_id


def test_unknown_keys_are_refused():
    with pytest.raises(ValueError, match="unknown keys"):
        books._parse({"books": {"1": {"metalangauge": "deu"}}})
    with pytest.raises(ValueError, match="unknown keys"):
        books._parse({"books": {"1": {"object_language": {"glottocode": "abcd1234", "nam": "x"}}}})
