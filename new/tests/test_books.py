"""The per-book data in catalog/data/books.csv and its loader."""

import re

import pytest

from langsci.catalog import books
from langsci.catalog.books import Language, book, edition_chains, listed_books, metalanguage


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
    assert book(241).superseded and book(241).superseded_by is None


def test_successive_editions_of_a_one_language_book_treat_the_same_language():
    # The Verb in Nyakyusa: 141 (first edition) -> 297 (second edition)
    assert book(141).superseded_by == 297
    assert book(141).object_language == book(297).object_language
    assert book(109).superseded_by == 513 and book(109).object_language == book(513).object_language
    assert book(295).superseded_by == 549 and book(295).superseded


def test_the_volumes_of_open_text_collections_are_marked_by_their_series():
    # Komnzo, Muyu, Hewramî, Jarawara, Ende, Modole, Kilmeri, Even texts, the forthcoming Karas volume, the Portuguese Jarawara
    # texts (594) and the second Hewramî collection (624)
    assert [b.id for b in listed_books().values() if b.otc] == [480, 521, 531, 537, 541, 542, 544, 562, 586, 594, 624]
    assert {b.series for b in listed_books().values()} == {"", books.OTC_SERIES}
    assert not book(212).otc and not book(517).otc  # the grammars of Komnzo and Hewramî are LangSci books
    # 594 is the Portuguese translation of the Jarawara texts (537)
    assert book(594).metalanguage == "por" and book(594).object_language == book(537).object_language


def test_edition_chains_are_made_from_superseded_by():
    assert edition_chains() == [
        (22, 157), (25, 195, 255, 287, 380), (46, 101, 224), (109, 513), (141, 297), (144, 231, 359), (149, 234), (251, 410), (295, 549),
    ]  # fmt: skip
    assert all(book(chain[0]).superseded_by == chain[1] for chain in edition_chains())


def test_a_book_that_is_the_new_edition_of_two_books_or_editions_in_a_circle_are_refused(monkeypatch):
    def listed(successors):
        return {i: books.Book(id=i, superseded=True, superseded_by=s) for i, s in successors.items()}

    monkeypatch.setattr(books, "listed_books", lambda: listed({1: 3, 2: 3}))
    with pytest.raises(ValueError, match="new edition of two books"):
        books.edition_chains()
    monkeypatch.setattr(books, "listed_books", lambda: listed({1: 2, 2: 1}))
    with pytest.raises(ValueError, match="circle"):
        books.edition_chains()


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


def test_wrong_columns_are_refused():
    with pytest.raises(ValueError, match="expected the columns"):
        books._rows(["id,metalangauge", "1,deu"], books._BOOK_COLUMNS, "books.csv")


def test_row_with_missing_cells_is_refused():
    header = ",".join(books._BOOK_COLUMNS)
    with pytest.raises(ValueError, match="does not have"):
        books._rows([header, "1,deu"], books._BOOK_COLUMNS, "books.csv")


def test_object_language_needs_glottocode_and_name():
    row = dict.fromkeys(books._BOOK_COLUMNS, "")
    row.update(id="1", object_iso="eng")
    with pytest.raises(ValueError, match="glottocode and a name"):
        books._parse_books([row])


def test_a_book_may_be_listed_once_only():
    row = dict.fromkeys(books._BOOK_COLUMNS, "")
    row["id"] = "1"
    with pytest.raises(ValueError, match="listed twice"):
        books._parse_books([row, row])
