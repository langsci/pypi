import pytest

from langsci.bib.bibtools import Record, normalize

BOOK = "@book{Smith2001,\n  author = {Smith, John},\n  title = {A grammar},\n  year = {2001},\n  publisher = {CUP}\n}\n"
SECOND = "\n@book{Jones2002,\n  author = {Jones, Mary},\n  title = {Another grammar},\n  year = {2002},\n  publisher = {CUP}\n}\n"


def keys(bib: str) -> list[str]:
    return [line.split("{")[1].rstrip(",") for line in bib.splitlines() if line.startswith("@")]


def test_first_record_of_a_file_is_normalized_like_the_others():
    out = normalize(BOOK + SECOND)
    assert sorted(keys(out)) == ["Jones2002", "Smith2001"]
    assert "title = {{A} grammar}" in out or "title = {A grammar}" in out
    assert "  author = " not in out  # the verbatim two-space indentation of the input is gone


def test_preamble_before_the_first_record_is_kept():
    out = normalize("% my bibliography\n" + BOOK)
    assert out.startswith("% my bibliography\n")
    assert keys(out) == ["Smith2001"]


def test_record_without_author_and_editor_is_kept():
    out = normalize("@misc{Anon1999,\n  title = {A note},\n  year = {1999}\n}\n" + SECOND)
    assert sorted(keys(out)) == ["Anon1999", "Jones2002"]


def test_unparsable_record_is_kept_verbatim_and_a_bare_at_sign_is_dropped():
    broken = "@book{Broken2000,\n  title = {x},\n  nofield\n}"
    out = normalize(SECOND + "\n" + broken + "\n\n@\n")
    assert broken in out
    assert "\n@\n" not in out and not out.rstrip().endswith("@")


def test_non_entry_records_are_kept():
    out = normalize(SECOND + '\n@string{foo = "bar"}\n')
    assert '@string{foo = "bar"}' in out


def test_restrict_matches_cited_key_after_the_key_was_renamed():
    two_authors = "@book{smith2001,\n  author = {Smith, John and Doe, Jane},\n  title = {T},\n  year = {2001},\n  publisher = {CUP}\n}\n"
    out = normalize(SECOND + "\n" + two_authors, inkeysd={"smith2001": True}, restrict=True)
    assert keys(out) == ["smithDoe2001"]
    assert "ids = {smith2001}" in out


def test_duplicate_keys_are_reported_per_call_not_across_calls():
    seen: dict = {}
    first = Record(BOOK[1:], bibtexformat=True, keys=seen)
    again = Record(BOOK[1:], bibtexformat=True, keys=seen)
    other_file = Record(BOOK[1:], bibtexformat=True)
    assert first.errors == [] or all("duplicate" not in e for e in first.errors)
    assert any("duplicate key Smith2001" in e for e in again.errors)
    assert all("duplicate" not in e for e in other_file.errors)


def test_default_arguments_are_not_shared_between_records():
    a = Record(BOOK[1:], bibtexformat=True)
    b = Record(BOOK[1:], bibtexformat=True)
    assert a.inkeysd is not b.inkeysd and a.reporting is not b.reporting


def test_record_with_quotation_marks_is_reported_and_kept_verbatim(capsys):
    rec = '@book{Smith2001,\n  author = "Smith, John",\n  title = {A grammar},\n  year = {2001},\n  publisher = {CUP}\n}'
    out = normalize(SECOND + "\n" + rec)
    assert rec in out
    printed = capsys.readouterr().out
    assert "quotation marks" in printed and "author" in printed


def test_braces_only_record_gives_no_message(capsys):
    normalize(BOOK)
    assert "could not parse" not in capsys.readouterr().out


def test_bare_integers_do_not_swallow_the_next_field():
    rec = Record(
        "article{Jones2002,\n  author = {Jones, Mary},\n  title = {T},\n  journal = {J},\n  volume = 12,\n  number = 3,\n  year = 2002,\n  pages = {1--2}\n}\n",
        bibtexformat=True,
    )
    assert rec.fields["volume"] == "{12}"
    assert rec.fields["number"] == "{3}"
    assert rec.fields["year"] == "{2002}"
    assert rec.fields["pages"] == "{1--2}"
    assert rec.errors == []


@pytest.mark.parametrize(
    "author",
    [
        '"John Smith"',
        '"John} Smith"',
        '"John\n  Smith"',
        '"John" # " Smith"',
        "jan",
    ],
)
def test_anything_but_braces_or_integer_is_kept_verbatim(author):
    rec = "@book{Smith2001,\n  author = %s,\n  title = {T},\n  year = {2001}\n}" % author
    assert rec in normalize(SECOND + "\n" + rec)


def test_record_without_any_field_is_kept_verbatim():
    rec = "@book{Empty2000,\n}"
    out = normalize(SECOND + "\n" + rec)
    assert rec in out and "biberror" not in out


def test_unspaced_bare_integers_and_month_macros_are_converted_to_numbers():
    rec = Record(
        "article{Jones2002,\n  author = {Jones, Mary},\n  title = {T},\n  journal = {J},\n  volume=2,\n  year=1999,\n  month=Jan,\n  pages = {1--2}\n}",
        bibtexformat=True,
    )
    assert rec.fields["volume"] == "{2}"
    assert rec.fields["year"] == "{1999}"
    assert rec.fields["month"] == "{1}"
    assert not any("month" in e for e in rec.errors)


@pytest.mark.parametrize("month, expected", [("{3}", "{3}"), ("{mar}", "{3}"), ("{March}", "{3}"), ("dec", "{12}")])
def test_months_are_numbered_without_error(month, expected):
    rec = Record(f"book{{A2001,\n author = {{A, B}},\n title = {{T}},\n year = {{2001}},\n month = {month}\n}}", bibtexformat=True)
    assert rec.fields["month"] == expected
    assert not any("month" in e for e in rec.errors)


def test_month_macro_only_in_month_field_and_bad_months_are_reported():
    rec = "@book{A2001,\n  author = {A, B},\n  title = {T},\n  year = {2001},\n  note = jan\n}"
    assert rec in normalize(SECOND + "\n" + rec)
    bad = Record("book{B2001,\n author = {A, B},\n title = {T},\n year = {2001},\n month = {13}\n}", bibtexformat=True)
    assert any("month" in e for e in bad.errors)


def test_a_plain_reference_with_latex_escapes_gives_the_record_of_the_same_reference_with_the_characters():
    escaped = r'Schr\"oder, Jan. 1999. Stra\ss e und {\o}resund. Language 1(4). 130-156.'
    plain = "Schröder, Jan. 1999. Straße und øresund. Language 1(4). 130-156."
    record = Record(escaped)
    assert record.bibstring == Record(plain).bibstring
    assert "@article{Schröder1999," in record.bibstring
    assert "title = {Straße und øresund}" in record.bibstring
